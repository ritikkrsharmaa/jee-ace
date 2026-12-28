import json
import random
from flask import Blueprint, flash, g, jsonify, redirect, render_template, request, url_for
from database.db import get_db
from models.auth_helpers import require_csrf, student_required
from models.question_service import get_question_with_options, get_subjects_with_chapters, normalize_choice_answer
from models.test_service import (
    check_and_auto_submit_if_expired,
    create_mock_attempt,
    finalize_attempt,
    get_attempt_result_breakdown,
    parse_utc,
    recalculate_test_totals,
    utc_now,
)

tests_bp = Blueprint("tests", __name__)


@tests_bp.route("/tests")
@student_required
def tests_hub():
    db = get_db()
    subjects_data = get_subjects_with_chapters(include_inactive=False)

    preset_tests = [
        dict(r)
        for r in db.execute(
            """
            SELECT mt.*, s.name AS subject_name, s.accent_color AS subject_color,
                   (SELECT COUNT(*) FROM test_attempts ta WHERE ta.test_id = mt.id AND ta.user_id = ? AND ta.status IN ('submitted','auto_submitted')) AS my_attempts,
                   (SELECT MAX(ta.score) FROM test_attempts ta WHERE ta.test_id = mt.id AND ta.user_id = ? AND ta.status IN ('submitted','auto_submitted')) AS best_score
            FROM mock_tests mt
            LEFT JOIN subjects s ON s.id = mt.subject_id
            WHERE mt.test_type = 'preset' AND mt.is_published = 1
            ORDER BY mt.created_at DESC, mt.id DESC
            """,
            (g.user["id"], g.user["id"]),
        ).fetchall()
    ]

    # Check if student has any in-progress mock tests and auto-submit expired ones
    raw_in_progress = db.execute(
        """
        SELECT * FROM test_attempts
        WHERE user_id = ? AND mode = 'mock_test' AND status = 'in_progress'
        ORDER BY started_at DESC
        """,
        (g.user["id"],),
    ).fetchall()
    in_progress = []
    for r in raw_in_progress:
        checked = check_and_auto_submit_if_expired(dict(r))
        if checked["status"] == "in_progress":
            in_progress.append(checked)

    history = [
        dict(r)
        for r in db.execute(
            """
            SELECT id, title, mode, status, score, max_marks, accuracy,
                   correct_count, incorrect_count, unattempted_count,
                   time_spent_seconds, submitted_at
            FROM test_attempts
            WHERE user_id = ?
              AND mode IN ('mock_test', 'test_mode')
              AND status IN ('submitted', 'auto_submitted')
            ORDER BY submitted_at DESC, id DESC
            LIMIT 20
            """,
            (g.user["id"],),
        ).fetchall()
    ]

    return render_template(
        "student/tests.html",
        preset_tests=preset_tests,
        in_progress=in_progress,
        history=history,
        subjects=subjects_data,
    )


@tests_bp.route("/tests/<int:test_id>/start", methods=["POST"])
@student_required
def start_preset_test(test_id: int):
    require_csrf()
    db = get_db()
    test_row = db.execute(
        "SELECT * FROM mock_tests WHERE id = ? AND is_published = 1", (test_id,)
    ).fetchone()
    if not test_row:
        flash("Mock test not found or unavailable.", "error")
        return redirect(url_for("tests.tests_hub"))

    if test_row["question_count"] <= 0:
        flash("This mock test does not have any questions yet.", "warning")
        return redirect(url_for("tests.tests_hub"))

    attempt_id = create_mock_attempt(g.user["id"], dict(test_row))
    return redirect(url_for("tests.take_test", attempt_id=attempt_id))


