import os
import re
import uuid
from flask import Blueprint, current_app, flash, g, jsonify, redirect, render_template, request, url_for
from werkzeug.utils import secure_filename
from database.db import get_db
from models.auth_helpers import admin_required, require_csrf
from models.question_service import get_subjects_with_chapters, normalize_choice_answer
from models.test_service import recalculate_test_totals

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


def _slugify(value: str) -> str:
    value = value.lower().strip()
    return re.sub(r"[^a-z0-9]+", "-", value).strip("-")


def _allowed_image(filename: str) -> bool:
    if "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].lower()
    return ext in current_app.config["ALLOWED_IMAGE_EXTENSIONS"]


def _save_uploaded_image(file_storage) -> str | None:
    if not file_storage or not file_storage.filename:
        return None
    if not _allowed_image(file_storage.filename):
        raise ValueError("Only PNG, JPG, JPEG, WEBP, or GIF images are allowed.")
    ext = secure_filename(file_storage.filename).rsplit(".", 1)[1].lower()
    unique_name = f"q_{uuid.uuid4().hex}.{ext}"
    os.makedirs(current_app.config["UPLOAD_FOLDER"], exist_ok=True)
    file_storage.save(os.path.join(current_app.config["UPLOAD_FOLDER"], unique_name))
    return unique_name


def _delete_uploaded_image(filename: str | None) -> None:
    if not filename:
        return
    path = os.path.join(current_app.config["UPLOAD_FOLDER"], os.path.basename(filename))
    if os.path.isfile(path):
        try:
            os.remove(path)
        except OSError:
            pass


@admin_bp.route("/")
@admin_bp.route("/dashboard")
@admin_required
def dashboard():
    db = get_db()
    stats = {
        "questions": db.execute("SELECT COUNT(*) FROM questions").fetchone()[0],
        "sample_questions": db.execute("SELECT COUNT(*) FROM questions WHERE is_sample = 1").fetchone()[0],
        "chapters": db.execute("SELECT COUNT(*) FROM chapters").fetchone()[0],
        "mock_tests": db.execute("SELECT COUNT(*) FROM mock_tests WHERE test_type = 'preset'").fetchone()[0],
        "students": db.execute("SELECT COUNT(*) FROM users WHERE role = 'student'").fetchone()[0],
        "attempts": db.execute("SELECT COUNT(*) FROM test_attempts WHERE status IN ('submitted','auto_submitted')").fetchone()[0],
    }

    subject_breakdown = [
        dict(r)
        for r in db.execute(
            """
            SELECT s.name, s.accent_color,
                   (SELECT COUNT(*) FROM chapters c WHERE c.subject_id = s.id) AS chapters,
                   (SELECT COUNT(*) FROM questions q WHERE q.subject_id = s.id) AS questions
            FROM subjects s ORDER BY s.display_order
            """
        ).fetchall()
    ]

    recent_questions = [
        dict(r)
        for r in db.execute(
            """
            SELECT q.id, q.statement, q.question_type, q.difficulty, q.is_sample, q.created_at,
                   s.name AS subject_name, s.accent_color AS subject_color, c.name AS chapter_name
            FROM questions q
            JOIN subjects s ON s.id = q.subject_id
            JOIN chapters c ON c.id = q.chapter_id
            ORDER BY q.id DESC LIMIT 6
            """
        ).fetchall()
    ]

    recent_attempts = [
        dict(r)
        for r in db.execute(
            """
            SELECT ta.id, ta.title, ta.mode, ta.score, ta.max_marks, ta.accuracy, ta.submitted_at,
                   u.name AS student_name
            FROM test_attempts ta
            JOIN users u ON u.id = ta.user_id
            WHERE ta.status IN ('submitted', 'auto_submitted')
            ORDER BY ta.submitted_at DESC LIMIT 6
            """
        ).fetchall()
    ]

    return render_template(
        "admin/dashboard.html",
        stats=stats,
        subject_breakdown=subject_breakdown,
        recent_questions=recent_questions,
        recent_attempts=recent_attempts,
    )


