import re
from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from database.db import get_db
from models.auth_helpers import require_csrf

auth_bp = Blueprint("auth", __name__)


def _safe_next(target: str | None) -> str | None:
    if not target:
        return None
    if target.startswith("/") and not target.startswith("//"):
        return target
    return None


@auth_bp.route("/")
def index():
    if g.user:
        if g.user["role"] == "admin":
            return redirect(url_for("admin.dashboard"))
        return redirect(url_for("student.dashboard"))
    return redirect(url_for("auth.login"))


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("admin.dashboard" if g.user["role"] == "admin" else "student.dashboard"))

    if request.method == "POST":
        require_csrf()
        identifier = request.form.get("identifier", "").strip()
        password = request.form.get("password", "")

        if not identifier or not password:
            flash("Please enter both your email/username and password.", "error")
            return render_template("auth/login.html", mode="student", identifier=identifier)

        db = get_db()
        user = db.execute(
            "SELECT * FROM users WHERE (email = ? OR username = ?) AND role = 'student'",
            (identifier, identifier),
        ).fetchone()

        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session.permanent = True
            session["user_id"] = user["id"]
            flash(f"Welcome back, {user['name']}!", "success")
            next_url = _safe_next(request.args.get("next") or request.form.get("next"))
            return redirect(next_url or url_for("student.dashboard"))

        flash("Invalid student credentials. Check your email/username and password.", "error")
        return render_template("auth/login.html", mode="student", identifier=identifier)

    return render_template("auth/login.html", mode="student", identifier="")


@auth_bp.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if g.user and g.user["role"] == "admin":
        return redirect(url_for("admin.dashboard"))

    if request.method == "POST":
        require_csrf()
        identifier = request.form.get("identifier", "").strip()
        password = request.form.get("password", "")

        if not identifier or not password:
            flash("Please enter both admin email/username and password.", "error")
            return render_template("auth/login.html", mode="admin", identifier=identifier)

        db = get_db()
        user = db.execute(
            "SELECT * FROM users WHERE (email = ? OR username = ?) AND role = 'admin'",
            (identifier, identifier),
        ).fetchone()

        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session.permanent = True
            session["user_id"] = user["id"]
            flash(f"Signed in as Administrator ({user['name']}).", "success")
            next_url = _safe_next(request.args.get("next") or request.form.get("next"))
            return redirect(next_url or url_for("admin.dashboard"))

        flash("Invalid administrator credentials.", "error")
        return render_template("auth/login.html", mode="admin", identifier=identifier)

    return render_template("auth/login.html", mode="admin", identifier="")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(url_for("admin.dashboard" if g.user["role"] == "admin" else "student.dashboard"))

    if request.method == "POST":
        require_csrf()
        name = request.form.get("name", "").strip()
        username = request.form.get("username", "").strip().lower()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")
        class_level = request.form.get("class_level", "Class 11").strip() or "Class 11"
        target_year_raw = request.form.get("target_year", "2028").strip()
        daily_goal_raw = request.form.get("daily_goal", "20").strip()

        errors = []
        if len(name) < 2:
            errors.append("Full name must be at least 2 characters.")
        if not re.match(r"^[a-z0-9_]{3,24}$", username):
            errors.append("Username must be 3–24 characters (letters, numbers, underscores).")
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            errors.append("Please enter a valid email address.")
        if len(password) < 6:
            errors.append("Password must be at least 6 characters long.")
        if password != confirm:
            errors.append("Passwords do not match.")

        try:
            target_year = int(target_year_raw)
            if not (2025 <= target_year <= 2035):
                target_year = 2028
        except ValueError:
            target_year = 2028

        try:
            daily_goal = max(5, min(200, int(daily_goal_raw)))
        except ValueError:
            daily_goal = 20

        db = get_db()
        if not errors:
            existing = db.execute(
                "SELECT id FROM users WHERE email = ? OR username = ?", (email, username)
            ).fetchone()
            if existing:
                errors.append("An account with that email or username already exists.")

        if errors:
            for err in errors:
                flash(err, "error")
            return render_template(
                "auth/register.html",
                form_data={
                    "name": name,
                    "username": username,
                    "email": email,
                    "class_level": class_level,
                    "target_year": target_year,
                    "daily_goal": daily_goal,
                },
            )

        cur = db.execute(
            """
            INSERT INTO users (name, email, username, password_hash, role, class_level, target_year, daily_goal)
            VALUES (?, ?, ?, ?, 'student', ?, ?, ?)
            """,
            (name, email, username, generate_password_hash(password), class_level, target_year, daily_goal),
        )
        db.commit()
        session.clear()
        session.permanent = True
        session["user_id"] = cur.lastrowid
        flash("Account created! Welcome to JEE Ace.", "success")
        return redirect(url_for("student.dashboard"))

    return render_template("auth/register.html", form_data={})


@auth_bp.route("/logout", methods=["POST", "GET"])
def logout():
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("auth.login"))
