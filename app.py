import os
import sqlite3
from datetime import datetime
from functools import wraps

from flask import (
    Flask, render_template, request,
    redirect, url_for, flash, session,
    abort, render_template_string
)

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)


# ---------------- APPLICATION CONFIGURATION ----------------

app = Flask(__name__)

app.secret_key = os.environ.get(
    "SECRET_KEY",
    "vanthex-development-key-change-before-deployment"
)

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=False
)

DATABASE = "vanthex.db"


# ---------------- DATABASE CONNECTION ----------------

def get_db():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


# ---------------- DATABASE INITIALIZATION ----------------

def init_db():

    connection = get_db()

    connection.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'User'
        )
    """)

    # Support existing databases

    columns = connection.execute(
        "PRAGMA table_info(users)"
    ).fetchall()

    column_names = [column["name"] for column in columns]

    if "role" not in column_names:

        connection.execute("""
            ALTER TABLE users
            ADD COLUMN role TEXT NOT NULL DEFAULT 'User'
        """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS assessments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            target TEXT NOT NULL,
            assessment_type TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            user_id INTEGER
        )
    """)

    assessment_columns = connection.execute(
        "PRAGMA table_info(assessments)"
    ).fetchall()

    assessment_names = [
        column["name"] for column in assessment_columns
    ]

    if "user_id" not in assessment_names:

        connection.execute("""
            ALTER TABLE assessments
            ADD COLUMN user_id INTEGER
        """)

    # Promote the earliest existing account if no admin exists.

    admin_exists = connection.execute(
        "SELECT id FROM users WHERE role = 'Admin' LIMIT 1"
    ).fetchone()

    if not admin_exists:

        first_user = connection.execute(
            "SELECT id FROM users ORDER BY id LIMIT 1"
        ).fetchone()

        if first_user:

            connection.execute(
                "UPDATE users SET role = 'Admin' WHERE id = ?",
                (first_user["id"],)
            )

    connection.commit()
    connection.close()


# ---------------- AUTHENTICATION DECORATORS ----------------

