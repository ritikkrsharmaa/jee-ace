import os
from flask import Flask, render_template
from config import Config
from database.db import init_app as init_db_app
from database.seed import seed_database
from models.auth_helpers import generate_csrf_token, load_current_user
from routes.auth import auth_bp
from routes.student import student_bp
from routes.practice import practice_bp
from routes.tests import tests_bp
from routes.analytics import analytics_bp
from routes.admin import admin_bp


def create_app(config_object=Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_object)

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    os.makedirs(os.path.dirname(app.config["DATABASE_PATH"]), exist_ok=True)

    # Ensure database schema and seed data exist on first run
    seed_database(app.config["DATABASE_PATH"], verbose=False)
    init_db_app(app)

    # Register blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(student_bp)
    app.register_blueprint(practice_bp)
    app.register_blueprint(tests_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(admin_bp)

    @app.before_request
    def _load_user():
        load_current_user()

    @app.context_processor
    def _inject_globals():
        return {
            "csrf_token": generate_csrf_token,
        }

    @app.template_filter("duration_fmt")
    def duration_fmt(seconds):
        try:
            s = max(0, int(seconds or 0))
        except (TypeError, ValueError):
            return "0m 0s"
        h, rem = divmod(s, 3600)
        m, sec = divmod(rem, 60)
        if h > 0:
            return f"{h}h {m}m"
        return f"{m}m {sec}s"

    @app.template_filter("clean_num")
    def clean_num(value):
        try:
            num = float(value or 0)
            if num.is_integer():
                return str(int(num))
            return f"{num:.2f}".rstrip("0").rstrip(".")
        except (TypeError, ValueError):
            return str(value)

    @app.errorhandler(403)
    def forbidden(err):
        return render_template("error.html", code=403, title="Access Denied", message=getattr(err, "description", "You do not have permission to access this resource.")), 403

    @app.errorhandler(404)
    def not_found(err):
        return render_template("error.html", code=404, title="Page Not Found", message="The page you are looking for doesn't exist or was moved."), 404

    @app.errorhandler(413)
    def too_large(err):
        return render_template("error.html", code=413, title="File Too Large", message="Uploaded images must be 4 MB or smaller."), 413

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
