from pathlib import Path
from datetime import datetime
from io import BytesIO
import sqlite3
import os
from xml.sax.saxutils import escape

from flask import Flask, flash, jsonify, redirect, render_template, request, send_file, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename
import joblib
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from train_models import CATEGORIES, train
from local_https import ensure_certificates, load_app_secret


BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "models" / "student_model.joblib"
DATA_PATH = BASE_DIR / "data" / "student_data.csv"
DB_PATH = BASE_DIR / "student_predictions.db"

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY") or load_app_secret()
app.config["SESSION_COOKIE_SECURE"] = os.getenv("RENDER", "") == "true"


DEMO_USERNAME = "admin"
DEMO_PASSWORD = os.getenv("DEMO_PASSWORD", "admin123")


def get_model_bundle():
    if not MODEL_PATH.exists():
        train(str(DATA_PATH), str(MODEL_PATH))
    return joblib.load(MODEL_PATH)


def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            )"""
        )
        demo_user = conn.execute("SELECT id FROM users WHERE username = ?", (DEMO_USERNAME,)).fetchone()
        if demo_user is None:
            conn.execute(
                "INSERT INTO users (full_name, username, password_hash, created_at) VALUES (?, ?, ?, ?)",
                ("Demo Administrator", DEMO_USERNAME, generate_password_hash(DEMO_PASSWORD), datetime.now().isoformat()),
            )
        else:
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (generate_password_hash(DEMO_PASSWORD), demo_user[0]),
            )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS predictions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT NOT NULL,
                student_name TEXT,
                attendance REAL,
                internal_marks REAL,
                assignment_marks REAL,
                previous_marks REAL,
                study_hours REAL,
                low_grade_subjects INTEGER,
                completed_assignments INTEGER,
                prediction TEXT NOT NULL,
                confidence REAL,
                created_at TEXT NOT NULL
            )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT NOT NULL UNIQUE,
                student_name TEXT NOT NULL,
                attendance REAL,
                internal_marks REAL,
                assignment_marks REAL,
                previous_marks REAL,
                completed_assignments INTEGER,
                category TEXT
            )"""
        )
        student_columns = {
            row[1] for row in conn.execute("PRAGMA table_info(students)").fetchall()
        }
        if "completed_assignments" not in student_columns:
            conn.execute("ALTER TABLE students ADD COLUMN completed_assignments INTEGER DEFAULT 0")
        if conn.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 0:
            if DATA_PATH.exists():
                df = pd.read_csv(DATA_PATH)
                conn.executemany(
                    """INSERT OR IGNORE INTO students
                    (student_id, student_name, attendance, internal_marks,
                     assignment_marks, previous_marks, completed_assignments, category)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    [
                        (
                            row.student_id, row.student_name, float(row.attendance),
                            float(row.internal_marks), float(row.assignment_marks),
                            float(row.previous_marks), int(row.completed_assignments),
                            row.performance_category,
                        )
                        for row in df.itertuples()
                    ],
                )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS student_subjects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_db_id INTEGER NOT NULL,
                subject TEXT NOT NULL,
                marks REAL NOT NULL,
                UNIQUE(student_db_id, subject),
                FOREIGN KEY(student_db_id) REFERENCES students(id) ON DELETE CASCADE
            )"""
        )