# --------------------------- QUESTION BANK ---------------------------
@admin_bp.route("/questions")
@admin_required
def questions_list():
    subject_id = request.args.get("subject_id", type=int)
    chapter_id = request.args.get("chapter_id", type=int)
    difficulty = request.args.get("difficulty", "").strip()
    q_type = request.args.get("q_type", "").strip()
    search = request.args.get("q", "").strip()

    db = get_db()
    subjects_data = get_subjects_with_chapters(include_inactive=True)

    sql = """
        SELECT q.*, s.name AS subject_name, s.accent_color AS subject_color, c.name AS chapter_name
        FROM questions q
        JOIN subjects s ON s.id = q.subject_id
        JOIN chapters c ON c.id = q.chapter_id
        WHERE 1=1
    """
    params: list = []
    if subject_id:
        sql += " AND q.subject_id = ?"
        params.append(subject_id)
    if chapter_id:
        sql += " AND q.chapter_id = ?"
        params.append(chapter_id)
    if difficulty in ("Easy", "Medium", "Hard"):
        sql += " AND q.difficulty = ?"
        params.append(difficulty)
    if q_type in ("single_mcq", "multi_mcq", "numerical"):
        sql += " AND q.question_type = ?"
        params.append(q_type)
    if search:
        sql += " AND (q.statement LIKE ? OR c.name LIKE ?)"
        params.extend([f"%{search}%", f"%{search}%"])

    sql += " ORDER BY q.id DESC"
    rows = [dict(r) for r in db.execute(sql, params).fetchall()]

    return render_template(
        "admin/questions.html",
        questions=rows,
        subjects=subjects_data,
        filters={
            "subject_id": subject_id,
            "chapter_id": chapter_id,
            "difficulty": difficulty,
            "q_type": q_type,
            "q": search,
        },
    )


def _extract_and_validate_question_form(form, files, existing_image: str | None = None):
    errors = []
    subject_id = form.get("subject_id", type=int)
    chapter_id = form.get("chapter_id", type=int)
    q_type = form.get("question_type", "single_mcq").strip()
    difficulty = form.get("difficulty", "Medium").strip()
    statement = form.get("statement", "").strip()
    explanation = form.get("explanation", "").strip()
    is_sample = 1 if form.get("is_sample") else 0

    try:
        marks = float(form.get("marks", "4"))
        if marks <= 0:
            errors.append("Marks must be greater than 0.")
    except ValueError:
        marks = 4.0
        errors.append("Marks must be a valid number.")

    try:
        negative_marks = float(form.get("negative_marks", "1"))
        if negative_marks < 0:
            errors.append("Negative marks cannot be negative.")
    except ValueError:
        negative_marks = 1.0
        errors.append("Negative marks must be a valid number.")

    try:
        tolerance = max(0.0, float(form.get("numerical_tolerance", "0.01")))
    except ValueError:
        tolerance = 0.01

    if not subject_id or not chapter_id:
        errors.append("Please select both a subject and a chapter.")
    if q_type not in ("single_mcq", "multi_mcq", "numerical"):
        errors.append("Invalid question type.")
    if difficulty not in ("Easy", "Medium", "Hard"):
        errors.append("Invalid difficulty level.")
    if len(statement) < 5:
        errors.append("Question statement must be at least 5 characters.")
    if len(explanation) < 5:
        errors.append("Please provide a clear explanation.")

    options_payload = []
    correct_answer = ""

    if q_type in ("single_mcq", "multi_mcq"):
        if q_type == "single_mcq":
            chosen = [form.get("single_correct", "").strip().upper()]
        else:
            chosen = [x.strip().upper() for x in form.getlist("multi_correct") if x.strip()]

        for idx, label in enumerate(("A", "B", "C", "D"), start=1):
            text = form.get(f"option_{label}", "").strip()
            if not text:
                errors.append(f"Option {label} text is required for MCQ questions.")
            options_payload.append((label, text, 1 if label in chosen else 0, idx))

        valid_chosen = [lbl for lbl in chosen if lbl in ("A", "B", "C", "D")]
        if not valid_chosen:
            errors.append("Please mark at least one correct option.")
        correct_answer = normalize_choice_answer(valid_chosen)
    else:
        num_ans = form.get("numerical_answer", "").strip()
        try:
            float(num_ans)
        except ValueError:
            errors.append("Numerical correct answer must be a valid number.")
        correct_answer = num_ans

    image_filename = existing_image
    if form.get("remove_image") == "1" and existing_image:
        _delete_uploaded_image(existing_image)
        image_filename = None

    uploaded = files.get("image")
    if uploaded and uploaded.filename:
        try:
            new_img = _save_uploaded_image(uploaded)
            if existing_image and image_filename == existing_image:
                _delete_uploaded_image(existing_image)
            image_filename = new_img
        except ValueError as exc:
            errors.append(str(exc))

    data = {
        "subject_id": subject_id,
        "chapter_id": chapter_id,
        "question_type": q_type,
        "difficulty": difficulty,
        "statement": statement,
        "correct_answer": correct_answer,
        "numerical_tolerance": tolerance,
        "explanation": explanation,
        "marks": marks,
        "negative_marks": negative_marks,
        "image_filename": image_filename,
        "is_sample": is_sample,
        "options": options_payload,
    }
    return data, errors


