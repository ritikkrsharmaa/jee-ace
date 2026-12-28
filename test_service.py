import json
from datetime import datetime, timedelta, timezone
from typing import Any
from database.db import get_db
from models.question_service import evaluate_answer, record_mistake_if_wrong


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def format_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def parse_utc(text: str | None) -> datetime | None:
    if not text:
        return None
    try:
        dt = datetime.strptime(text[:19], "%Y-%m-%d %H:%M:%S")
        return dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def recalculate_test_totals(test_id: int) -> None:
    db = get_db()
    row = db.execute(
        """
        SELECT COUNT(*) AS cnt,
               COALESCE(SUM(COALESCE(tq.marks_override, q.marks)), 0) AS total_marks
        FROM test_questions tq
        JOIN questions q ON q.id = tq.question_id
        WHERE tq.test_id = ?
        """,
        (test_id,),
    ).fetchone()
    db.execute(
        """
        UPDATE mock_tests
        SET question_count = ?, total_marks = ?, updated_at = datetime('now')
        WHERE id = ?
        """,
        (row["cnt"], round(float(row["total_marks"]), 2), test_id),
    )


def finalize_attempt(attempt_id: int, auto_submitted: bool = False) -> dict[str, Any]:
    """Evaluate all answers for an attempt, persist scores, and log mistakes."""
    db = get_db()
    attempt = db.execute(
        "SELECT * FROM test_attempts WHERE id = ?", (attempt_id,)
    ).fetchone()
    if not attempt:
        raise ValueError("Attempt not found.")

    if attempt["status"] in ("submitted", "auto_submitted"):
        return dict(attempt)

    metadata = json.loads(attempt["metadata_json"] or "{}")
    q_ids_order: list[int] = metadata.get("question_ids", [])

    # Fetch question rows along with any test overrides
    if attempt["test_id"]:
        t_rows = db.execute(
            """
            SELECT q.*, tq.marks_override, tq.negative_marks_override, tq.question_order
            FROM test_questions tq
            JOIN questions q ON q.id = tq.question_id
            WHERE tq.test_id = ?
            ORDER BY tq.question_order, tq.id
            """,
            (attempt["test_id"],),
        ).fetchall()
        questions_list = [dict(r) for r in t_rows]
    else:
        questions_list = []
        for q_id in q_ids_order:
            r = db.execute("SELECT * FROM questions WHERE id = ?", (q_id,)).fetchone()
            if r:
                d = dict(r)
                d["marks_override"] = None
                d["negative_marks_override"] = None
                questions_list.append(d)

    existing_answers = {
        r["question_id"]: dict(r)
        for r in db.execute(
            "SELECT * FROM user_answers WHERE attempt_id = ?", (attempt_id,)
        ).fetchall()
    }

    total_q = len(questions_list)
    attempted_count = 0
    correct_count = 0
    incorrect_count = 0
    score = 0.0
    max_marks = 0.0

    for q in questions_list:
        q_marks = float(q["marks_override"] if q["marks_override"] is not None else q["marks"])
        max_marks += q_marks
        ans_row = existing_answers.get(q["id"])
        submitted_raw = ans_row["selected_answer"] if ans_row else None

        is_correct, marks_awarded, normalized = evaluate_answer(
            q,
            submitted_raw,
            marks_override=q["marks_override"],
            negative_override=q["negative_marks_override"],
        )

        if is_correct is None:
            is_correct_db = None
        elif is_correct:
            is_correct_db = 1
            attempted_count += 1
            correct_count += 1
        else:
            is_correct_db = 0
            attempted_count += 1
            incorrect_count += 1
            record_mistake_if_wrong(attempt["user_id"], q["id"], False, normalized)

        score += marks_awarded

        if ans_row:
            db.execute(
                """
                UPDATE user_answers
                SET selected_answer = ?, is_correct = ?, marks_awarded = ?, answered_at = datetime('now')
                WHERE id = ?
                """,
                (normalized if normalized else None, is_correct_db, marks_awarded, ans_row["id"]),
            )
        else:
            db.execute(
                """
                INSERT INTO user_answers
                (attempt_id, user_id, question_id, selected_answer, is_marked_for_review, is_correct, marks_awarded)
                VALUES (?, ?, ?, NULL, 0, NULL, 0)
                """,
                (attempt_id, attempt["user_id"], q["id"]),
            )

    unattempted_count = max(0, total_q - attempted_count)
    accuracy = round((correct_count / attempted_count) * 100, 1) if attempted_count > 0 else 0.0

    now_dt = utc_now()
    started_dt = parse_utc(attempt["started_at"]) or now_dt
    elapsed = max(0, int((now_dt - started_dt).total_seconds()))
    duration_limit = metadata.get("duration_minutes")
    if duration_limit:
        elapsed = min(elapsed, int(duration_limit) * 60)

    status = "auto_submitted" if auto_submitted else "submitted"
    db.execute(
        """
        UPDATE test_attempts
        SET status = ?,
            submitted_at = ?,
            time_spent_seconds = ?,
            total_questions = ?,
            attempted_count = ?,
            correct_count = ?,
            incorrect_count = ?,
            unattempted_count = ?,
            score = ?,
            max_marks = ?,
            accuracy = ?
        WHERE id = ?
        """,
        (
            status,
            format_utc(now_dt),
            elapsed,
            total_q,
            attempted_count,
            correct_count,
            incorrect_count,
            unattempted_count,
            round(score, 2),
            round(max_marks, 2),
            accuracy,
            attempt_id,
        ),
    )
    db.commit()

    updated = db.execute("SELECT * FROM test_attempts WHERE id = ?", (attempt_id,)).fetchone()
    return dict(updated)