def login_required(view):
    from functools import wraps

    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("logged_in"):
            if request.path.startswith("/api/"):
                return jsonify({"success": False, "error": "Login required"}), 401
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        data = request.get_json(silent=True) or request.form
        action = str(data.get("action", "login")).strip().lower()
        username = str(data.get("username", "")).strip()
        password = str(data.get("password", "")).strip()
        init_db()

        if action == "register":
            full_name = str(data.get("full_name", "")).strip()
            confirm_password = str(data.get("confirm_password", "")).strip()
            username = username.lower()
            if not full_name:
                error = "Full name is required"
            elif len(username) < 3:
                error = "Username must contain at least 3 characters"
            elif len(password) < 6:
                error = "Password must contain at least 6 characters"
            elif password != confirm_password:
                error = "Passwords do not match"
            else:
                try:
                    with sqlite3.connect(DB_PATH) as conn:
                        conn.execute(
                            "INSERT INTO users (full_name, username, password_hash, created_at) VALUES (?, ?, ?, ?)",
                            (full_name, username, generate_password_hash(password), datetime.now().isoformat(timespec="seconds")),
                        )
                    session.clear()
                    session["logged_in"] = True
                    session["username"] = username
                    if request.is_json:
                        return jsonify({"success": True, "message": "Account created successfully"})
                    flash("Account created successfully. You are now signed in.", "success")
                    return redirect(url_for("home"))
                except sqlite3.IntegrityError:
                    error = "That username is already in use"
            if request.is_json:
                return jsonify({"success": False, "error": error}), 409
            return render_template(
                "login.html",
                error=error,
                active_tab="register",
                full_name=full_name,
                entered_username=username,
            )

        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            user = conn.execute(
                "SELECT * FROM users WHERE lower(username) = lower(?)", (username,)
            ).fetchone()

        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["logged_in"] = True
            session["username"] = username
            if request.is_json:
                return jsonify({"success": True})
            return redirect(url_for("home"))
        if request.is_json:
            return jsonify({"success": False, "error": "Invalid username or password"}), 401
        return render_template("login.html", error="Invalid username or password", active_tab="login")
    if session.get("logged_in"):
        return redirect(url_for("home"))
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


def validate_payload(data):
    required = [
        "student_id", "age", "attendance", "internal_marks",
        "assignment_marks", "previous_marks", "study_hours",
        "low_grade_subjects", "completed_assignments",
        "previous_performance",
    ]
    missing = [key for key in required if key not in data or data[key] == ""]
    if missing:
        return f"Missing required fields: {', '.join(missing)}"

    ranges = {
        "age": (15, 60),
        "attendance": (0, 100),
        "internal_marks": (0, 100),
        "assignment_marks": (0, 100),
        "previous_marks": (0, 100),
        "study_hours": (0, 16),
        "low_grade_subjects": (0, 12),
        "completed_assignments": (0, 10),
        "previous_performance": (0, 100),
    }
    for field, (minimum, maximum) in ranges.items():
        try:
            value = float(data[field])
            if value < minimum or value > maximum:
                return f"{field.replace('_', ' ').title()} must be between {minimum} and {maximum}"
        except (TypeError, ValueError):
            return f"{field.replace('_', ' ').title()} must be a number"

    if not str(data["student_id"]).strip():
        return "Student ID is required"
    return None


def suggestions(prediction, factors):
    actions = {
        "Excellent Performance": [
            "Maintain consistent study hours and revision schedules.",
            "Consider peer mentoring and advanced learning opportunities.",
            "Continue submitting assignments before deadlines.",
        ],
        "Good Performance": [
            "Review low-scoring topics each week.",
            "Increase focused study time by 30 to 45 minutes.",
            "Use practice tests to improve weak areas.",
        ],
        "Average Performance": [
            "Create a weekly timetable with subject-level targets.",
            "Meet the subject teacher for topic-specific guidance.",
            "Increase assignment completion and attendance consistency.",
        ],
        "Needs Improvement": [
            "Attend a scheduled academic support session.",
            "Complete a daily revision and assignment checklist.",
            "Prioritize the subjects linked to low grades.",
        ],
        "At Academic Risk": [
            "Schedule immediate counseling and academic intervention.",
            "Create a short-term recovery plan with a faculty mentor.",
            "Address attendance, missed assignments, and weak subjects urgently.",
        ],
    }
    factor_text = " Key factors: " + ", ".join(factors[:3]) + "." if factors else ""
    return actions[prediction][:2] + [actions[prediction][2] + factor_text]