@admin_bp.route("/questions/new", methods=["GET", "POST"])
@admin_required
def question_create():
    subjects_data = get_subjects_with_chapters(include_inactive=True)
    if request.method == "POST":
        require_csrf()
        data, errors = _extract_and_validate_question_form(request.form, request.files)
        if errors:
            for err in errors:
                flash(err, "error")
            return render_template("admin/question_form.html", subjects=subjects_data, question=data, is_edit=False)

        db = get_db()
        # Verify chapter belongs to subject
        ch_ok = db.execute(
            "SELECT id FROM chapters WHERE id = ? AND subject_id = ?",
            (data["chapter_id"], data["subject_id"]),
        ).fetchone()
        if not ch_ok:
            flash("Selected chapter does not belong to the chosen subject.", "error")
            return render_template("admin/question_form.html", subjects=subjects_data, question=data, is_edit=False)

        cur = db.execute(
            """
            INSERT INTO questions
            (subject_id, chapter_id, question_type, statement, difficulty, correct_answer,
             numerical_tolerance, explanation, marks, negative_marks, image_filename, is_sample, created_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data["subject_id"],
                data["chapter_id"],
                data["question_type"],
                data["statement"],
                data["difficulty"],
                data["correct_answer"],
                data["numerical_tolerance"],
                data["explanation"],
                data["marks"],
                data["negative_marks"],
                data["image_filename"],
                data["is_sample"],
                g.user["id"],
            ),
        )
        q_id = cur.lastrowid
        for label, text, is_cor, order_idx in data["options"]:
            db.execute(
                """
                INSERT INTO question_options (question_id, option_label, option_text, is_correct, display_order)
                VALUES (?, ?, ?, ?, ?)
                """,
                (q_id, label, text, is_cor, order_idx),
            )
        db.commit()
        flash("Question added to the question bank!", "success")
        return redirect(url_for("admin.questions_list"))

    return render_template("admin/question_form.html", subjects=subjects_data, question=None, is_edit=False)


@admin_bp.route("/questions/<int:question_id>/edit", methods=["GET", "POST"])
@admin_required
def question_edit(question_id: int):
    db = get_db()
    subjects_data = get_subjects_with_chapters(include_inactive=True)
    existing = db.execute("SELECT * FROM questions WHERE id = ?", (question_id,)).fetchone()
    if not existing:
        flash("Question not found.", "error")
        return redirect(url_for("admin.questions_list"))

    if request.method == "POST":
        require_csrf()
        data, errors = _extract_and_validate_question_form(
            request.form, request.files, existing_image=existing["image_filename"]
        )
        if errors:
            for err in errors:
                flash(err, "error")
            data["id"] = question_id
            return render_template("admin/question_form.html", subjects=subjects_data, question=data, is_edit=True)

        db.execute(
            """
            UPDATE questions
            SET subject_id = ?, chapter_id = ?, question_type = ?, statement = ?, difficulty = ?,
                correct_answer = ?, numerical_tolerance = ?, explanation = ?, marks = ?,
                negative_marks = ?, image_filename = ?, is_sample = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (
                data["subject_id"],
                data["chapter_id"],
                data["question_type"],
                data["statement"],
                data["difficulty"],
                data["correct_answer"],
                data["numerical_tolerance"],
                data["explanation"],
                data["marks"],
                data["negative_marks"],
                data["image_filename"],
                data["is_sample"],
                question_id,
            ),
        )
        db.execute("DELETE FROM question_options WHERE question_id = ?", (question_id,))
        for label, text, is_cor, order_idx in data["options"]:
            db.execute(
                """
                INSERT INTO question_options (question_id, option_label, option_text, is_correct, display_order)
                VALUES (?, ?, ?, ?, ?)
                """,
                (question_id, label, text, is_cor, order_idx),
            )

        # Recalculate totals for any tests using this question
        t_ids = [
            r["test_id"]
            for r in db.execute("SELECT DISTINCT test_id FROM test_questions WHERE question_id = ?", (question_id,)).fetchall()
        ]
        for t_id in t_ids:
            recalculate_test_totals(t_id)

        db.commit()
        flash("Question updated successfully.", "success")
        return redirect(url_for("admin.questions_list"))

    q_dict = dict(existing)
    opts = db.execute(
        "SELECT option_label, option_text, is_correct, display_order FROM question_options WHERE question_id = ? ORDER BY display_order",
        (question_id,),
    ).fetchall()
    q_dict["options"] = [(o["option_label"], o["option_text"], o["is_correct"], o["display_order"]) for o in opts]
    return render_template("admin/question_form.html", subjects=subjects_data, question=q_dict, is_edit=True)