def login_required(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        if "user_id" not in session:

            flash("Please log in to continue.")

            return redirect(url_for("login"))

        return function(*args, **kwargs)

    return wrapper


def admin_required(function):

    @wraps(function)
    @login_required
    def wrapper(*args, **kwargs):

        if session.get("role") != "Admin":

            abort(403)

        return function(*args, **kwargs)

    return wrapper


# ---------------- HOME PAGE ----------------

@app.route("/")
def index():

    if "user_id" in session:

        return redirect(url_for("dashboard"))

    return render_template("index.html")


# ---------------- REGISTRATION ----------------

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        username = request.form.get(
            "username", ""
        ).strip()

        password = request.form.get(
            "password", ""
        )

        if not username or not password:

            flash("Please fill in all fields.")

            return redirect(url_for("register"))

        if len(username) > 50:

            flash("Username must be 50 characters or fewer.")

            return redirect(url_for("register"))

        if len(password) < 8:

            flash("Password must contain at least 8 characters.")

            return redirect(url_for("register"))

        connection = get_db()

        try:

            user_count = connection.execute(
                "SELECT COUNT(*) FROM users"
            ).fetchone()[0]

            # First account becomes Admin.
            # All subsequent accounts become Users.

            role = "Admin" if user_count == 0 else "User"

            hashed_password = generate_password_hash(
                password
            )

            connection.execute("""
                INSERT INTO users
                (username, password, role)
                VALUES (?, ?, ?)
            """, (
                username,
                hashed_password,
                role
            ))

            connection.commit()

            flash(
                f"Account created successfully! Assigned role: {role}"
            )

            return redirect(url_for("login"))

        except sqlite3.IntegrityError:

            flash("Username already exists.")

        finally:

            connection.close()

    return render_template(
        "login.html",
        register=True
    )


# ---------------- LOGIN ----------------

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        username = request.form.get(
            "username", ""
        ).strip()

        password = request.form.get(
            "password", ""
        )

        connection = get_db()

        user = connection.execute("""
            SELECT * FROM users
            WHERE username = ?
        """, (username,)).fetchone()

        connection.close()

        if user and check_password_hash(
            user["password"], password
        ):

            session.clear()

            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["role"] = user["role"]

            flash("Welcome to VANTHEX!")

            return redirect(url_for("dashboard"))

        flash("Invalid username or password.")

    return render_template(
        "login.html",
        register=False
    )


# ---------------- LOGOUT ----------------

@app.route("/logout")
@login_required
def logout():

    session.clear()

    flash("You have been logged out.")

    return redirect(url_for("index"))


# ---------------- DASHBOARD ----------------

@app.route("/dashboard")
@login_required
def dashboard():

    connection = get_db()

    if session.get("role") == "Admin":

        total = connection.execute(
            "SELECT COUNT(*) FROM assessments"
        ).fetchone()[0]

        completed = connection.execute("""
            SELECT COUNT(*) FROM assessments
            WHERE status = 'Completed'
        """).fetchone()[0]

        pending = connection.execute("""
            SELECT COUNT(*) FROM assessments
            WHERE status = 'Pending'
        """).fetchone()[0]

        assessments = connection.execute("""
            SELECT * FROM assessments
            ORDER BY id DESC LIMIT 5
        """).fetchall()

    else:

        user_id = session["user_id"]

        total = connection.execute("""
            SELECT COUNT(*) FROM assessments
            WHERE user_id = ?
        """, (user_id,)).fetchone()[0]

        completed = connection.execute("""
            SELECT COUNT(*) FROM assessments
            WHERE user_id = ? AND status = 'Completed'
        """, (user_id,)).fetchone()[0]

        pending = connection.execute("""
            SELECT COUNT(*) FROM assessments
            WHERE user_id = ? AND status = 'Pending'
        """, (user_id,)).fetchone()[0]

        assessments = connection.execute("""
            SELECT * FROM assessments
            WHERE user_id = ?
            ORDER BY id DESC LIMIT 5
        """, (user_id,)).fetchall()

    connection.close()

    return render_template(
        "dashboard.html",
        total=total,
        completed=completed,
        pending=pending,
        assessments=assessments
    )


# ---------------- CREATE ASSESSMENT ----------------

@app.route("/assessments", methods=["GET", "POST"])
@login_required
def assessments():

    if request.method == "POST":

        target = request.form.get(
            "target", ""
        ).strip()

        assessment_type = request.form.get(
            "assessment_type",
            "General Review"
        )

        if not target:

            flash("Please enter a target.")

            return redirect(url_for("assessments"))

        connection = get_db()

        connection.execute("""
            INSERT INTO assessments
            (target, assessment_type, status, created_at, user_id)
            VALUES (?, ?, ?, ?, ?)
        """, (
            target,
            assessment_type,
            "Pending",
            datetime.now().strftime("%Y-%m-%d %H:%M"),
            session["user_id"]
        ))

        connection.commit()
        connection.close()

        flash("Assessment created successfully.")

        return redirect(url_for("dashboard"))

    return render_template("reports.html")


# ---------------- VIEW REPORTS ----------------

@app.route("/reports")
@login_required
def reports():

    connection = get_db()

    if session.get("role") == "Admin":

        all_assessments = connection.execute("""
            SELECT * FROM assessments
            ORDER BY id DESC
        """).fetchall()

    else:

        all_assessments = connection.execute("""
            SELECT * FROM assessments
            WHERE user_id = ?
            ORDER BY id DESC
        """, (session["user_id"],)).fetchall()

    connection.close()

    return render_template(
        "reports.html",
        assessments=all_assessments
    )


# ---------------- DELETE ASSESSMENT ----------------

@app.route(
    "/delete/<int:assessment_id>",
    methods=["POST"]
)
@login_required
def delete_assessment(assessment_id):

    connection = get_db()

    if session.get("role") == "Admin":

        result = connection.execute("""
            DELETE FROM assessments
            WHERE id = ?
        """, (assessment_id,))

    else:

        result = connection.execute("""
            DELETE FROM assessments
            WHERE id = ? AND user_id = ?
        """, (
            assessment_id,
            session["user_id"]
        ))

    connection.commit()

    deleted = result.rowcount

    connection.close()

    if deleted == 0:

        abort(404)

    flash("Assessment deleted successfully.")

    return redirect(url_for("reports"))


# ---------------- ADMIN PANEL ----------------

@app.route("/admin")
@admin_required
def admin_panel():

    connection = get_db()

    users = connection.execute("""
        SELECT id, username, role
        FROM users
        ORDER BY id
    """).fetchall()

    total_users = connection.execute(
        "SELECT COUNT(*) FROM users"
    ).fetchone()[0]

    total_assessments = connection.execute(
        "SELECT COUNT(*) FROM assessments"
    ).fetchone()[0]

    connection.close()

    return render_template_string("""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Admin Panel | VANTHEX</title>

        <style>
            body {
                background: #080b12;
                color: #f1f5f9;
                font-family: Arial, sans-serif;
                padding: 40px;
            }

            h1 {
                color: #48e0b0;
            }

            .card {
                background: #101722;
                padding: 25px;
                border: 1px solid #243244;
                border-radius: 10px;
                margin-bottom: 25px;
            }

            table {
                width: 100%;
                border-collapse: collapse;
            }

            th, td {
                padding: 15px;
                text-align: left;
                border-bottom: 1px solid #243244;
            }

            th {
                color: #48e0b0;
            }

            a {
                color: #48e0b0;
                text-decoration: none;
            }

            .role {
                color: #48e0b0;
            }
        </style>
    </head>

    <body>

        <h1>VANTHEX ADMIN PANEL</h1>

        <p>Welcome, {{ username }}.</p>

        <div class="card">
            <h2>Platform Overview</h2>
            <p>Total Users: {{ total_users }}</p>
            <p>Total Assessments: {{ total_assessments }}</p>
        </div>

        <div class="card">

            <h2>User Management</h2>

            <table>

                <thead>
                    <tr>
                        <th>ID</th>
                        <th>Username</th>
                        <th>Role</th>
                    </tr>
                </thead>

                <tbody>

                    {% for user in users %}

                    <tr>
                        <td>{{ user.id }}</td>
                        <td>{{ user.username }}</td>
                        <td class="role">{{ user.role }}</td>
                    </tr>

                    {% endfor %}

                </tbody>

            </table>

        </div>

        <p>
            <a href="{{ url_for('dashboard') }}">
                Back to Dashboard
            </a>
        </p>

        <p>
            <a href="{{ url_for('logout') }}">
                Logout
            </a>
        </p>

    </body>
    </html>
    """,
        users=users,
        total_users=total_users,
        total_assessments=total_assessments,
        username=session["username"]
    )


# ---------------- ACCESS DENIED ----------------

@app.errorhandler(403)
def forbidden(error):

    return """
    <h1>403 - Access Denied</h1>
    <p>You do not have permission to access this page.</p>
    <a href="/dashboard">Return to Dashboard</a>
    """, 403


# ---------------- APPLICATION START ----------------

if __name__ == "__main__":

    init_db()

    app.run(debug=True)