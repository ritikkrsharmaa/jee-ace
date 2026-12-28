from flask import Blueprint, flash, g, jsonify, redirect, render_template, request, url_for
from database.db import get_db
from models.analytics_service import get_student_overview
from models.auth_helpers import require_csrf, student_required
from models.question_service import get_subjects_with_chapters

student_bp = Blueprint("student", __name__)


@student_bp.route("/dashboard")
@student_required
def dashboard():
    overview = get_student_overview(g.user["id"])
    daily_goal = max(1, int(g.user.get("daily_goal") or 20))
    daily_pct = min(100, round((overview["today"]["attempted"] / daily_goal) * 100))
    return render_template(
        "student/dashboard.html",
        overview=overview,
        daily_goal=daily_goal,
        daily_pct=daily_pct,
    )


@student_bp.route("/subjects")
@student_required
def subjects():
    selected_slug = request.args.get("subject", "").strip().lower()
    subjects_data = get_subjects_with_chapters(include_inactive=False)
    db = get_db()

    # Fetch per-chapter progress for this student
    ch_stats_rows = db.execute(
        """
        SELECT q.chapter_id,
               COUNT(ua.id) AS attempted,
               SUM(CASE WHEN ua.is_correct = 1 THEN 1 ELSE 0 END) AS correct
        FROM user_answers ua
        JOIN test_attempts ta ON ta.id = ua.attempt_id
        JOIN questions q ON q.id = ua.question_id
        WHERE ua.user_id = ?
          AND ua.is_correct IS NOT NULL
          AND (ta.mode = 'practice' OR ta.status IN ('submitted', 'auto_submitted'))
        GROUP BY q.chapter_id
        """,
        (g.user["id"],),
    ).fetchall()
    ch_stats = {
        r["chapter_id"]: {
            "attempted": int(r["attempted"]),
            "correct": int(r["correct"]),
            "accuracy": round((int(r["correct"]) / int(r["attempted"])) * 100, 1) if r["attempted"] else 0.0,
        }
        for r in ch_stats_rows
    }

    for subj in subjects_data:
        for ch in subj["chapters"]:
            st = ch_stats.get(ch["id"], {"attempted": 0, "correct": 0, "accuracy": 0.0})
            ch["student_attempted"] = st["attempted"]
            ch["student_correct"] = st["correct"]
            ch["student_accuracy"] = st["accuracy"]

    return render_template(
        "student/subjects.html",
        subjects=subjects_data,
        selected_slug=selected_slug,
    )


@student_bp.route("/mistakes")
@student_required
def mistakes():
    subject_id = request.args.get("subject_id", type=int)
    chapter_id = request.args.get("chapter_id", type=int)
    status_filter = request.args.get("status", "all").strip().lower()

    db = get_db()
    subjects_data = get_subjects_with_chapters(include_inactive=False)

    query = """
        SELECT m.id AS mistake_id, m.wrong_count, m.last_wrong_answer, m.last_attempted_at,
               m.is_revised, m.revised_at,
               q.id AS question_id, q.statement, q.question_type, q.difficulty,
               q.correct_answer, q.explanation, q.marks, q.negative_marks, q.image_filename, q.is_sample,
               s.id AS subject_id, s.name AS subject_name, s.accent_color AS subject_color,
               c.id AS chapter_id, c.name AS chapter_name,
               COALESCE(sn.note_text, '') AS note_text
        FROM mistakes m
        JOIN questions q ON q.id = m.question_id
        JOIN subjects s ON s.id = q.subject_id
        JOIN chapters c ON c.id = q.chapter_id
        LEFT JOIN student_notes sn ON sn.user_id = m.user_id AND sn.question_id = m.question_id
        WHERE m.user_id = ?
    """
    params = [g.user["id"]]

    if subject_id:
        query += " AND q.subject_id = ?"
        params.append(subject_id)
    if chapter_id:
        query += " AND q.chapter_id = ?"
        params.append(chapter_id)
    if status_filter == "unrevised":
        query += " AND m.is_revised = 0"
    elif status_filter == "revised":
        query += " AND m.is_revised = 1"

    query += " ORDER BY m.is_revised ASC, m.last_attempted_at DESC"
    rows = [dict(r) for r in db.execute(query, params).fetchall()]

    for row in rows:
        opts = db.execute(
            "SELECT option_label, option_text, is_correct FROM question_options WHERE question_id = ? ORDER BY display_order",
            (row["question_id"],),
        ).fetchall()
        row["options"] = [dict(o) for o in opts]

    total_count = db.execute("SELECT COUNT(*) FROM mistakes WHERE user_id = ?", (g.user["id"],)).fetchone()[0]
    revised_count = db.execute(
        "SELECT COUNT(*) FROM mistakes WHERE user_id = ? AND is_revised = 1", (g.user["id"],)
    ).fetchone()[0]

    return render_template(
        "student/mistakes.html",
        mistakes=rows,
        subjects=subjects_data,
        selected_subject_id=subject_id,
        selected_chapter_id=chapter_id,
        status_filter=status_filter,
        total_count=total_count,
        revised_count=revised_count,
    )


