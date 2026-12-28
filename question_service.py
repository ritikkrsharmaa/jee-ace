from typing import Any
from database.db import get_db


def normalize_choice_answer(raw: str | list[str] | None) -> str:
    if raw is None:
        return ""
    if isinstance(raw, list):
        tokens = [str(x).strip().upper() for x in raw if str(x).strip()]
    else:
        tokens = [p.strip().upper() for p in str(raw).split(",") if p.strip()]
    unique_sorted = sorted(set(tokens))
    return ",".join(unique_sorted)


def evaluate_answer(
    question_row: dict[str, Any],
    submitted_raw: str | list[str] | None,
    marks_override: float | None = None,
    negative_override: float | None = None,
) -> tuple[bool | None, float, str]:
    """Evaluate a student's submitted answer strictly against database truth.

    Returns (is_correct, marks_awarded, normalized_answer).
    is_correct is None when unattempted.
    """
    q_type = question_row["question_type"]
    marks = float(marks_override if marks_override is not None else question_row["marks"])
    neg_marks = float(
        negative_override if negative_override is not None else question_row["negative_marks"]
    )

    if q_type in ("single_mcq", "multi_mcq"):
        normalized = normalize_choice_answer(submitted_raw)
        if not normalized:
            return None, 0.0, ""
        expected = normalize_choice_answer(question_row["correct_answer"])
        if q_type == "single_mcq" and "," in normalized:
            # Guard against multiple options sent for single MCQ
            return False, -neg_marks, normalized
        if normalized == expected:
            return True, marks, normalized
        return False, -neg_marks, normalized

    # Numerical answer
    if submitted_raw is None:
        return None, 0.0, ""
    text = str(submitted_raw).strip()
    if text == "":
        return None, 0.0, ""
    try:
        submitted_val = float(text)
    except ValueError:
        return False, -neg_marks, text

    try:
        expected_val = float(str(question_row["correct_answer"]).strip())
    except ValueError:
        return False, 0.0, text

    tolerance = float(question_row.get("numerical_tolerance") or 0.01)
    if abs(submitted_val - expected_val) <= tolerance:
        return True, marks, text
    return False, -neg_marks, text


def get_question_with_options(
    question_id: int,
    include_answer: bool = False,
    user_id: int | None = None,
) -> dict[str, Any] | None:
    db = get_db()
    row = db.execute(
        """
        SELECT q.*, s.name AS subject_name, s.code AS subject_code, s.accent_color AS subject_color,
               c.name AS chapter_name
        FROM questions q
        JOIN subjects s ON s.id = q.subject_id
        JOIN chapters c ON c.id = q.chapter_id
        WHERE q.id = ?
        """,
        (question_id,),
    ).fetchone()
    if not row:
        return None

    data = dict(row)
    options = db.execute(
        """
        SELECT option_label, option_text, is_correct
        FROM question_options
        WHERE question_id = ?
        ORDER BY display_order, option_label
        """,
        (question_id,),
    ).fetchall()

    formatted_options = []
    for opt in options:
        item = {
            "label": opt["option_label"],
            "text": opt["option_text"],
        }
        if include_answer:
            item["is_correct"] = bool(opt["is_correct"])
        formatted_options.append(item)

    data["options"] = formatted_options

    if not include_answer:
        data.pop("correct_answer", None)
        data.pop("explanation", None)
        data.pop("numerical_tolerance", None)

    if user_id is not None:
        bm = db.execute(
            "SELECT 1 FROM bookmarks WHERE user_id = ? AND question_id = ?",
            (user_id, question_id),
        ).fetchone()
        data["is_bookmarked"] = bm is not None

        note = db.execute(
            "SELECT note_text FROM student_notes WHERE user_id = ? AND question_id = ?",
            (user_id, question_id),
        ).fetchone()
        data["note_text"] = note["note_text"] if note else ""

    return data


def record_mistake_if_wrong(
    user_id: int,
    question_id: int,
    is_correct: bool | None,
    submitted_answer: str,
) -> None:
    if is_correct is not False:
        return
    db = get_db()
    existing = db.execute(
        "SELECT id, wrong_count FROM mistakes WHERE user_id = ? AND question_id = ?",
        (user_id, question_id),
    ).fetchone()
    if existing:
        db.execute(
            """
            UPDATE mistakes
            SET wrong_count = wrong_count + 1,
                last_wrong_answer = ?,
                last_attempted_at = datetime('now'),
                is_revised = 0,
                revised_at = NULL
            WHERE id = ?
            """,
            (submitted_answer, existing["id"]),
        )
    else:
        db.execute(
            """
            INSERT INTO mistakes (user_id, question_id, wrong_count, last_wrong_answer, is_revised)
            VALUES (?, ?, 1, ?, 0)
            """,
            (user_id, question_id, submitted_answer),
        )


def get_subjects_with_chapters(include_inactive: bool = False) -> list[dict[str, Any]]:
    db = get_db()
    subjects = db.execute(
        "SELECT * FROM subjects ORDER BY display_order, name"
    ).fetchall()
    result = []
    for s in subjects:
        ch_query = """
            SELECT c.*,
                   (SELECT COUNT(*) FROM questions q WHERE q.chapter_id = c.id) AS question_count
            FROM chapters c
            WHERE c.subject_id = ?
        """
        if not include_inactive:
            ch_query += " AND c.is_active = 1"
        ch_query += " ORDER BY c.display_order, c.name"
        chapters = [dict(c) for c in db.execute(ch_query, (s["id"],)).fetchall()]
        total_q = sum(c["question_count"] for c in chapters)
        s_dict = dict(s)
        s_dict["chapters"] = chapters
        s_dict["chapter_count"] = len(chapters)
        s_dict["question_count"] = total_q
        result.append(s_dict)
    return result