def early_warning(attendance, internal_marks, weak_subjects):
    attendance = float(attendance or 0)
    internal_marks = float(internal_marks or 0)
    weak_subject_count = len(weak_subjects)
    signals = []

    if attendance < 60:
        signals.append("Attendance is below 60%")
    elif attendance < 75:
        signals.append("Attendance is below the 75% support threshold")
    if internal_marks < 50:
        signals.append("Internal average is below 50/100")
    elif internal_marks < 60:
        signals.append("Internal average is below 60/100")
    if weak_subject_count >= 3:
        signals.append(f"{weak_subject_count} subjects need academic support")
    elif weak_subject_count:
        signals.append(f"Weak subject indicators found: {', '.join(weak_subjects[:3])}")

    if (attendance < 60 and internal_marks < 60) or internal_marks < 50 or weak_subject_count >= 5:
        level = "High risk"
    elif attendance < 75 or internal_marks < 60 or weak_subject_count >= 3:
        level = "Moderate risk"
    elif attendance < 85 or internal_marks < 70 or weak_subject_count:
        level = "Watch"
    else:
        level = "Stable"

    actions = []
    if attendance < 75:
        actions.append("Monitor attendance regularly.")
    if weak_subjects:
        actions.append(f"Provide additional {' and '.join(weak_subjects[:2])} practice.")
    if level != "Stable":
        actions.append("Schedule a faculty mentoring session.")
    return {
        "level": level,
        "signals": signals,
        "actions": actions,
        "illustrative": True,
    }


@app.route("/")
@app.route("/smart-student-at-risk-prediction-system")
def home():
    if not session.get("logged_in"):
        return redirect(url_for("login"))
    return render_template("home.html")


@app.route("/open")
def open_app():
    public_link_path = BASE_DIR / "public_link.txt"
    if public_link_path.exists():
        public_link = public_link_path.read_text(encoding="utf-8").strip()
        if public_link.startswith("https://") and ".trycloudflare.com/" in public_link:
            return redirect(public_link)
    return redirect(url_for("login"))


@app.route("/health")
def health():
    return jsonify({"status": "ok"})


@app.route("/predict")
@login_required
def predict_page():
    return render_template("predict.html")


@app.route("/analytics")
@login_required
def analytics_page():
    return render_template("analytics.html")


@app.route("/records")
@login_required
def records_page():
    return render_template("records.html")


@app.route("/teacher")
@login_required
def teacher_page():
    return render_template("teacher.html")


@app.route("/about")
@login_required
def about_page():
    return render_template("about.html")