@admin_bp.route("/questions/<int:question_id>/delete", methods=["POST"])
@admin_required
def question_delete(question_id: int):
    require_csrf()
    db = get_db()
    existing = db.execute("SELECT image_filename FROM questions WHERE id = ?", (question_id,)).fetchone()
    if not existing:
        flash("Question not found.", "error")
        return redirect(url_for("admin.questions_list"))

    t_ids = [
        r["test_id"]
        for r in db.execute("SELECT DISTINCT test_id FROM test_questions WHERE question_id = ?", (question_id,)).fetchall()
    ]
    _delete_uploaded_image(existing["image_filename"])
    db.execute("DELETE FROM questions WHERE id = ?", (question_id,))
    for t_id in t_ids:
        recalculate_test_totals(t_id)
    db.commit()
    flash("Question deleted permanently.", "success")
    return redirect(url_for("admin.questions_list"))


# --------------------------- SYLLABUS MANAGEMENT ---------------------------
@admin_bp.route("/syllabus")
@admin_required
def syllabus():
    subjects_data = get_subjects_with_chapters(include_inactive=True)
    return render_template("admin/syllabus.html", subjects=subjects_data)


@admin_bp.route("/subjects/create", methods=["POST"])
@admin_required
def subject_create():
    require_csrf()
    name = request.form.get("name", "").strip()
    code = request.form.get("code", "").strip().upper()[:6]
    description = request.form.get("description", "").strip()
    accent_color = request.form.get("accent_color", "#7c5cff").strip()

    if len(name) < 2 or not code:
        flash("Subject name and short code are required.", "error")
        return redirect(url_for("admin.syllabus"))

    db = get_db()
    try:
        max_order = db.execute("SELECT COALESCE(MAX(display_order), 0) FROM subjects").fetchone()[0]
        db.execute(
            "INSERT INTO subjects (name, code, slug, description, accent_color, display_order) VALUES (?, ?, ?, ?, ?, ?)",
            (name, code, _slugify(name), description, accent_color, max_order + 1),
        )
        db.commit()
        flash(f"Subject '{name}' added.", "success")
    except Exception:
        flash("A subject with that name or code already exists.", "error")
    return redirect(url_for("admin.syllabus"))


@admin_bp.route("/chapters/create", methods=["POST"])
@admin_required
def chapter_create():
    require_csrf()
    subject_id = request.form.get("subject_id", type=int)
    name = request.form.get("name", "").strip()
    description = request.form.get("description", "").strip()

    if not subject_id or len(name) < 2:
        flash("Please choose a subject and enter a chapter name.", "error")
        return redirect(url_for("admin.syllabus"))

    db = get_db()
    try:
        max_order = db.execute(
            "SELECT COALESCE(MAX(display_order), 0) FROM chapters WHERE subject_id = ?",
            (subject_id,),
        ).fetchone()[0]
        db.execute(
            "INSERT INTO chapters (subject_id, name, slug, description, display_order, is_active) VALUES (?, ?, ?, ?, ?, 1)",
            (subject_id, name, _slugify(name), description, max_order + 1),
        )
        db.commit()
        flash(f"Chapter '{name}' added.", "success")
    except Exception:
        flash("That chapter already exists under this subject.", "error")
    return redirect(url_for("admin.syllabus"))


