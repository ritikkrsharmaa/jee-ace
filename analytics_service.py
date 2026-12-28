from datetime import datetime, timedelta, timezone
from typing import Any
from database.db import get_db


def get_student_overview(user_id: int) -> dict[str, Any]:
    db = get_db()

    # Totals across all evaluated answers (practice + submitted mock/test modes)
    totals = db.execute(
        """
        SELECT COUNT(*) AS attempted,
               COALESCE(SUM(CASE WHEN ua.is_correct = 1 THEN 1 ELSE 0 END), 0) AS correct,
               COALESCE(SUM(CASE WHEN ua.is_correct = 0 THEN 1 ELSE 0 END), 0) AS incorrect
        FROM user_answers ua
        JOIN test_attempts ta ON ta.id = ua.attempt_id
        WHERE ua.user_id = ?
          AND ua.is_correct IS NOT NULL
          AND (ta.mode = 'practice' OR ta.status IN ('submitted', 'auto_submitted'))
        """,
        (user_id,),
    ).fetchone()

    attempted = int(totals["attempted"] or 0)
    correct = int(totals["correct"] or 0)
    incorrect = int(totals["incorrect"] or 0)
    accuracy = round((correct / attempted) * 100, 1) if attempted > 0 else 0.0

    # Today's UTC date activity
    today_row = db.execute(
        """
        SELECT COUNT(*) AS attempted,
               COALESCE(SUM(CASE WHEN ua.is_correct = 1 THEN 1 ELSE 0 END), 0) AS correct,
               COALESCE(SUM(CASE WHEN ua.is_correct = 0 THEN 1 ELSE 0 END), 0) AS incorrect
        FROM user_answers ua
        JOIN test_attempts ta ON ta.id = ua.attempt_id
        WHERE ua.user_id = ?
          AND ua.is_correct IS NOT NULL
          AND date(ua.answered_at) = date('now')
          AND (ta.mode = 'practice' OR ta.status IN ('submitted', 'auto_submitted'))
        """,
        (user_id,),
    ).fetchone()

    today_stats = {
        "attempted": int(today_row["attempted"] or 0),
        "correct": int(today_row["correct"] or 0),
        "incorrect": int(today_row["incorrect"] or 0),
    }

    # Weekly activity (last 7 days including today)
    weekly_rows = db.execute(
        """
        SELECT date(ua.answered_at) AS day,
               COUNT(*) AS attempted,
               COALESCE(SUM(CASE WHEN ua.is_correct = 1 THEN 1 ELSE 0 END), 0) AS correct
        FROM user_answers ua
        JOIN test_attempts ta ON ta.id = ua.attempt_id
        WHERE ua.user_id = ?
          AND ua.is_correct IS NOT NULL
          AND date(ua.answered_at) >= date('now', '-6 days')
          AND (ta.mode = 'practice' OR ta.status IN ('submitted', 'auto_submitted'))
        GROUP BY date(ua.answered_at)
        """,
        (user_id,),
    ).fetchall()
    weekly_map = {r["day"]: {"attempted": r["attempted"], "correct": r["correct"]} for r in weekly_rows}

    today_dt = datetime.now(timezone.utc).date()
    weekly_activity = []
    for offset in range(6, -1, -1):
        d = today_dt - timedelta(days=offset)
        key = d.strftime("%Y-%m-%d")
        entry = weekly_map.get(key, {"attempted": 0, "correct": 0})
        weekly_activity.append(
            {
                "date": key,
                "label": d.strftime("%a"),
                "attempted": int(entry["attempted"]),
                "correct": int(entry["correct"]),
            }
        )

    # Subject-wise breakdown
    subj_rows = db.execute(
        """
        SELECT s.id, s.name, s.code, s.slug, s.accent_color,
               COUNT(DISTINCT q.id) AS total_questions,
               COUNT(ua.id) AS attempted,
               COALESCE(SUM(CASE WHEN ua.is_correct = 1 THEN 1 ELSE 0 END), 0) AS correct,
               COALESCE(SUM(CASE WHEN ua.is_correct = 0 THEN 1 ELSE 0 END), 0) AS incorrect
        FROM subjects s
        LEFT JOIN questions q ON q.subject_id = s.id
        LEFT JOIN (
            SELECT ua_in.id, ua_in.question_id, ua_in.is_correct
            FROM user_answers ua_in
            JOIN test_attempts ta_in ON ta_in.id = ua_in.attempt_id
            WHERE ua_in.user_id = ?
              AND ua_in.is_correct IS NOT NULL
              AND (ta_in.mode = 'practice' OR ta_in.status IN ('submitted', 'auto_submitted'))
        ) ua ON ua.question_id = q.id
        GROUP BY s.id
        ORDER BY s.display_order, s.name
        """,
        (user_id,),
    ).fetchall()
    subject_performance = []
    for r in subj_rows:
        att = int(r["attempted"] or 0)
        cor = int(r["correct"] or 0)
        subject_performance.append(
            {
                "id": r["id"],
                "name": r["name"],
                "code": r["code"],
                "slug": r["slug"],
                "color": r["accent_color"],
                "total_questions": int(r["total_questions"] or 0),
                "attempted": att,
                "correct": cor,
                "incorrect": int(r["incorrect"] or 0),
                "accuracy": round((cor / att) * 100, 1) if att > 0 else 0.0,
            }
        )

    # Weak chapters (chapters with at least 1 attempt, sorted by lowest accuracy & most incorrect)
    weak_rows = db.execute(
        """
        SELECT c.id AS chapter_id, c.name AS chapter_name,
               s.id AS subject_id, s.name AS subject_name, s.accent_color AS subject_color,
               COUNT(ua.id) AS attempted,
               SUM(CASE WHEN ua.is_correct = 1 THEN 1 ELSE 0 END) AS correct,
               SUM(CASE WHEN ua.is_correct = 0 THEN 1 ELSE 0 END) AS incorrect
        FROM user_answers ua
        JOIN test_attempts ta ON ta.id = ua.attempt_id
        JOIN questions q ON q.id = ua.question_id
        JOIN chapters c ON c.id = q.chapter_id
        JOIN subjects s ON s.id = q.subject_id
        WHERE ua.user_id = ?
          AND ua.is_correct IS NOT NULL
          AND (ta.mode = 'practice' OR ta.status IN ('submitted', 'auto_submitted'))
        GROUP BY c.id
        HAVING incorrect > 0 OR (CAST(correct AS REAL) / COUNT(ua.id)) < 0.75
        ORDER BY (CAST(correct AS REAL) / COUNT(ua.id)) ASC, incorrect DESC
        LIMIT 5
        """,
        (user_id,),
    ).fetchall()
    weak_chapters = []
    for r in weak_rows:
        att = int(r["attempted"])
        cor = int(r["correct"])
        weak_chapters.append(
            {
                "chapter_id": r["chapter_id"],
                "chapter_name": r["chapter_name"],
                "subject_id": r["subject_id"],
                "subject_name": r["subject_name"],
                "subject_color": r["subject_color"],
                "attempted": att,
                "correct": cor,
                "incorrect": int(r["incorrect"]),
                "accuracy": round((cor / att) * 100, 1) if att > 0 else 0.0,
            }
        )

    # Recent mock test scores
    recent_tests = [
        dict(r)
        for r in db.execute(
            """
            SELECT id, title, mode, status, score, max_marks, accuracy,
                   correct_count, incorrect_count, unattempted_count,
                   time_spent_seconds, submitted_at, started_at
            FROM test_attempts
            WHERE user_id = ?
              AND mode IN ('mock_test', 'test_mode')
              AND status IN ('submitted', 'auto_submitted')
            ORDER BY submitted_at DESC, id DESC
            LIMIT 6
            """,
            (user_id,),
        ).fetchall()
    ]

    # Active in-progress mock tests (for Continue card)
    active_attempt = db.execute(
        """
        SELECT id, title, mode, started_at, expires_at, total_questions
        FROM test_attempts
        WHERE user_id = ? AND status = 'in_progress' AND mode IN ('mock_test', 'test_mode')
        ORDER BY started_at DESC
        LIMIT 1
        """,
        (user_id,),
    ).fetchone()

    # Last practiced chapter
    last_practiced = db.execute(
        """
        SELECT c.id AS chapter_id, c.name AS chapter_name,
               s.id AS subject_id, s.name AS subject_name, s.accent_color AS subject_color,
               MAX(ua.answered_at) AS last_at
        FROM user_answers ua
        JOIN questions q ON q.id = ua.question_id
        JOIN chapters c ON c.id = q.chapter_id
        JOIN subjects s ON s.id = q.subject_id
        WHERE ua.user_id = ?
        GROUP BY c.id
        ORDER BY last_at DESC
        LIMIT 1
        """,
        (user_id,),
    ).fetchone()

    bookmarks_count = db.execute(
        "SELECT COUNT(*) FROM bookmarks WHERE user_id = ?", (user_id,)
    ).fetchone()[0]
    mistakes_unrevised = db.execute(
        "SELECT COUNT(*) FROM mistakes WHERE user_id = ? AND is_revised = 0", (user_id,)
    ).fetchone()[0]
    mistakes_total = db.execute(
        "SELECT COUNT(*) FROM mistakes WHERE user_id = ?", (user_id,)
    ).fetchone()[0]

    return {
        "attempted": attempted,
        "correct": correct,
        "incorrect": incorrect,
        "accuracy": accuracy,
        "today": today_stats,
        "weekly_activity": weekly_activity,
        "subject_performance": subject_performance,
        "weak_chapters": weak_chapters,
        "recent_tests": recent_tests,
        "active_attempt": dict(active_attempt) if active_attempt else None,
        "last_practiced": dict(last_practiced) if last_practiced else None,
        "bookmarks_count": int(bookmarks_count),
        "mistakes_unrevised": int(mistakes_unrevised),
        "mistakes_total": int(mistakes_total),
    }