@app.route("/api/predict", methods=["POST"])
@login_required
def api_predict():
    data = request.get_json(silent=True) or request.form.to_dict()
    error = validate_payload(data)
    if error:
        return jsonify({"success": False, "error": error}), 400

    row = {
        "student_id": str(data["student_id"]).strip(),
        "student_name": data.get("student_name", ""),
        "age": float(data["age"]),
        "gender": data.get("gender") or "Other",
        "attendance": float(data["attendance"]),
        "internal_marks": float(data["internal_marks"]),
        "assignment_marks": float(data["assignment_marks"]),
        "previous_marks": float(data["previous_marks"]),
        "study_hours": float(data["study_hours"]),
        "low_grade_subjects": int(float(data["low_grade_subjects"])),
        "completed_assignments": int(float(data["completed_assignments"])),
        "previous_performance": float(data["previous_performance"]),
    }

    try:
        bundle = get_model_bundle()
        frame = pd.DataFrame([row])
        prediction = str(bundle["model"].predict(frame)[0])
        probabilities = bundle["model"].predict_proba(frame)[0]
        confidence = float(max(probabilities) * 100)

        # SHAP-free transparent factor importance based on model feature importances
        model = bundle["model"]
        final_estimator = model.named_steps["classifier"]
        factor_names = list(frame.columns)
        factors = []
        if hasattr(final_estimator, "feature_importances_"):
            transformed = model.named_steps["preprocessor"].transform(frame)
            importances = final_estimator.feature_importances_
            feature_names = model.named_steps["preprocessor"].get_feature_names_out()
            ranked = sorted(zip(feature_names, importances), key=lambda item: item[1], reverse=True)
            factors = [name.split("__")[-1].replace("_", " ").title() for name, _ in ranked[:4]]
        else:
            factors = [
                "Attendance", "Internal Marks", "Previous Marks",
                "Study Hours", "Low Grade Subjects",
            ]

        init_db()
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute(
                """INSERT INTO predictions
                (student_id, student_name, attendance, internal_marks, assignment_marks,
                 previous_marks, study_hours, low_grade_subjects, completed_assignments,
                 prediction, confidence, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    row["student_id"], data.get("student_name", ""),
                    row["attendance"], row["internal_marks"], row["assignment_marks"],
                    row["previous_marks"], row["study_hours"], row["low_grade_subjects"],
                    row["completed_assignments"], prediction, confidence,
                    datetime.now().isoformat(timespec="seconds"),
                ),
            )

        return jsonify({
            "success": True,
            "prediction": prediction,
            "confidence": round(confidence, 1),
            "factors": factors,
            "suggestions": suggestions(prediction, factors),
            "student": {**row, "student_name": data.get("student_name", "")},
        })
    except Exception as exc:
        app.logger.exception("Prediction failed")
        return jsonify({"success": False, "error": "Prediction could not be completed. Please verify the input data."}), 500


@app.route("/api/students")
@login_required
def api_students():
    init_db()
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM students ORDER BY student_id"
        ).fetchall()
    result = []
    subject_names = [
        "Data Mining", "Machine Learning", "Java Programming",
        "Database Management Systems", "Operating Systems",
        "Computer Networks", "Design and Analysis of Algorithms",
        "Theory of Computation", "Software Engineering", "Cloud Computing",
    ]
    for row in rows:
        student = dict(row)
        internal = float(student["internal_marks"] or 0)
        assignment = float(student["assignment_marks"] or 0)
        previous = float(student["previous_marks"] or 0)
        with sqlite3.connect(DB_PATH) as subject_conn:
            subject_rows = subject_conn.execute(
                "SELECT subject, marks FROM student_subjects WHERE student_db_id = ? ORDER BY subject",
                (student["id"],),
            ).fetchall()
        if subject_rows:
            subject_marks = [
                {"subject": subject, "mark": float(marks)}
                for subject, marks in subject_rows
            ]
        else:
            weights = [
            (0.55, 0.45, 0.00),
            (0.60, 0.40, 0.00),
            (0.45, 0.55, 0.00),
            (0.50, 0.00, 0.50),
            (0.00, 0.45, 0.55),
            (0.00, 0.50, 0.50),
            (0.65, 0.00, 0.35),
            (0.40, 0.00, 0.60),
            (0.00, 0.60, 0.40),
            (0.45, 0.55, 0.00),
            ]
            subject_marks = [
                {
                    "subject": name,
                    "mark": round(internal * weight_i + assignment * weight_a + previous * weight_p, 1),
                }
                for name, (weight_i, weight_a, weight_p) in zip(subject_names, weights)
            ]
        student["subject_marks"] = subject_marks
        student["weak_subjects"] = [
            item["subject"] for item in subject_marks if item["mark"] < 70
        ]
        student["early_warning"] = early_warning(
            attendance=student["attendance"],
            internal_marks=student["internal_marks"],
            weak_subjects=student["weak_subjects"],
        )
        result.append(student)
    return jsonify(result)


@app.route("/api/students", methods=["POST"])
@login_required
def add_student():
    data = request.get_json(silent=True) or request.form
    student_id = str(data.get("student_id", "")).strip()
    student_name = str(data.get("student_name", "")).strip()
    if not student_id or not student_name:
        return jsonify({"success": False, "error": "Student ID and Student Name are required"}), 400
    init_db()
    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute(
                """INSERT INTO students
                (student_id, student_name, attendance, internal_marks,
                 assignment_marks, previous_marks, completed_assignments, category)
                VALUES (?, ?, 0, 0, 0, 0, 0, 'Pending')""",
                (student_id, student_name),
            )
        return jsonify({"success": True})
    except sqlite3.IntegrityError:
        return jsonify({"success": False, "error": "Student ID already exists"}), 409


@app.route("/api/students/upload", methods=["POST"])
@login_required
def upload_students():
    upload = request.files.get("file")
    if not upload or not upload.filename.lower().endswith(".csv"):
        return jsonify({"success": False, "error": "Please upload a CSV file"}), 400

    try:
        frame = pd.read_csv(upload)
    except Exception:
        app.logger.exception("CSV upload failed")
        return jsonify({"success": False, "error": "The CSV could not be read"}), 400

    normalized = {str(column).strip().lower().replace(" ", "_"): column for column in frame.columns}
    id_column = next((normalized[key] for key in ("student_id", "usn", "roll_number", "roll_no") if key in normalized), None)
    name_column = next((normalized[key] for key in ("student_name", "name", "full_name") if key in normalized), None)
    if not id_column or not name_column:
        return jsonify({
            "success": False,
            "error": "CSV must contain Student ID/USN and Student Name/Name columns",
        }), 400

    def first_value(*names, default=0):
        for name in names:
            if name in normalized:
                return normalized[name]
        return default

    attendance_column = first_value("attendance")
    internal_column = first_value("internal_marks", "internal")
    assignment_column = first_value("assignment_marks", "assignments")
    previous_column = first_value("previous_marks", "previous")
    completed_column = first_value("completed_assignments", "completed")

    metadata = {
        id_column, name_column, attendance_column, internal_column, assignment_column,
        previous_column, completed_column,
        normalized.get("age"), normalized.get("gender"), normalized.get("study_hours"),
        normalized.get("low_grade_subjects"), normalized.get("previous_performance"),
    }
    subject_columns = [
        column for column in frame.columns
        if column not in metadata and pd.api.types.is_numeric_dtype(frame[column])
    ]

    init_db()
    inserted = 0
    updated = 0
    with sqlite3.connect(DB_PATH) as conn:
        for _, row in frame.iterrows():
            student_id = str(row[id_column]).strip()
            student_name = str(row[name_column]).strip()
            if not student_id or student_id.lower() == "nan" or not student_name or student_name.lower() == "nan":
                continue

            def number(column, maximum=None):
                if column == 0:
                    return 0.0
                try:
                    value = float(row[column])
                except (TypeError, ValueError):
                    return 0.0
                if pd.isna(value):
                    return 0.0
                return min(value, maximum) if maximum is not None else value

            attendance = number(attendance_column, 100)
            internal = number(internal_column, 100)
            assignment = number(assignment_column, 100)
            previous = number(previous_column, 100)
            completed = int(number(completed_column, 10))
            average = sum(value for value in (internal, assignment, previous) if value) / max(
                sum(1 for value in (internal, assignment, previous) if value), 1
            )
            if average >= 85:
                category = "Excellent Performance"
            elif average >= 70:
                category = "Good Performance"
            elif average >= 60:
                category = "Average Performance"
            elif average >= 50:
                category = "Needs Improvement"
            else:
                category = "At Academic Risk"
            if attendance < 60 or average < 50:
                category = "At Academic Risk"

            existing = conn.execute(
                "SELECT id FROM students WHERE student_id = ?", (student_id,)
            ).fetchone()
            if existing:
                conn.execute(
                    """UPDATE students SET student_name=?, attendance=?, internal_marks=?,
                    assignment_marks=?, previous_marks=?, completed_assignments=?, category=?
                    WHERE id=?""",
                    (student_name, attendance, internal, assignment, previous, completed, category, existing[0]),
                )
                student_db_id = existing[0]
                updated += 1
            else:
                cursor = conn.execute(
                    """INSERT INTO students
                    (student_id, student_name, attendance, internal_marks, assignment_marks,
                     previous_marks, completed_assignments, category)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (student_id, student_name, attendance, internal, assignment, previous, completed, category),
                )
                student_db_id = cursor.lastrowid
                inserted += 1

            conn.execute("DELETE FROM student_subjects WHERE student_db_id = ?", (student_db_id,))
            for subject_column in subject_columns:
                try:
                    subject_mark = float(row[subject_column])
                except (TypeError, ValueError):
                    continue
                if pd.isna(subject_mark):
                    continue
                conn.execute(
                    """INSERT INTO student_subjects (student_db_id, subject, marks)
                    VALUES (?, ?, ?)""",
                    (student_db_id, str(subject_column).strip(), min(max(subject_mark, 0), 100)),
                )

    return jsonify({
        "success": True,
        "inserted": inserted,
        "updated": updated,
        "total": inserted + updated,
    })


