import hmac
import secrets
from functools import wraps
from flask import abort, flash, g, jsonify, redirect, request, session, url_for
from database.db import get_db


def generate_csrf_token() -> str:
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_hex(32)
        session["_csrf_token"] = token
    return token


def verify_csrf_token() -> bool:
    expected = session.get("_csrf_token")
    if not expected:
        return False
    provided = (
        request.headers.get("X-CSRF-Token")
        or request.form.get("csrf_token")
        or (request.get_json(silent=True) or {}).get("csrf_token")
    )
    if not provided:
        return False
    return hmac.compare_digest(str(expected), str(provided))


def require_csrf():
    if not verify_csrf_token():
        if request.is_json or "/api/" in request.path:
            return jsonify({"ok": False, "error": "Invalid or missing CSRF token. Please refresh the page."}), 403
        abort(403, description="Invalid or missing CSRF token.")


def load_current_user():
    user_id = session.get("user_id")
    if not user_id:
        g.user = None
        return None
    db = get_db()
    user = db.execute(
        "SELECT id, name, email, username, role, class_level, target_year, daily_goal, created_at FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    if user is None:
        session.clear()
        g.user = None
        return None
    g.user = dict(user)
    return g.user


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            if request.is_json or "/api/" in request.path:
                return jsonify({"ok": False, "error": "Authentication required."}), 401
            flash("Please sign in to continue.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def student_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            if request.is_json or "/api/" in request.path:
                return jsonify({"ok": False, "error": "Authentication required."}), 401
            flash("Please sign in as a student to access study features.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        if g.user["role"] != "student":
            if request.is_json or "/api/" in request.path:
                return jsonify({"ok": False, "error": "Student account required."}), 403
            flash("This page is for student accounts. Redirecting to Admin Dashboard.", "info")
            return redirect(url_for("admin.dashboard"))
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            if request.is_json or "/api/" in request.path:
                return jsonify({"ok": False, "error": "Authentication required."}), 401
            flash("Please sign in as an administrator.", "warning")
            return redirect(url_for("auth.admin_login", next=request.path))
        if g.user["role"] != "admin":
            if request.is_json or "/api/" in request.path:
                return jsonify({"ok": False, "error": "Administrator privileges required."}), 403
            flash("Access restricted to administrators.", "error")
            return redirect(url_for("student.dashboard"))
        return view(*args, **kwargs)

    return wrapped