@admin_bp.route("/chapters/<int:chapter_id>/edit", methods=["POST"])
@admin_required
def chapter_edit(chapter_id: int):
    require_csrf()
    name = request.form.get("name", "").strip()
    is_active = 1 if request.form.get("is_active") else 0
    if len(name) < 2:
        flash("Chapter name must be at least 2 characters.", "error")
        return redirect(url_for("admin.syllabus"))

    db = get_db()
    try:
        db.execute(
            "UPDATE chapters SET name = ?, slug = ?, is_active = ? WHERE id = ?",
            (name, _slugify(name), is_active, chapter_id),
        )
        db.commit()
        flash("Chapter updated.", "success")
    except Exception:
        flash("Another chapter in this subject already uses that name.", "error")
    return redirect(url_for("admin.syllabus"))


@admin_bp.route("/chapters/<int:chapter_id>/delete", methods=["POST"])
@admin_required
def chapter_delete(chapter_id: int):
    require_csrf()
    db = get_db()
    q_cnt = db.execute("SELECT COUNT(*) FROM questions WHERE chapter_id = ?", (chapter_id,)).fetchone()[0]
    if q_cnt > 0:
        flash(f"Cannot delete chapter with {q_cnt} linked question(s). Move or delete those questions first, or hide the chapter.", "warning")
        return redirect(url_for("admin.syllabus"))
    db.execute("DELETE FROM chapters WHERE id = ?", (chapter_id,))
    db.commit()
    flash("Chapter deleted.", "success")
    return redirect(url_for("admin.syllabus"))


# --------------------------- MOCK TEST MANAGEMENT ---------------------------
@admin_bp.route("/tests")
@admin_required
def tests_manage():
    db = get_db()
    tests = [
        dict(r)
        for r in db.execute(
            """
            SELECT mt.*, s.name AS subject_name,
                   (SELECT COUNT(*) FROM test_attempts ta WHERE ta.test_id = mt.id AND ta.status IN ('submitted','auto_submitted')) AS attempt_count
            FROM mock_tests mt
            LEFT JOIN subjects s ON s.id = mt.subject_id
            WHERE mt.test_type = 'preset'
            ORDER BY mt.id DESC
            """
        ).fetchall()
    ]

    all_questions = [
        dict(r)
        for r in db.execute(
            """
            SELECT q.id, q.statement, q.difficulty, q.question_type, q.marks, q.negative_marks,
                   s.name AS subject_name, s.accent_color AS subject_color, c.name AS chapter_name
            FROM questions q
            JOIN subjects s ON s.id = q.subject_id
            JOIN chapters c ON c.id = q.chapter_id
            ORDER BY s.display_order, c.display_order, q.id
            """
        ).fetchall()
    ]

    subjects_data = get_subjects_with_chapters(include_inactive=True)
    return render_template("admin/tests.html", tests=tests, questions=all_questions, subjects=subjects_data)


@admin_bp.route("/tests/create", methods=["POST"])
@admin_required
def test_create():
    require_csrf()
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    subject_id = request.form.get("subject_id", type=int) or None
    is_published = 1 if request.form.get("is_published") else 0
    selected_q_ids = [int(x) for x in request.form.getlist("question_ids") if x.isdigit()]

    try:
        duration_minutes = max(5, min(240, int(request.form.get("duration_minutes", "30"))))
    except ValueError:
        duration_minutes = 30

    if len(title) < 3:
        flash("Test title must be at least 3 characters.", "error")
        return redirect(url_for("admin.tests_manage"))
    if not selected_q_ids:
        flash("Select at least one question to include in the mock test.", "error")
        return redirect(url_for("admin.tests_manage"))

    db = get_db()
    cur = db.execute(
        """
        INSERT INTO mock_tests
        (title, description, test_type, subject_id, duration_minutes, total_marks, question_count, is_published, created_by)
        VALUES (?, ?, 'preset', ?, ?, 0, 0, ?, ?)
        """,
        (title, description, subject_id, duration_minutes, is_published, g.user["id"]),
    )
    test_id = cur.lastrowid

    for order_idx, q_id in enumerate(selected_q_ids, start=1):
        db.execute(
            "INSERT OR IGNORE INTO test_questions (test_id, question_id, question_order) VALUES (?, ?, ?)",
            (test_id, q_id, order_idx),
        )
    recalculate_test_totals(test_id)
    db.commit()
    flash(f"Mock test '{title}' created with {len(selected_q_ids)} questions.", "success")
    return redirect(url_for("admin.tests_manage"))


