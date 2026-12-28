import json
from flask import Blueprint, flash, g, jsonify, redirect, render_template, request, url_for
from database.db import get_db
from models.auth_helpers import require_csrf, student_required
from models.question_service import (
    evaluate_answer,
    get_question_with_options,
    get_subjects_with_chapters,
    record_mistake_if_wrong,
)
from models.test_service import finalize_attempt, format_utc, utc_now

practice_bp = Blueprint("practice", __name__)


@practice_bp.route("/practice")
@student_required
def practice_home():
    subject_id = request.args.get("subject_id", type=int)
    chapter_id = request.args.get("chapter_id", type=int)
    difficulty = request.args.get("difficulty", "").strip()
    mode = request.args.get("mode", "practice").strip()
    source = request.args.get("source", "").strip()  # 'bookmarks' | 'mistakes' | ''
    question_id_only = request.args.get("question_id", type=int)
    attempt_id = request.args.get("attempt_id", type=int)

    if mode not in ("practice", "test_mode"):
        mode = "practice"

    db = get_db()
    subjects_data = get_subjects_with_chapters(include_inactive=False)

    # If continuing an existing practice/test_mode attempt
    if attempt_id:
        attempt = db.execute(
            "SELECT * FROM test_attempts WHERE id = ? AND user_id = ?",
            (attempt_id, g.user["id"]),
        ).fetchone()
        if not attempt:
            flash("Practice session not found.", "error")
            return redirect(url_for("practice.practice_home"))
        if attempt["mode"] == "mock_test":
            return redirect(url_for("tests.take_test", attempt_id=attempt_id))
        if attempt["status"] in ("submitted", "auto_submitted"):
            return redirect(url_for("tests.test_result", attempt_id=attempt_id))

        meta = json.loads(attempt["metadata_json"] or "{}")
        return render_template(
            "student/practice.html",
            attempt=dict(attempt),
            meta=meta,
            subjects=subjects_data,
            filters={
                "subject_id": meta.get("subject_id"),
                "chapter_id": meta.get("chapter_id"),
                "difficulty": meta.get("difficulty", ""),
                "mode": attempt["mode"],
                "source": meta.get("source", ""),
            },
        )

    # Otherwise, build a question list matching filters if user clicked start or passed chapter/source
    auto_start = any([
        request.args.get("start") == "1",
        chapter_id is not None,
        source in ("bookmarks", "mistakes"),
        question_id_only is not None,
        subject_id is not None and request.args.get("browse") != "1",
    ])

    if not auto_start:
        # Show the clean Practice Launcher page with current filters
        q_count_query = "SELECT COUNT(*) FROM questions WHERE 1=1"
        q_params = []
        if subject_id:
            q_count_query += " AND subject_id = ?"
            q_params.append(subject_id)
        if chapter_id:
            q_count_query += " AND chapter_id = ?"
            q_params.append(chapter_id)
        if difficulty in ("Easy", "Medium", "Hard"):
            q_count_query += " AND difficulty = ?"
            q_params.append(difficulty)
        available_count = db.execute(q_count_query, q_params).fetchone()[0]

        bookmarks_count = db.execute(
            "SELECT COUNT(*) FROM bookmarks WHERE user_id = ?", (g.user["id"],)
        ).fetchone()[0]
        mistakes_count = db.execute(
            "SELECT COUNT(*) FROM mistakes WHERE user_id = ?", (g.user["id"],)
        ).fetchone()[0]

        return render_template(
            "student/practice.html",
            attempt=None,
            meta={},
            subjects=subjects_data,
            available_count=available_count,
            bookmarks_count=bookmarks_count,
            mistakes_count=mistakes_count,
            filters={
                "subject_id": subject_id,
                "chapter_id": chapter_id,
                "difficulty": difficulty,
                "mode": mode,
                "source": source,
            },
        )

    # Build question IDs list
    if question_id_only:
        rows = db.execute("SELECT id FROM questions WHERE id = ?", (question_id_only,)).fetchall()
        title = "Single Question Retry"
    elif source == "bookmarks":
        q = """
            SELECT q.id FROM bookmarks b
            JOIN questions q ON q.id = b.question_id
            WHERE b.user_id = ?
        """
        p = [g.user["id"]]
        if subject_id:
            q += " AND q.subject_id = ?"
            p.append(subject_id)
        if difficulty in ("Easy", "Medium", "Hard"):
            q += " AND q.difficulty = ?"
            p.append(difficulty)
        q += " ORDER BY b.created_at DESC"
        rows = db.execute(q, p).fetchall()
        title = "Bookmarked Questions Practice"
    elif source == "mistakes":
        q = """
            SELECT q.id FROM mistakes m
            JOIN questions q ON q.id = m.question_id
            WHERE m.user_id = ?
        """
        p = [g.user["id"]]
        if subject_id:
            q += " AND q.subject_id = ?"
            p.append(subject_id)
        if chapter_id:
            q += " AND q.chapter_id = ?"
            p.append(chapter_id)
        if request.args.get("unrevised") == "1":
            q += " AND m.is_revised = 0"
        q += " ORDER BY m.is_revised ASC, m.last_attempted_at DESC"
        rows = db.execute(q, p).fetchall()
        title = "Mistake Notebook Retry"
    else:
        q = "SELECT id FROM questions WHERE 1=1"
        p = []
        title_parts = []
        if subject_id:
            q += " AND subject_id = ?"
            p.append(subject_id)
            s_row = db.execute("SELECT name FROM subjects WHERE id = ?", (subject_id,)).fetchone()
            if s_row:
                title_parts.append(s_row["name"])
        if chapter_id:
            q += " AND chapter_id = ?"
            p.append(chapter_id)
            c_row = db.execute("SELECT name FROM chapters WHERE id = ?", (chapter_id,)).fetchone()
            if c_row:
                title_parts.append(c_row["name"])
        if difficulty in ("Easy", "Medium", "Hard"):
            q += " AND difficulty = ?"
            p.append(difficulty)
            title_parts.append(difficulty)
        q += " ORDER BY CASE difficulty WHEN 'Easy' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END, id"
        rows = db.execute(q, p).fetchall()
        mode_label = "Test Mode" if mode == "test_mode" else "Practice"
        title = f"{' · '.join(title_parts) if title_parts else 'All Subjects'} ({mode_label})"

    q_ids = [r["id"] for r in rows]
    if not q_ids:
        flash("No questions matched your selected filters yet. Try clearing a filter or adding questions in Admin.", "warning")
        return redirect(url_for("practice.practice_home", browse=1))

    # Compute max marks strictly from DB
    placeholders = ",".join("?" for _ in q_ids)
    max_marks = db.execute(
        f"SELECT COALESCE(SUM(marks), 0) FROM questions WHERE id IN ({placeholders})", q_ids
    ).fetchone()[0]

    meta = {
        "question_ids": q_ids,
        "subject_id": subject_id,
        "chapter_id": chapter_id,
        "difficulty": difficulty,
        "source": source,
    }
    cur = db.execute(
        """
        INSERT INTO test_attempts
        (user_id, test_id, mode, title, status, started_at, total_questions, max_marks, metadata_json)
        VALUES (?, NULL, ?, ?, 'in_progress', ?, ?, ?, ?)
        """,
        (g.user["id"], mode, title, format_utc(utc_now()), len(q_ids), float(max_marks), json.dumps(meta)),
    )
    new_attempt_id = cur.lastrowid
    db.commit()
    return redirect(url_for("practice.practice_home", attempt_id=new_attempt_id))