@app.route("/api/students/<int:student_db_id>", methods=["DELETE"])
@login_required
def delete_student(student_db_id):
    init_db()
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.execute("DELETE FROM students WHERE id = ?", (student_db_id,))
    if cursor.rowcount == 0:
        return jsonify({"success": False, "error": "Student not found"}), 404
    return jsonify({"success": True})


@app.route("/api/analytics")
@login_required
def api_analytics():
    if not DATA_PATH.exists():
        return jsonify({"error": "Dataset unavailable"}), 404
    df = pd.read_csv(DATA_PATH)
    distribution = df["performance_category"].value_counts().to_dict()
    return jsonify({
        "distribution": distribution,
        "attendance_marks": [
            {"x": float(row.attendance), "y": float(row.internal_marks), "category": row.performance_category}
            for row in df.itertuples()
        ],
        "subjects": [
            {"subject": "Data Mining", "average": round(float((df["internal_marks"] * 0.55 + df["previous_marks"] * 0.45).mean()), 1)},
            {"subject": "Machine Learning", "average": round(float((df["internal_marks"] * 0.60 + df["assignment_marks"] * 0.40).mean()), 1)},
            {"subject": "Java Programming", "average": round(float((df["assignment_marks"] * 0.55 + df["internal_marks"] * 0.45).mean()), 1)},
            {"subject": "Database Management Systems", "average": round(float((df["internal_marks"] * 0.50 + df["previous_marks"] * 0.50).mean()), 1)},
            {"subject": "Operating Systems", "average": round(float((df["previous_marks"] * 0.55 + df["assignment_marks"] * 0.45).mean()), 1)},
            {"subject": "Computer Networks", "average": round(float((df["assignment_marks"] * 0.50 + df["previous_marks"] * 0.50).mean()), 1)},
            {"subject": "Design and Analysis of Algorithms", "average": round(float((df["internal_marks"] * 0.65 + df["previous_marks"] * 0.35).mean()), 1)},
            {"subject": "Theory of Computation", "average": round(float((df["previous_marks"] * 0.60 + df["internal_marks"] * 0.40).mean()), 1)},
            {"subject": "Software Engineering", "average": round(float((df["assignment_marks"] * 0.60 + df["previous_marks"] * 0.40).mean()), 1)},
            {"subject": "Cloud Computing", "average": round(float((df["internal_marks"] * 0.45 + df["assignment_marks"] * 0.55).mean()), 1)},
        ],
        "study_hours": [
            {"hours": float(row.study_hours), "marks": float((row.internal_marks + row.assignment_marks + row.previous_marks) / 3)}
            for row in df.itertuples()
        ],
        "summary": {
            "average_marks": round(float(df[["internal_marks", "assignment_marks", "previous_marks"]].mean().mean()), 1),
            "average_attendance": round(float(df["attendance"].mean()), 1),
            "at_risk": int((df["performance_category"] == "At Academic Risk").sum()),
            "students": int(len(df)),
            "category_counts": df["performance_category"].value_counts().to_dict(),
            "average_assignments_completed": round(
                float(df["completed_assignments"].clip(0, 10).mean()), 1
            ),
        },
        "records": [
            {
                "student_id": row.student_id,
                "student_name": row.student_name,
                "attendance": float(row.attendance),
                "internal_marks": float(row.internal_marks),
                "assignment_marks": float(row.assignment_marks),
                "previous_marks": float(row.previous_marks),
                "category": row.performance_category,
            }
            for row in df.itertuples()
        ],
    })


