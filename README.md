# JEE Ace – Personal JEE Preparation Platform

JEE Ace is a modern, full-stack, responsive web application built for a Class 11 student preparing for JEE. It provides structured chapter-wise practice across **Physics, Chemistry, and Mathematics**, a distraction-free **Computer-Based Mock Test (CBT)** engine, real-time SQLite-backed **analytics**, an automatic **Mistake Notebook**, **Bookmarks**, and a complete **Admin Studio** for managing the question bank, syllabus, mock tests, and student progress.

---

## Tech Stack

- **Frontend:** HTML5, CSS3, Vanilla JavaScript
- **Backend:** Python 3, Flask 3.1.3, Werkzeug (secure password hashing & file handling)
- **Database:** SQLite 3 (with foreign keys enabled & WAL mode)
- **Charts:** Chart.js 4
- **Icons:** Lucide Icons

---

## Demo Credentials

The database seeds two demo accounts automatically on first startup:

| Role | Login URL | Email | Password |
| :--- | :--- | :--- | :--- |
| **Student** | `/login` | `student@jeeace.local` | `Student@123` |
| **Admin** | `/admin/login` | `admin@jeeace.local` | `Admin@123` |

Students can also create a fresh account at `/register`.

---

## Getting Started

1. **Navigate to the project folder:**
   ```bash
   cd jee_ace
   ```

2. **(Optional) Create and activate a virtual environment:**
   ```bash
   python -m venv .venv
   # Windows PowerShell:
   .\.venv\Scripts\Activate.ps1
   # macOS / Linux:
   source .venv/bin/activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Initialize & seed the database (also runs automatically when `app.py` starts):**
   ```bash
   python -m database.seed
   ```

5. **Run the application locally:**
   ```bash
   python app.py
   ```

6. **Open in your browser:**
   ```
   http://127.0.0.1:5000
   ```

---

## Project Structure

```text
jee_ace/
├── app.py                     # Flask application factory & entrypoint
├── config.py                  # Configuration, secret key management & upload rules
├── requirements.txt           # Python dependencies
├── README.md                  # Documentation
├── database/
│   ├── db.py                  # SQLite connection helper (foreign keys + WAL)
│   ├── schema.sql             # 12 normalized relational tables & indexes
│   └── seed.py                # Idempotent syllabus, demo users, sample questions & preset mocks
├── models/
│   ├── auth_helpers.py        # Role decorators, session loader & CSRF helpers
│   ├── question_service.py    # Server-side evaluation, option loader & mistake logging
│   ├── test_service.py        # CBT attempt lifecycle, auto-submit & result breakdown
│   └── analytics_service.py   # Live SQLite dashboard & Chart.js analytics queries
├── routes/
│   ├── auth.py                # Student login, admin login, registration & logout
│   ├── student.py             # Dashboard, subjects, mistakes, bookmarks, personal notes
│   ├── practice.py            # Practice Mode & hidden-answer Test Mode engine
│   ├── tests.py               # Mock test hub, custom test builder, CBT API & results
│   ├── analytics.py           # Analytics page & JSON endpoint
│   └── admin.py               # Admin dashboard, question CRUD, syllabus, tests & students
├── templates/
│   ├── base.html
│   ├── error.html
│   ├── auth/                  # Login & Register
│   ├── student/               # Dashboard, Subjects, Practice, Tests, CBT, Result, Analytics, Mistakes, Bookmarks
│   └── admin/                 # Dashboard, Questions, Form, Syllabus, Mock Tests, Students
├── static/
│   ├── css/                   # app.css (design system) & cbt.css (exam interface)
│   ├── js/                    # app.js, practice.js, mock_test.js, charts.js, admin.js
│   └── uploads/               # Uploaded question diagrams (admin)
└── instance/
    ├── jee_ace.db             # SQLite database (auto-created)
    └── secret_key             # Persistent Flask secret key (auto-created)
```

---

## Key Features & Assumptions

### Syllabus (38 Class 11 Chapters)
All 15 Physics chapters, 9 Chemistry chapters, and 14 Mathematics chapters requested are pre-seeded. Admins can add new subjects/chapters, rename chapters, hide chapters, or delete unused chapters from `/admin/syllabus`.

### Sample Questions Notice
- 42 original practice questions (14 Physics, 14 Chemistry, 14 Mathematics) spanning **Easy**, **Medium**, and **Hard** difficulties and **Single MCQ**, **Multiple MCQ**, and **Numerical** types are included.
- Every built-in question is explicitly flagged (`is_sample = 1`) and displays a **`Sample`** badge so it can be replaced later with a verified question bank.
- None of these sample questions are claimed to be official or past JEE paper questions.

### Marking & Evaluation Rules
- **Single Correct MCQ:** Exact match with the correct option awards `+marks`, wrong awards `−negative_marks`, blank awards `0`.
- **Multiple Correct MCQ:** Uses exact-set matching (all correct options selected and no incorrect options selected) to award `+marks`; otherwise `−negative_marks` if attempted, `0` if blank.
- **Numerical Answer:** Parsed as a float and accepted when `|submitted − expected| ≤ tolerance` (default `±0.01`, configurable per question).
- **Security Guarantee:** During an active **Mock Test** or **Test Mode** session (`status = 'in_progress'`), the server **never** sends `correct_answer`, `is_correct`, or `explanation` in any API response or template.

### Database Tables (12)
`users`, `subjects`, `chapters`, `questions`, `question_options`, `mock_tests`, `test_questions`, `test_attempts`, `user_answers`, `bookmarks`, `mistakes`, `student_notes`.

### Persistence & Refresh Safety
- Every mock test answer, review flag, and the server-side `expires_at` timestamp are persisted in SQLite immediately. Refreshing the browser preserves all saved progress and resumes the exact remaining time.
- When the timer expires, the test is automatically submitted and evaluated server-side.
- The Mistake Notebook enforces `UNIQUE(user_id, question_id)` to prevent duplicate mistake entries; re-missing a question increments `wrong_count` and resets `is_revised`.

### Admin Panel Capabilities
- Full Create / Edit / Delete for questions (with image upload up to 4 MB: PNG, JPG, JPEG, WEBP, GIF).
- Custom marks, negative marks, numerical tolerance, difficulty, and explanation management.
- Subject and chapter management.
- Preset mock test creation, publishing/hiding, and deletion with confirmation modals.
- Student progress monitoring with session-level inspection.

---

## Resetting the Database
To reset everything back to a fresh seeded state, stop the server, delete `instance/jee_ace.db`, and run `python -m database.seed`.