@practice_bp.route("/api/practice/<int:attempt_id>/state")
@student_required
def api_practice_state(attempt_id: int):
    db = get_db()
    attempt = db.execute(
        "SELECT * FROM test_attempts WHERE id = ? AND user_id = ?",
        (attempt_id, g.user["id"]),
    ).fetchone()
    if not attempt:
        return jsonify({"ok": False, "error": "Practice session not found."}), 404

    meta = json.loads(attempt["metadata_json"] or "{}")
    q_ids = meta.get("question_ids", [])
    is_practice_mode = attempt["mode"] == "practice"

    saved_answers = {
        r["question_id"]: dict(r)
        for r in db.execute(
            "SELECT * FROM user_answers WHERE attempt_id = ?", (attempt_id,)
        ).fetchall()
    }

    items = []
    for q_id in q_ids:
        ans = saved_answers.get(q_id)
        # In test_mode while in_progress, NEVER expose answers or explanations!
        reveal = (
            (is_practice_mode and ans is not None and ans["is_correct"] is not None)
            or attempt["status"] in ("submitted", "auto_submitted")
        )
        q_data = get_question_with_options(q_id, include_answer=reveal, user_id=g.user["id"])
        if not q_data:
            continue
        q_data["selected_answer"] = ans["selected_answer"] if ans else ""
        q_data["is_submitted"] = bool(ans and ans["selected_answer"] is not None)
        if reveal and ans:
            q_data["is_correct"] = None if ans["is_correct"] is None else bool(ans["is_correct"])
            q_data["marks_awarded"] = float(ans["marks_awarded"])
        items.append(q_data)

    return jsonify(
        {
            "ok": True,
            "attempt": {
                "id": attempt["id"],
                "title": attempt["title"],
                "mode": attempt["mode"],
                "status": attempt["status"],
                "total_questions": len(items),
            },
            "questions": items,
        }
    )