@admin_bp.route("/tests/<int:test_id>/toggle", methods=["POST"])
@admin_required
def test_toggle_publish(test_id: int):
    require_csrf()
    db = get_db()
    row = db.execute("SELECT is_published FROM mock_tests WHERE id = ?", (test_id,)).fetchone()
    if row:
        new_state = 0 if row["is_published"] else 1
        db.execute("UPDATE mock_tests SET is_published = ?, updated_at = datetime('now') WHERE id = ?", (new_state, test_id))
        db.commit()
        flash("Test visibility updated.", "success")
    return redirect(url_for("admin.tests_manage"))


@admin_bp.route("/tests/<int:test_id>/delete", methods=["POST"])
@admin_required
def test_delete(test_id: int):
    require_csrf()
    db = get_db()
    db.execute("DELETE FROM mock_tests WHERE id = ?", (test_id,))
    db.commit()
    flash("Mock test deleted.", "success")
    return redirect(url_for("admin.tests_manage"))


# --------------------------- STUDENT PERFORMANCE ---------------------------
@admin_bp.route("/students")
@admin_required
def students_view():
    db = get_db()
    students = [
        dict(r)
        for r in db.execute(
            """
            SELECT u.id, u.name, u.email, u.username, u.class_level, u.target_year, u.daily_goal, u.created_at,
                   (SELECT COUNT(*) FROM user_answers ua JOIN test_attempts ta ON ta.id = ua.attempt_id
                    WHERE ua.user_id = u.id AND ua.is_correct IS NOT NULL
                      AND (ta.mode = 'practice' OR ta.status IN ('submitted','auto_submitted'))) AS attempted,
                   (SELECT COUNT(*) FROM user_answers ua JOIN test_attempts ta ON ta.id = ua.attempt_id
                    WHERE ua.user_id = u.id AND ua.is_correct = 1
                      AND (ta.mode = 'practice' OR ta.status IN ('submitted','auto_submitted'))) AS correct,
                   (SELECT COUNT(*) FROM test_attempts ta
                    WHERE ta.user_id = u.id AND ta.mode IN ('mock_test','test_mode')
                      AND ta.status IN ('submitted','auto_submitted')) AS tests_taken,
                   (SELECT COUNT(*) FROM mistakes m WHERE m.user_id = u.id AND m.is_revised = 0) AS unrevised_mistakes
            FROM users u
            WHERE u.role = 'student'
            ORDER BY u.created_at DESC
            """
        ).fetchall()
    ]
    for st in students:
        att = int(st["attempted"] or 0)
        cor = int(st["correct"] or 0)
        st["accuracy"] = round((cor / att) * 100, 1) if att > 0 else 0.0

    selected_id = request.args.get("student_id", type=int)
    selected_attempts = []
    if selected_id:
        selected_attempts = [
            dict(r)
            for r in db.execute(
                """
                SELECT id, title, mode, status, score, max_marks, accuracy,
                       correct_count, incorrect_count, unattempted_count,
                       time_spent_seconds, submitted_at
                FROM test_attempts
                WHERE user_id = ? AND status IN ('submitted', 'auto_submitted')
                ORDER BY submitted_at DESC LIMIT 15
                """,
                (selected_id,),
            ).fetchall()
        ]

    return render_template(
        "admin/students.html",
        students=students,
        selected_id=selected_id,
        selected_attempts=selected_attempts,
    )


@admin_bp.route("/api/chapters/<int:subject_id>")
@admin_required
def api_chapters_by_subject(subject_id: int):
    db = get_db()
    rows = db.execute(
        "SELECT id, name, is_active FROM chapters WHERE subject_id = ? ORDER BY display_order, name",
        (subject_id,),
    ).fetchall()
    return jsonify({"ok": True, "chapters": [dict(r) for r in rows]})