@app.route("/api/prediction-history")
@login_required
def prediction_history():
    init_db()
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM predictions ORDER BY created_at DESC LIMIT 100"
        ).fetchall()
    return jsonify([dict(row) for row in rows])


@app.route("/api/model-metrics")
@login_required
def model_metrics():
    bundle = get_model_bundle()
    return jsonify(bundle["metrics"])


@app.route("/api/report", methods=["POST"])
@login_required
def report():
    data = request.get_json(silent=True) or {}
    student = data.get("student")
    if not isinstance(student, dict):
        return jsonify({"success": False, "error": "Student report data is required"}), 400

    error = validate_payload(student)
    if error:
        return jsonify({"success": False, "error": error}), 400

    prediction = str(data.get("prediction", "")).strip()
    if prediction not in CATEGORIES:
        return jsonify({"success": False, "error": "Prediction category is invalid"}), 400

    try:
        confidence = float(data.get("confidence"))
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": "Confidence must be a number"}), 400
    if not 0 <= confidence <= 100:
        return jsonify({"success": False, "error": "Confidence must be between 0 and 100"}), 400

    factors = data.get("factors", [])
    actions = data.get("suggestions", [])
    if not isinstance(factors, list) or not isinstance(actions, list):
        return jsonify({"success": False, "error": "Report factors and actions must be lists"}), 400
    factors = [str(item).strip()[:160] for item in factors[:8] if str(item).strip()]
    actions = [str(item).strip()[:240] for item in actions[:8] if str(item).strip()]

    student_id = str(student["student_id"]).strip()
    student_name = str(student.get("student_name") or "Not provided").strip()
    score_items = [
        ("Attendance", float(student["attendance"])),
        ("Internal marks", float(student["internal_marks"])),
        ("Assignment marks", float(student["assignment_marks"])),
        ("Previous marks", float(student["previous_marks"])),
    ]

    class IndicatorChart(Flowable):
        def __init__(self, items):
            super().__init__()
            self.items = items
            self.height = 145

        def wrap(self, available_width, available_height):
            self.width = available_width
            return self.width, self.height

        def draw(self):
            canvas = self.canv
            label_width = 112
            value_width = 42
            bar_width = max(self.width - label_width - value_width - 12, 80)
            row_height = 30
            for index, (label, value) in enumerate(self.items):
                y = self.height - (index + 1) * row_height + 8
                canvas.setFont("Helvetica", 9)
                canvas.setFillColor(colors.HexColor("#4f5b73"))
                canvas.drawString(0, y + 4, label)
                canvas.setFillColor(colors.HexColor("#edf0f7"))
                canvas.roundRect(label_width, y, bar_width, 11, 5, fill=1, stroke=0)
                canvas.setFillColor(colors.HexColor("#6879df"))
                canvas.roundRect(label_width, y, bar_width * max(0, min(value, 100)) / 100, 11, 5, fill=1, stroke=0)
                canvas.setFillColor(colors.HexColor("#29324a"))
                canvas.setFont("Helvetica-Bold", 9)
                canvas.drawRightString(self.width, y + 2, f"{value:.0f}%")

    buffer = BytesIO()
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="ReportTitle", parent=styles["Title"], fontName="Helvetica-Bold",
        fontSize=22, leading=27, textColor=colors.HexColor("#18233c"),
        alignment=TA_CENTER, spaceAfter=4,
    ))
    styles.add(ParagraphStyle(
        name="ReportSubtitle", parent=styles["Normal"], fontSize=9,
        textColor=colors.HexColor("#7c8599"), alignment=TA_CENTER, spaceAfter=18,
    ))
    styles.add(ParagraphStyle(
        name="ReportHeading", parent=styles["Heading2"], fontSize=13,
        leading=17, textColor=colors.HexColor("#29324a"), spaceBefore=12, spaceAfter=7,
    ))
    styles.add(ParagraphStyle(
        name="ReportBody", parent=styles["BodyText"], fontSize=9,
        leading=13, textColor=colors.HexColor("#4f5b73"),
    ))
    styles.add(ParagraphStyle(
        name="ReportSmall", parent=styles["BodyText"], fontSize=8,
        leading=11, textColor=colors.HexColor("#7c8599"),
    ))
    safe_prediction = escape(prediction)
    safe_name = escape(student_name)
    safe_student_id = escape(student_id)
    prediction_colors = {
        "Excellent Performance": "#258c77",
        "Good Performance": "#5c70d2",
        "Average Performance": "#a77a24",
        "Needs Improvement": "#bc7043",
        "At Academic Risk": "#ca4d68",
    }

    def draw_footer(canvas, document):
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor("#e9edf4"))
        canvas.line(0.65 * inch, 0.53 * inch, 7.85 * inch, 0.53 * inch)
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#7c8599"))
        canvas.drawString(0.65 * inch, 0.34 * inch, "Illustrative demo analysis; not a validated prediction.")
        canvas.drawRightString(7.85 * inch, 0.34 * inch, f"Page {document.page}")
        canvas.restoreState()

    story = [
        Paragraph("STUDENT PERFORMANCE REPORT", styles["ReportTitle"]),
        Paragraph(
            f"Generated {datetime.now().strftime('%d %b %Y, %H:%M')} · Scholar Analytics",
            styles["ReportSubtitle"],
        ),
    ]
    identity = Table(
        [[
            Paragraph(f"<b>Student</b><br/>{safe_name}", styles["ReportBody"]),
            Paragraph(f"<b>USN / Student ID</b><br/>{safe_student_id}", styles["ReportBody"]),
        ]],
        colWidths=[3.6 * inch, 3.6 * inch],
    )
    identity.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f5f7fb")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#e9edf4")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    story.extend([identity, Spacer(1, 14)])

    result = Table([[
        Paragraph(
            f"<font color='{prediction_colors[prediction]}'><b>{safe_prediction}</b></font>",
            styles["ReportBody"],
        ),
        Paragraph(f"<b>Model confidence</b><br/>{confidence:.1f}%", styles["ReportBody"]),
    ]], colWidths=[4.4 * inch, 2.8 * inch])
    result.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f5f7fb")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#e9edf4")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 12),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
    ]))
    story.extend([
        result,
        Paragraph("Academic indicators", styles["ReportHeading"]),
        IndicatorChart(score_items),
        Paragraph("Student profile", styles["ReportHeading"]),
    ])
    profile_rows = [
        ["Study hours / day", f"{float(student['study_hours']):g}"],
        ["Completed assignments", f"{int(float(student['completed_assignments']))} / 10"],
        ["Subjects with low grades", str(int(float(student["low_grade_subjects"])))],
        ["Previous performance", f"{float(student['previous_performance']):g}%"],
    ]
    profile = Table(profile_rows, colWidths=[3.6 * inch, 3.6 * inch])
    profile.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f5f7fb")),
        ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#4f5b73")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#e9edf4")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
    ]))
    story.append(profile)

    if factors:
        story.append(Paragraph("Key factors", styles["ReportHeading"]))
        story.extend(
            Paragraph(f"• {escape(factor)}", styles["ReportBody"])
            for factor in factors
        )
    if actions:
        story.append(Paragraph("Suggested actions", styles["ReportHeading"]))
        story.extend(
            Paragraph(f"• {escape(action)}", styles["ReportBody"])
            for action in actions
        )

    try:
        document = SimpleDocTemplate(
            buffer, pagesize=letter, rightMargin=0.65 * inch, leftMargin=0.65 * inch,
            topMargin=0.55 * inch, bottomMargin=0.75 * inch,
            title=f"Student Performance Report - {student_id}",
            author="Scholar Analytics",
        )
        document.build(story, onFirstPage=draw_footer, onLaterPages=draw_footer)
    except Exception:
        app.logger.exception("Prediction report generation failed")
        return jsonify({"success": False, "error": "The PDF report could not be generated"}), 500

    buffer.seek(0)
    filename = secure_filename(student_id) or "student"
    return send_file(
        buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"{filename}_prediction_report.pdf",
    )


init_db()


if __name__ == "__main__":
    if os.getenv("RENDER"):
        app.run(
            host="0.0.0.0",
            port=int(os.getenv("PORT", "10000")),
            debug=False,
        )
    else:
        certificate, private_key = ensure_certificates()
        app.run(
            host="0.0.0.0",
            port=5000,
            debug=False,
            ssl_context=(str(certificate), str(private_key)),
        )
