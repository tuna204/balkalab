
"""
Balka Medical Laboratory
Public website, appointment booking, contact enquiries and admin inbox.

Production environment variables:
    ADMIN_USER
    ADMIN_PASSWORD
    SECRET_KEY
    DATABASE_PATH=/data/balkalab.db
    SITE_URL=https://your-domain.com
    SECURE_COOKIES=1
    TRUST_PROXY=1
"""

import os
import re
import hmac
import time
import secrets
import sqlite3

from collections import defaultdict, deque
from contextlib import closing
from datetime import datetime, timedelta, timezone
from functools import wraps

from flask import (
    Flask,
    render_template,
    request,
    jsonify,
    session,
    redirect,
    url_for,
)

from werkzeug.middleware.proxy_fix import ProxyFix


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DB_NAME = os.environ.get(
    "DATABASE_PATH",
    os.path.join(BASE_DIR, "balkalab.db")
)

ADMIN_USER = os.environ.get("ADMIN_USER", "admin")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")

SITE_URL = os.environ.get("SITE_URL", "").rstrip("/")

WAT = timezone(timedelta(hours=1))

app = Flask(__name__)

app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)

app.permanent_session_lifetime = timedelta(minutes=30)

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("SECURE_COOKIES") == "1",
)

# Railway / reverse proxy support
if os.environ.get("TRUST_PROXY") == "1":
    app.wsgi_app = ProxyFix(
        app.wsgi_app,
        x_for=1,
        x_proto=1,
        x_host=1
    )


# --------------------------------------------------
# DATABASE
# --------------------------------------------------

def db():
    directory = os.path.dirname(os.path.abspath(DB_NAME))
    os.makedirs(directory, exist_ok=True)

    conn = sqlite3.connect(DB_NAME, timeout=20)
    conn.row_factory = sqlite3.Row

    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 20000")

    return conn


def init_db():

    with closing(db()) as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS online_bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT,
                phone TEXT NOT NULL,
                test_type TEXT NOT NULL,
                referral_source TEXT DEFAULT 'website',
                referring_doctor TEXT,
                appointment_date TEXT NOT NULL,
                message TEXT,
                status TEXT DEFAULT 'pending',
                converted INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.commit()

    print("Balka Lab database initialized successfully.")


init_db()


# --------------------------------------------------
# TEMPLATE FILTERS
# --------------------------------------------------

@app.template_filter("received")
def received(value):

    try:
        dt = datetime.strptime(
            str(value)[:19],
            "%Y-%m-%d %H:%M:%S"
        )

        return (
            dt.replace(tzinfo=timezone.utc)
            .astimezone(WAT)
            .strftime("%d %b %Y, %I:%M %p")
            .lstrip("0")
        )

    except (ValueError, TypeError):
        return value or ""


@app.template_filter("day")
def day(value):

    try:
        return datetime.strptime(
            str(value),
            "%Y-%m-%d"
        ).strftime("%a %d %b %Y")

    except (ValueError, TypeError):
        return value or ""


# --------------------------------------------------
# HELPERS
# --------------------------------------------------

def clean(data, key, limit):

    return str(data.get(key) or "").strip()[:limit]


def valid_phone(phone):

    digits = re.sub(r"\D", "", phone)

    return 10 <= len(digits) <= 15


def valid_email(email):

    return bool(
        re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+",
            email
        )
    )


def nigeria_today():

    return datetime.now(WAT).date()


# --------------------------------------------------
# PUBLIC WEBSITE
# --------------------------------------------------

@app.route("/")
def home():

    return render_template(
        "lab.html",
        site_url=SITE_URL
    )


# --------------------------------------------------
# APPOINTMENT BOOKING
# --------------------------------------------------