@tests_bp.route("/tests/custom", methods=["POST"])
@student_required
def create_custom_test():
    require_csrf()
    title = request.form.get("title", "").strip() or "Custom Chapter Mock Test"
    chapter_ids = [int(x) for x in request.form.getlist("chapter_ids") if x.isdigit()]
    difficulty = request.form.get("difficulty", "").strip()

    try:
        question_count = max(1, min(60, int(request.form.get("question_count", "10"))))
    except ValueError:
        question_count = 10

    try:
        duration_minutes = max(5, min(180, int(request.form.get("duration_minutes", "20"))))
    except ValueError:
        duration_minutes = 20

    if not chapter_ids:
        flash("Please select at least one chapter to generate a custom mock test.", "error")
        return redirect(url_for("tests.tests_hub"))

    db = get_db()
    placeholders = ",".join("?" for _ in chapter_ids)
    q_sql = f"SELECT id FROM questions WHERE chapter_id IN ({placeholders})"
    q_params: list = list(chapter_ids)
    if difficulty in ("Easy", "Medium", "Hard"):
        q_sql += " AND difficulty = ?"
        q_params.append(difficulty)

    candidate_ids = [r["id"] for r in db.execute(q_sql, q_params).fetchall()]
    if not candidate_ids:
        flash("No questions found for the selected chapters/difficulty. Try adding more chapters.", "warning")
        return redirect(url_for("tests.tests_hub"))

    random.shuffle(candidate_ids)
    selected_ids = candidate_ids[:question_count]

    cur = db.execute(
        """
        INSERT INTO mock_tests
        (title, description, test_type, subject_id, duration_minutes, total_marks, question_count, is_published, created_by)
        VALUES (?, ?, 'custom', NULL, ?, 0, 0, 0, ?)
        """,
        (title[:120], f"Custom test generated from {len(chapter_ids)} selected chapter(s).", duration_minutes, g.user["id"]),
    )
    test_id = cur.lastrowid

    for order_idx, q_id in enumerate(selected_ids, start=1):
        db.execute(
            "INSERT INTO test_questions (test_id, question_id, question_order) VALUES (?, ?, ?)",
            (test_id, q_id, order_idx),
        )
    recalculate_test_totals(test_id)
    db.commit()

    test_row = db.execute("SELECT * FROM mock_tests WHERE id = ?", (test_id,)).fetchone()
    attempt_id = create_mock_attempt(g.user["id"], dict(test_row))
    if len(selected_ids) < question_count:
        flash(f"Only {len(selected_ids)} matching questions were available, so the test uses all {len(selected_ids)}.", "info")
    return redirect(url_for("tests.take_test", attempt_id=attempt_id))


@tests_bp.route("/tests/attempt/<int:attempt_id>")
@student_required
def take_test(attempt_id: int):
    db = get_db()
    attempt = db.execute(
        "SELECT * FROM test_attempts WHERE id = ? AND user_id = ?",
        (attempt_id, g.user["id"]),
    ).fetchone()
    if not attempt:
        flash("Test attempt not found.", "error")
        return redirect(url_for("tests.tests_hub"))

    attempt_dict = check_and_auto_submit_if_expired(dict(attempt))
    if attempt_dict["status"] != "in_progress":
        return redirect(url_for("tests.test_result", attempt_id=attempt_id))

    if attempt_dict["mode"] == "practice":
        return redirect(url_for("practice.practice_home", attempt_id=attempt_id))

    return render_template("student/test_attempt.html", attempt=attempt_dict)


@tests_bp.route("/api/tests/attempt/<int:attempt_id>/state")
@student_required
def api_test_state(attempt_id: int):
    """Returns CBT questions + saved answers + remaining seconds.
    STRICTLY omits correct_answer, is_correct, and explanation while in_progress.
    """
    db = get_db()
    attempt = db.execute(
        "SELECT * FROM test_attempts WHERE id = ? AND user_id = ?",
        (attempt_id, g.user["id"]),
    ).fetchone()
    if not attempt:
        return jsonify({"ok": False, "error": "Attempt not found."}), 404

    attempt_dict = check_and_auto_submit_if_expired(dict(attempt))
    if attempt_dict["status"] != "in_progress":
        return jsonify(
            {
                "ok": True,
                "status": attempt_dict["status"],
                "redirect_url": url_for("tests.test_result", attempt_id=attempt_id),
            }
        )

    meta = json.loads(attempt_dict["metadata_json"] or "{}")
    if attempt_dict["test_id"]:
        q_rows = db.execute(
            """
            SELECT tq.question_id, tq.marks_override, tq.negative_marks_override
            FROM test_questions tq
            WHERE tq.test_id = ?
            ORDER BY tq.question_order, tq.id
            """,
            (attempt_dict["test_id"],),
        ).fetchall()
    else:
        q_rows = [
            {"question_id": q_id, "marks_override": None, "negative_marks_override": None}
            for q_id in meta.get("question_ids", [])
        ]

    saved_map = {
        r["question_id"]: dict(r)
        for r in db.execute(
            "SELECT question_id, selected_answer, is_marked_for_review FROM user_answers WHERE attempt_id = ?",
            (attempt_id,),
        ).fetchall()
    }

    questions = []
    for qr in q_rows:
        # CRITICAL: include_answer=False so answers cannot be inspected in DevTools!
        q_data = get_question_with_options(qr["question_id"], include_answer=False, user_id=g.user["id"])
        if not q_data:
            continue
        if qr["marks_override"] is not None:
            q_data["marks"] = float(qr["marks_override"])
        if qr["negative_marks_override"] is not None:
            q_data["negative_marks"] = float(qr["negative_marks_override"])

        ans = saved_map.get(qr["question_id"])
        q_data["selected_answer"] = (ans["selected_answer"] or "") if ans else ""
        q_data["is_marked_for_review"] = bool(ans["is_marked_for_review"]) if ans else False
        questions.append(q_data)

    expires_dt = parse_utc(attempt_dict.get("expires_at"))
    remaining_seconds = 0
    if expires_dt:
        remaining_seconds = max(0, int((expires_dt - utc_now()).total_seconds()))

    return jsonify(
        {
            "ok": True,
            "status": "in_progress",
            "attempt": {
                "id": attempt_dict["id"],
                "title": attempt_dict["title"],
                "max_marks": float(attempt_dict["max_marks"]),
                "remaining_seconds": remaining_seconds,
                "duration_minutes": int(meta.get("duration_minutes") or 0),
                "total_questions": len(questions),
            },
            "questions": questions,
        }
    )