@practice_bp.route("/api/practice/<int:attempt_id>/answer", methods=["POST"])
@student_required
def api_practice_answer(attempt_id: int):
    require_csrf()
    data = request.get_json(silent=True) or {}
    question_id = data.get("question_id")
    selected_raw = data.get("answer")

    db = get_db()
    attempt = db.execute(
        "SELECT * FROM test_attempts WHERE id = ? AND user_id = ?",
        (attempt_id, g.user["id"]),
    ).fetchone()
    if not attempt:
        return jsonify({"ok": False, "error": "Practice session not found."}), 404
    if attempt["status"] != "in_progress":
        return jsonify({"ok": False, "error": "This session is already completed."}), 400

    meta = json.loads(attempt["metadata_json"] or "{}")
    if int(question_id or 0) not in [int(x) for x in meta.get("question_ids", [])]:
        return jsonify({"ok": False, "error": "Question is not part of this session."}), 400

    q_row = db.execute("SELECT * FROM questions WHERE id = ?", (question_id,)).fetchone()
    if not q_row:
        return jsonify({"ok": False, "error": "Question not found."}), 404

    q_dict = dict(q_row)
    is_correct, marks_awarded, normalized = evaluate_answer(q_dict, selected_raw)

    if attempt["mode"] == "practice":
        if is_correct is None:
            return jsonify({"ok": False, "error": "Please select or enter an answer before submitting."}), 400

        db.execute(
            """
            INSERT INTO user_answers
            (attempt_id, user_id, question_id, selected_answer, is_correct, marks_awarded, answered_at)
            VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
            ON CONFLICT(attempt_id, question_id) DO UPDATE SET
                selected_answer = excluded.selected_answer,
                is_correct = excluded.is_correct,
                marks_awarded = excluded.marks_awarded,
                answered_at = datetime('now')
            """,
            (attempt_id, g.user["id"], question_id, normalized, 1 if is_correct else 0, marks_awarded),
        )
        record_mistake_if_wrong(g.user["id"], question_id, is_correct, normalized)

        # Keep practice attempt aggregate stats fresh
        agg = db.execute(
            """
            SELECT COUNT(*) AS att,
                   COALESCE(SUM(CASE WHEN is_correct = 1 THEN 1 ELSE 0 END), 0) AS cor,
                   COALESCE(SUM(CASE WHEN is_correct = 0 THEN 1 ELSE 0 END), 0) AS inc,
                   COALESCE(SUM(marks_awarded), 0) AS sc
            FROM user_answers
            WHERE attempt_id = ? AND is_correct IS NOT NULL
            """,
            (attempt_id,),
        ).fetchone()
        att_cnt = int(agg["att"])
        cor_cnt = int(agg["cor"])
        inc_cnt = int(agg["inc"])
        acc = round((cor_cnt / att_cnt) * 100, 1) if att_cnt else 0.0
        db.execute(
            """
            UPDATE test_attempts
            SET attempted_count = ?, correct_count = ?, incorrect_count = ?,
                unattempted_count = ?, score = ?, accuracy = ?
            WHERE id = ?
            """,
            (
                att_cnt,
                cor_cnt,
                inc_cnt,
                max(0, attempt["total_questions"] - att_cnt),
                round(float(agg["sc"]), 2),
                acc,
                attempt_id,
            ),
        )
        db.commit()

        # Return full explanation in practice mode
        q_revealed = get_question_with_options(question_id, include_answer=True, user_id=g.user["id"])
        return jsonify(
            {
                "ok": True,
                "mode": "practice",
                "selected_answer": normalized,
                "is_correct": is_correct,
                "marks_awarded": marks_awarded,
                "correct_answer": q_revealed["correct_answer"],
                "explanation": q_revealed["explanation"],
                "options": q_revealed["options"],
            }
        )

    # Test Mode (answers hidden until final submit!)
    db.execute(
        """
        INSERT INTO user_answers
        (attempt_id, user_id, question_id, selected_answer, is_correct, marks_awarded, answered_at)
        VALUES (?, ?, ?, ?, NULL, 0, datetime('now'))
        ON CONFLICT(attempt_id, question_id) DO UPDATE SET
            selected_answer = excluded.selected_answer,
            is_correct = NULL,
            marks_awarded = 0,
            answered_at = datetime('now')
        """,
        (attempt_id, g.user["id"], question_id, normalized if normalized else None),
    )
    db.commit()
    return jsonify(
        {
            "ok": True,
            "mode": "test_mode",
            "selected_answer": normalized,
            "saved": True,
        }
    )


@practice_bp.route("/api/practice/<int:attempt_id>/finish", methods=["POST"])
@student_required
def api_practice_finish(attempt_id: int):
    require_csrf()
    db = get_db()
    attempt = db.execute(
        "SELECT * FROM test_attempts WHERE id = ? AND user_id = ?",
        (attempt_id, g.user["id"]),
    ).fetchone()
    if not attempt:
        return jsonify({"ok": False, "error": "Practice session not found."}), 404

    finalize_attempt(attempt_id, auto_submitted=False)
    return jsonify(
        {
            "ok": True,
            "redirect_url": url_for("tests.test_result", attempt_id=attempt_id),
        }
    )