@app.route("/book", methods=["POST"])
def book():

    try:

        data = (
            request.get_json(silent=True)
            if request.is_json
            else request.form
        )

        if not hasattr(data, "get"):
            data = {}

        name = clean(data, "name", 100)
        phone = clean(data, "phone", 20)
        email = clean(data, "email", 120)

        test_type = clean(data, "test_type", 100)

        source = clean(
            data,
            "referral_source",
            30
        ) or "website"

        doctor = clean(
            data,
            "referring_doctor",
            120
        )

        message = clean(data, "message", 500)

        date_str = clean(data, "date", 10)

        # Required fields
        if not name or not phone or not test_type or not date_str:

            return jsonify({
                "status": "error",
                "message": "Please fill in all required fields."
            }), 400

        if not valid_phone(phone):

            return jsonify({
                "status": "error",
                "message": "Please enter a valid phone number."
            }), 400

        if email and not valid_email(email):

            return jsonify({
                "status": "error",
                "message": "Please enter a valid email address."
            }), 400

        # Appointment date validation
        try:

            wanted = datetime.strptime(
                date_str,
                "%Y-%m-%d"
            ).date()

        except ValueError:

            return jsonify({
                "status": "error",
                "message": "Please select a valid appointment date."
            }), 400

        today = nigeria_today()

        if not today <= wanted <= today + timedelta(days=365):

            return jsonify({
                "status": "error",
                "message": "Please choose a date from today onwards."
            }), 400

        with closing(db()) as conn:

            conn.execute("""
                INSERT INTO online_bookings (
                    name,
                    email,
                    phone,
                    test_type,
                    referral_source,
                    referring_doctor,
                    appointment_date,
                    message
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                name,
                email,
                phone,
                test_type,
                source,
                doctor,
                date_str,
                message
            ))

            conn.commit()

        return jsonify({
            "status": "success",
            "message": (
                "Booking received! "
                "We will confirm your appointment shortly."
            )
        })

    except Exception as e:

        app.logger.exception("Booking submission failed")

        return jsonify({
            "status": "error",
            "message": "An error occurred. Please try again."
        }), 500


# --------------------------------------------------
# GENERAL CONTACT ENQUIRIES
# --------------------------------------------------

@app.route("/contact", methods=["POST"])
def contact():

    try:

        data = (
            request.get_json(silent=True)
            if request.is_json
            else request.form
        )

        if not hasattr(data, "get"):
            data = {}

        name = clean(data, "contact_name", 100)
        phone = clean(data, "contact_phone", 20)
        email = clean(data, "contact_email", 120)

        subject = clean(data, "contact_subject", 80)
        message = clean(data, "contact_message", 500)

        if not name or not phone or not message:

            return jsonify({
                "status": "error",
                "message": "Please complete the required fields."
            }), 400

        if not valid_phone(phone):

            return jsonify({
                "status": "error",
                "message": "Please enter a valid phone number."
            }), 400

        if email and not valid_email(email):

            return jsonify({
                "status": "error",
                "message": "Please enter a valid email address."
            }), 400

        # Store general enquiries in the same admin inbox.
        # They are clearly labelled as General Enquiry.
        enquiry_message = (
            f"GENERAL ENQUIRY | Subject: {subject or 'General'}\n"
            f"{message}"
        )

        with closing(db()) as conn:

            conn.execute("""
                INSERT INTO online_bookings (
                    name,
                    email,
                    phone,
                    test_type,
                    referral_source,
                    appointment_date,
                    message
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                name,
                email,
                phone,
                "General Enquiry",
                "website-contact",
                nigeria_today().isoformat(),
                enquiry_message
            ))

            conn.commit()

        return jsonify({
            "status": "success",
            "message": (
                "Your message has been received. "
                "We will get back to you shortly."
            )
        })

    except Exception:

        app.logger.exception("Contact submission failed")

        return jsonify({
            "status": "error",
            "message": "Unable to send your message. Please try again."
        }), 500


# --------------------------------------------------
# ADMIN AUTHENTICATION
# --------------------------------------------------

def admin_required(f):

    @wraps(f)
    def wrapper(*args, **kwargs):

        if not session.get("admin"):
            return redirect(url_for("login"))

        return f(*args, **kwargs)

    return wrapper


# Login attempt protection
_failed = defaultdict(deque)

LOGIN_MAX = 5
LOGIN_WINDOW = 900