@tests_bp.route("/api/tests/attempt/<int:attempt_id>/save", methods=["POST"])
@student_required
def api_save_test_answer(attempt_id: int):
    require_csrf()
    data = request.get_json(silent=True) or {}
    question_id = int(data.get("question_id") or 0)
    selected_raw = data.get("answer")
    marked_for_review = 1 if data.get("is_marked_for_review") else 0

    db = get_db()
    attempt = db.execute(
        "SELECT * FROM test_attempts WHERE id = ? AND user_id = ?",
        (attempt_id, g.user["id"]),
    ).fetchone()
    if not attempt:
        return jsonify({"ok": False, "error": "Attempt not found."}), 404

    attempt_dict = check_and_auto_submit_if_expired(dict(attempt))
    if attempt_dict["status"] != "in_progress":
        return jsonify(
            {
                "ok": False,
                "expired": True,
                "redirect_url": url_for("tests.test_result", attempt_id=attempt_id),
            }
        ), 409

    # Verify question belongs to this test
    if attempt_dict["test_id"]:
        valid = db.execute(
            "SELECT 1 FROM test_questions WHERE test_id = ? AND question_id = ?",
            (attempt_dict["test_id"], question_id),
        ).fetchone()
    else:
        meta = json.loads(attempt_dict["metadata_json"] or "{}")
        valid = question_id in [int(x) for x in meta.get("question_ids", [])]
    if not valid:
        return jsonify({"ok": False, "error": "Invalid question for this test."}), 400

    q_row = db.execute("SELECT question_type FROM questions WHERE id = ?", (question_id,)).fetchone()
    if not q_row:
        return jsonify({"ok": False, "error": "Question not found."}), 404

    if q_row["question_type"] in ("single_mcq", "multi_mcq"):
        normalized = normalize_choice_answer(selected_raw)
    else:
        normalized = str(selected_raw).strip() if selected_raw is not None else ""

    db.execute(
        """
        INSERT INTO user_answers
        (attempt_id, user_id, question_id, selected_answer, is_marked_for_review, is_correct, marks_awarded, answered_at)
        VALUES (?, ?, ?, ?, ?, NULL, 0, datetime('now'))
        ON CONFLICT(attempt_id, question_id) DO UPDATE SET
            selected_answer = excluded.selected_answer,
            is_marked_for_review = excluded.is_marked_for_review,
            answered_at = datetime('now')
        """,
        (attempt_id, g.user["id"], question_id, normalized if normalized != "" else None, marked_for_review),
    )
    db.commit()

    return jsonify(
        {
            "ok": True,
            "question_id": question_id,
            "selected_answer": normalized,
            "is_marked_for_review": bool(marked_for_review),
        }
    )


@tests_bp.route("/api/tests/attempt/<int:attempt_id>/submit", methods=["POST"])
@student_required
def api_submit_test(attempt_id: int):
    require_csrf()
    data = request.get_json(silent=True) or {}
    auto_submitted = bool(data.get("auto_submitted", False))

    db = get_db()
    attempt = db.execute(
        "SELECT * FROM test_attempts WHERE id = ? AND user_id = ?",
        (attempt_id, g.user["id"]),
    ).fetchone()
    if not attempt:
        return jsonify({"ok": False, "error": "Attempt not found."}), 404

    finalize_attempt(attempt_id, auto_submitted=auto_submitted)
    return jsonify(
        {
            "ok": True,
            "redirect_url": url_for("tests.test_result", attempt_id=attempt_id),
        }
    )


@tests_bp.route("/tests/result/<int:attempt_id>")
@student_required
def test_result(attempt_id: int):
    breakdown = get_attempt_result_breakdown(attempt_id, user_id=g.user["id"])
    if not breakdown:
        flash("Result not found.", "error")
        return redirect(url_for("tests.tests_hub"))
    if breakdown.get("in_progress"):
        return redirect(url_for("tests.take_test", attempt_id=attempt_id))

    return render_template("student/test_result.html", breakdown=breakdown)