def get_full_analytics(user_id: int) -> dict[str, Any]:
    overview = get_student_overview(user_id)
    db = get_db()

    # Score history (all submitted tests chronologically)
    score_history = [
        dict(r)
        for r in db.execute(
            """
            SELECT id, title, score, max_marks, accuracy, submitted_at,
                   CASE WHEN max_marks > 0 THEN ROUND((score / max_marks) * 100, 1) ELSE 0 END AS score_pct
            FROM test_attempts
            WHERE user_id = ?
              AND mode IN ('mock_test', 'test_mode')
              AND status IN ('submitted', 'auto_submitted')
            ORDER BY submitted_at ASC, id ASC
            """,
            (user_id,),
        ).fetchall()
    ]

    # Chapter-wise performance across all attempts
    chapter_rows = db.execute(
        """
        SELECT c.id AS chapter_id, c.name AS chapter_name,
               s.name AS subject_name, s.accent_color AS subject_color,
               COUNT(ua.id) AS attempted,
               SUM(CASE WHEN ua.is_correct = 1 THEN 1 ELSE 0 END) AS correct,
               SUM(CASE WHEN ua.is_correct = 0 THEN 1 ELSE 0 END) AS incorrect
        FROM user_answers ua
        JOIN test_attempts ta ON ta.id = ua.attempt_id
        JOIN questions q ON q.id = ua.question_id
        JOIN chapters c ON c.id = q.chapter_id
        JOIN subjects s ON s.id = q.subject_id
        WHERE ua.user_id = ?
          AND ua.is_correct IS NOT NULL
          AND (ta.mode = 'practice' OR ta.status IN ('submitted', 'auto_submitted'))
        GROUP BY c.id
        ORDER BY (CAST(correct AS REAL) / COUNT(ua.id)) ASC, attempted DESC
        """,
        (user_id,),
    ).fetchall()
    chapter_breakdown = []
    for r in chapter_rows:
        att = int(r["attempted"])
        cor = int(r["correct"])
        chapter_breakdown.append(
            {
                "chapter_id": r["chapter_id"],
                "chapter_name": r["chapter_name"],
                "subject_name": r["subject_name"],
                "subject_color": r["subject_color"],
                "attempted": att,
                "correct": cor,
                "incorrect": int(r["incorrect"]),
                "accuracy": round((cor / att) * 100, 1) if att > 0 else 0.0,
            }
        )

    # Difficulty breakdown
    diff_rows = db.execute(
        """
        SELECT q.difficulty,
               COUNT(ua.id) AS attempted,
               SUM(CASE WHEN ua.is_correct = 1 THEN 1 ELSE 0 END) AS correct,
               SUM(CASE WHEN ua.is_correct = 0 THEN 1 ELSE 0 END) AS incorrect
        FROM user_answers ua
        JOIN test_attempts ta ON ta.id = ua.attempt_id
        JOIN questions q ON q.id = ua.question_id
        WHERE ua.user_id = ?
          AND ua.is_correct IS NOT NULL
          AND (ta.mode = 'practice' OR ta.status IN ('submitted', 'auto_submitted'))
        GROUP BY q.difficulty
        """,
        (user_id,),
    ).fetchall()
    diff_map = {r["difficulty"]: dict(r) for r in diff_rows}
    difficulty_stats = []
    for level in ("Easy", "Medium", "Hard"):
        row = diff_map.get(level, {"attempted": 0, "correct": 0, "incorrect": 0})
        att = int(row["attempted"] or 0)
        cor = int(row["correct"] or 0)
        difficulty_stats.append(
            {
                "difficulty": level,
                "attempted": att,
                "correct": cor,
                "incorrect": int(row["incorrect"] or 0),
                "accuracy": round((cor / att) * 100, 1) if att > 0 else 0.0,
            }
        )

    overview["score_history"] = score_history
    overview["chapter_breakdown"] = chapter_breakdown
    overview["difficulty_stats"] = difficulty_stats
    return overview