def locked_out(ip):

    now = time.time()
    attempts = _failed[ip]

    while attempts and now - attempts[0] > LOGIN_WINDOW:
        attempts.popleft()

    return len(attempts) >= LOGIN_MAX


# --------------------------------------------------
# ADMIN DASHBOARD
# --------------------------------------------------

@app.route("/admin")
@admin_required
def admin():

    try:

        with closing(db()) as conn:

            bookings = conn.execute("""
                SELECT
                    id,
                    name,
                    email,
                    phone,
                    test_type,
                    appointment_date,
                    message,
                    status,
                    created_at
                FROM online_bookings
                WHERE status != 'dismissed'
                ORDER BY id DESC
                LIMIT 500
            """).fetchall()

        return render_template(
            "admin.html",
            bookings=bookings
        )

    except Exception:

        app.logger.exception("Admin dashboard error")

        return "Unable to load bookings.", 500


# --------------------------------------------------
# UPDATE BOOKING STATUS
# --------------------------------------------------

@app.route(
    "/update_status/<int:booking_id>",
    methods=["POST"]
)
@admin_required
def update_status(booking_id):

    status = request.form.get("status", "").strip()

    allowed_statuses = {
        "pending",
        "confirmed",
        "completed"
    }

    if status not in allowed_statuses:

        return "Invalid booking status.", 400

    with closing(db()) as conn:

        conn.execute("""
            UPDATE online_bookings
            SET status = ?
            WHERE id = ?
        """, (status, booking_id))

        conn.commit()

    return redirect(url_for("admin"))


# --------------------------------------------------
# DELETE BOOKING
# --------------------------------------------------

@app.route(
    "/delete_booking/<int:booking_id>",
    methods=["POST"]
)
@admin_required
def delete_booking(booking_id):

    with closing(db()) as conn:

        conn.execute("""
            DELETE FROM online_bookings
            WHERE id = ?
        """, (booking_id,))

        conn.commit()

    return redirect(url_for("admin"))


# --------------------------------------------------
# ADMIN LOGIN
# --------------------------------------------------

@app.route("/login", methods=["GET", "POST"])
def login():

    if not ADMIN_PASSWORD:

        return render_template(
            "login.html",
            error="Admin login is not configured. Contact the administrator."
        ), 503

    if session.get("admin"):
        return redirect(url_for("admin"))

    error = None

    if request.method == "POST":

        ip = request.remote_addr or "unknown"

        if locked_out(ip):

            return render_template(
                "login.html",
                error="Too many attempts. Please try again in 15 minutes."
            ), 429

        username = request.form.get(
            "username", ""
        ).strip()

        password = request.form.get("password", "")

        username_ok = hmac.compare_digest(
            username.encode(),
            ADMIN_USER.encode()
        )

        password_ok = hmac.compare_digest(
            password.encode(),
            ADMIN_PASSWORD.encode()
        )

        if username_ok and password_ok:

            _failed.pop(ip, None)

            session.clear()
            session.permanent = True
            session["admin"] = True

            return redirect(url_for("admin"))

        _failed[ip].append(time.time())

        error = "Invalid username or password."

    return render_template(
        "login.html",
        error=error
    )


# --------------------------------------------------
# ADMIN LOGOUT
# --------------------------------------------------

@app.route("/logout")
def logout():

    session.clear()

    return redirect(url_for("login"))


# --------------------------------------------------
# HEALTH CHECK
# --------------------------------------------------

@app.route("/health")
def health():

    try:

        with closing(db()) as conn:
            conn.execute("SELECT 1")

        return jsonify({
            "status": "healthy",
            "application": "Balka Medical Laboratory"
        }), 200

    except Exception:

        app.logger.exception("Health check failed")

        return jsonify({
            "status": "unhealthy"
        }), 500


# --------------------------------------------------
# START APPLICATION
# --------------------------------------------------

if __name__ == "__main__":

    if not ADMIN_PASSWORD:
        print("WARNING: ADMIN_PASSWORD is not configured.")

    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=False
    )