def check_and_auto_submit_if_expired(attempt_row: dict[str, Any]) -> dict[str, Any]:
    if attempt_row["status"] != "in_progress":
        return attempt_row
    expires_dt = parse_utc(attempt_row.get("expires_at"))
    if expires_dt and utc_now() >= expires_dt:
        return finalize_attempt(attempt_row["id"], auto_submitted=True)
    return attempt_row


def get_attempt_result_breakdown(attempt_id: int, user_id: int | None = None) -> dict[str, Any] | None:
    db = get_db()
    query = "SELECT * FROM test_attempts WHERE id = ?"
    params: list[Any] = [attempt_id]
    if user_id is not None:
        query += " AND user_id = ?"
        params.append(user_id)
    attempt = db.execute(query, params).fetchone()
    if not attempt:
        return None
    attempt_dict = dict(attempt)
    if attempt_dict["status"] == "in_progress":
        attempt_dict = check_and_auto_submit_if_expired(attempt_dict)
        if attempt_dict["status"] == "in_progress":
            return {"attempt": attempt_dict, "in_progress": True}

    metadata = json.loads(attempt_dict["metadata_json"] or "{}")
    if attempt_dict["test_id"]:
        rows = db.execute(
            """
            SELECT q.*, s.name AS subject_name, s.accent_color AS subject_color,
                   c.name AS chapter_name,
                   COALESCE(tq.marks_override, q.marks) AS effective_marks,
                   COALESCE(tq.negative_marks_override, q.negative_marks) AS effective_negative,
                   ua.selected_answer, ua.is_marked_for_review, ua.is_correct, ua.marks_awarded
            FROM test_questions tq
            JOIN questions q ON q.id = tq.question_id
            JOIN subjects s ON s.id = q.subject_id
            JOIN chapters c ON c.id = q.chapter_id
            LEFT JOIN user_answers ua ON ua.attempt_id = ? AND ua.question_id = q.id
            WHERE tq.test_id = ?
            ORDER BY tq.question_order, tq.id
            """,
            (attempt_id, attempt_dict["test_id"]),
        ).fetchall()
    else:
        q_ids = metadata.get("question_ids", [])
        rows = []
        for q_id in q_ids:
            r = db.execute(
                """
                SELECT q.*, s.name AS subject_name, s.accent_color AS subject_color,
                       c.name AS chapter_name,
                       q.marks AS effective_marks,
                       q.negative_marks AS effective_negative,
                       ua.selected_answer, ua.is_marked_for_review, ua.is_correct, ua.marks_awarded
                FROM questions q
                JOIN subjects s ON s.id = q.subject_id
                JOIN chapters c ON c.id = q.chapter_id
                LEFT JOIN user_answers ua ON ua.attempt_id = ? AND ua.question_id = q.id
                WHERE q.id = ?
                """,
                (attempt_id, q_id),
            ).fetchone()
            if r:
                rows.append(r)

    questions_review = []
    subject_stats: dict[str, dict[str, Any]] = {}
    chapter_stats: dict[str, dict[str, Any]] = {}

    for r in rows:
        item = dict(r)
        opts = db.execute(
            """
            SELECT option_label, option_text, is_correct
            FROM question_options
            WHERE question_id = ?
            ORDER BY display_order, option_label
            """,
            (item["id"],),
        ).fetchall()
        item["options"] = [dict(o) for o in opts]
        questions_review.append(item)

        s_name = item["subject_name"]
        s_bucket = subject_stats.setdefault(
            s_name,
            {
                "subject": s_name,
                "color": item["subject_color"],
                "total": 0,
                "attempted": 0,
                "correct": 0,
                "incorrect": 0,
                "unattempted": 0,
                "score": 0.0,
                "max_marks": 0.0,
            },
        )
        c_key = f"{s_name} — {item['chapter_name']}"
        c_bucket = chapter_stats.setdefault(
            c_key,
            {
                "subject": s_name,
                "chapter": item["chapter_name"],
                "color": item["subject_color"],
                "total": 0,
                "attempted": 0,
                "correct": 0,
                "incorrect": 0,
                "score": 0.0,
                "max_marks": 0.0,
            },
        )

        eff_marks = float(item["effective_marks"])
        awarded = float(item["marks_awarded"] or 0.0)
        is_c = item["is_correct"]

        for b in (s_bucket, c_bucket):
            b["total"] += 1
            b["max_marks"] += eff_marks
            b["score"] += awarded
            if is_c == 1:
                b["attempted"] += 1
                b["correct"] += 1
            elif is_c == 0:
                b["attempted"] += 1
                b["incorrect"] += 1
            elif "unattempted" in b:
                b["unattempted"] += 1

    for b in subject_stats.values():
        b["accuracy"] = round((b["correct"] / b["attempted"]) * 100, 1) if b["attempted"] else 0.0
        b["score"] = round(b["score"], 2)
        b["max_marks"] = round(b["max_marks"], 2)

    for b in chapter_stats.values():
        b["accuracy"] = round((b["correct"] / b["attempted"]) * 100, 1) if b["attempted"] else 0.0
        b["score"] = round(b["score"], 2)
        b["max_marks"] = round(b["max_marks"], 2)

    return {
        "attempt": attempt_dict,
        "in_progress": False,
        "questions": questions_review,
        "subject_stats": list(subject_stats.values()),
        "chapter_stats": sorted(chapter_stats.values(), key=lambda x: x["accuracy"]),
    }


def create_mock_attempt(user_id: int, test_row: dict[str, Any]) -> int:
    db = get_db()
    now_dt = utc_now()
    duration_min = int(test_row["duration_minutes"])
    expires_dt = now_dt + timedelta(minutes=duration_min)
    q_ids = [
        r["question_id"]
        for r in db.execute(
            "SELECT question_id FROM test_questions WHERE test_id = ? ORDER BY question_order, id",
            (test_row["id"],),
        ).fetchall()
    ]
    metadata = {
        "duration_minutes": duration_min,
        "question_ids": q_ids,
    }
    cur = db.execute(
        """
        INSERT INTO test_attempts
        (user_id, test_id, mode, title, status, started_at, expires_at,
         total_questions, max_marks, metadata_json)
        VALUES (?, ?, 'mock_test', ?, 'in_progress', ?, ?, ?, ?, ?)
        """,
        (
            user_id,
            test_row["id"],
            test_row["title"],
            format_utc(now_dt),
            format_utc(expires_dt),
            len(q_ids),
            float(test_row["total_marks"]),
            json.dumps(metadata),
        ),
    )
    attempt_id = cur.lastrowid
    db.commit()
    return attempt_id