@student_bp.route("/api/mistakes/<int:question_id>/revised", methods=["POST"])
@student_required
def api_toggle_mistake_revised(question_id: int):
    require_csrf()
    data = request.get_json(silent=True) or {}
    db = get_db()
    row = db.execute(
        "SELECT id, is_revised FROM mistakes WHERE user_id = ? AND question_id = ?",
        (g.user["id"], question_id),
    ).fetchone()
    if not row:
        return jsonify({"ok": False, "error": "Mistake entry not found."}), 404

    new_val = int(bool(data["is_revised"])) if "is_revised" in data else (0 if row["is_revised"] else 1)
    if new_val == 1:
        db.execute(
            "UPDATE mistakes SET is_revised = 1, revised_at = datetime('now') WHERE id = ?",
            (row["id"],),
        )
    else:
        db.execute(
            "UPDATE mistakes SET is_revised = 0, revised_at = NULL WHERE id = ?",
            (row["id"],),
        )
    db.commit()
    return jsonify({"ok": True, "is_revised": bool(new_val)})


@student_bp.route("/api/notes/<int:question_id>", methods=["POST"])
@student_required
def api_save_note(question_id: int):
    require_csrf()
    data = request.get_json(silent=True) or {}
    note_text = str(data.get("note_text", "")).strip()[:2000]
    db = get_db()
    q_exists = db.execute("SELECT id FROM questions WHERE id = ?", (question_id,)).fetchone()
    if not q_exists:
        return jsonify({"ok": False, "error": "Question not found."}), 404

    if note_text == "":
        db.execute(
            "DELETE FROM student_notes WHERE user_id = ? AND question_id = ?",
            (g.user["id"], question_id),
        )
    else:
        db.execute(
            """
            INSERT INTO student_notes (user_id, question_id, note_text, updated_at)
            VALUES (?, ?, ?, datetime('now'))
            ON CONFLICT(user_id, question_id) DO UPDATE SET
                note_text = excluded.note_text,
                updated_at = datetime('now')
            """,
            (g.user["id"], question_id, note_text),
        )
    db.commit()
    return jsonify({"ok": True, "note_text": note_text})


@student_bp.route("/bookmarks")
@student_required
def bookmarks():
    subject_id = request.args.get("subject_id", type=int)
    difficulty = request.args.get("difficulty", "").strip()
    db = get_db()
    subjects_data = get_subjects_with_chapters(include_inactive=False)

    query = """
        SELECT b.id AS bookmark_id, b.created_at AS bookmarked_at,
               q.id AS question_id, q.statement, q.question_type, q.difficulty,
               q.marks, q.negative_marks, q.is_sample, q.image_filename,
               s.id AS subject_id, s.name AS subject_name, s.accent_color AS subject_color,
               c.id AS chapter_id, c.name AS chapter_name
        FROM bookmarks b
        JOIN questions q ON q.id = b.question_id
        JOIN subjects s ON s.id = q.subject_id
        JOIN chapters c ON c.id = q.chapter_id
        WHERE b.user_id = ?
    """
    params = [g.user["id"]]
    if subject_id:
        query += " AND q.subject_id = ?"
        params.append(subject_id)
    if difficulty in ("Easy", "Medium", "Hard"):
        query += " AND q.difficulty = ?"
        params.append(difficulty)
    query += " ORDER BY b.created_at DESC"

    rows = [dict(r) for r in db.execute(query, params).fetchall()]
    return render_template(
        "student/bookmarks.html",
        bookmarks=rows,
        subjects=subjects_data,
        selected_subject_id=subject_id,
        selected_difficulty=difficulty,
    )


@student_bp.route("/api/bookmarks/<int:question_id>", methods=["POST"])
@student_required
def api_toggle_bookmark(question_id: int):
    require_csrf()
    db = get_db()
    q_exists = db.execute("SELECT id FROM questions WHERE id = ?", (question_id,)).fetchone()
    if not q_exists:
        return jsonify({"ok": False, "error": "Question not found."}), 404

    existing = db.execute(
        "SELECT id FROM bookmarks WHERE user_id = ? AND question_id = ?",
        (g.user["id"], question_id),
    ).fetchone()
    if existing:
        db.execute("DELETE FROM bookmarks WHERE id = ?", (existing["id"],))
        bookmarked = False
    else:
        db.execute(
            "INSERT INTO bookmarks (user_id, question_id) VALUES (?, ?)",
            (g.user["id"], question_id),
        )
        bookmarked = True
    db.commit()
    return jsonify({"ok": True, "bookmarked": bookmarked})


@student_bp.route("/profile/goal", methods=["POST"])
@student_required
def update_daily_goal():
    require_csrf()
    try:
        goal = max(5, min(200, int(request.form.get("daily_goal", "20"))))
    except ValueError:
        flash("Daily goal must be a valid number.", "error")
        return redirect(url_for("student.dashboard"))
    db = get_db()
    db.execute("UPDATE users SET daily_goal = ? WHERE id = ?", (goal, g.user["id"]))
    db.commit()
    flash(f"Daily practice goal updated to {goal} questions.", "success")
    return redirect(url_for("student.dashboard"))
