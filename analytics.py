from flask import Blueprint, g, jsonify, render_template
from models.analytics_service import get_full_analytics
from models.auth_helpers import student_required

analytics_bp = Blueprint("analytics", __name__)


@analytics_bp.route("/analytics")
@student_required
def analytics_page():
    data = get_full_analytics(g.user["id"])
    return render_template("student/analytics.html", analytics=data)


@analytics_bp.route("/api/analytics/summary")
@student_required
def api_analytics_summary():
    data = get_full_analytics(g.user["id"])
    return jsonify({"ok": True, "data": data})
