"""DehadiQ - Daily Wage Work Platform (Flask version).

Run:   python app.py        then open  http://127.0.0.1:5000
"""

import hashlib
import hmac
import math
import os
import secrets
import sqlite3
import time
from functools import wraps
from pathlib import Path

from flask import (Flask, current_app, flash, g, jsonify, redirect,
                   render_template, request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

import db
from validators import (EMAIL_RE, mask_cnic, mask_phone, normalize_cnic,
                        normalize_phone)

SKILLS = ["General Labor", "Mason", "Electrician", "Plumber", "Painter", "Carpenter"]
ROLES = ("labor", "admin", "employee")
EMPLOYER_ROLES = ("admin", "employee")

MIN_PASSWORD_LENGTH = 8

OTP_LENGTH = 6            # digits in the SMS code
OTP_TTL = 5 * 60          # code is valid for 5 minutes
OTP_MAX_ATTEMPTS = 5      # wrong guesses allowed per code
OTP_RESEND_WAIT = 30      # seconds before another code can be requested

# Used so a wrong e-mail takes as long to reject as a wrong password.
_DUMMY_HASH = generate_password_hash("not-a-real-password")


# ---------------------------------------------------------------------------
# App factory
# ---------------------------------------------------------------------------

def create_app(test_config=None):
    # On Vercel the project folder is read-only, so the database lives in /tmp.
    # NOTE: /tmp is temporary - data there is lost when Vercel restarts the function.
    on_vercel = bool(os.environ.get("VERCEL"))
    app = Flask(
        __name__,
        static_folder="public/static",      # Vercel serves public/** from its CDN
        instance_path="/tmp/instance" if on_vercel else None,
    )

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)

    app.config.update(
        SECRET_KEY=_load_secret_key(app.instance_path),
        DATABASE=os.path.join(app.instance_path, "dehadiq.db"),
        # While there is no SMS gateway, show the code on screen so the project
        # can be demonstrated. Set DEV_SHOW_OTP=0 when real SMS is connected.
        DEV_SHOW_OTP=os.environ.get("DEV_SHOW_OTP", "1") == "1",
        SESSION_COOKIE_SAMESITE="Lax",
        MAX_CONTENT_LENGTH=1024 * 1024,
    )
    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    _register_routes(app)
    return app


def _load_secret_key(instance_path):
    """SECRET_KEY from the environment, else a random key saved in instance/."""
    key = os.environ.get("SECRET_KEY")
    if key:
        return key
    key_file = Path(instance_path) / "secret.key"
    if not key_file.exists():
        key_file.write_text(secrets.token_hex(32), encoding="utf-8")
    return key_file.read_text(encoding="utf-8").strip()


# ---------------------------------------------------------------------------
# SMS + one-time codes (OTP)
# ---------------------------------------------------------------------------

def send_sms(phone, text):
    """Send an SMS to `phone`.

    No SMS gateway is connected yet, so the message is printed in the terminal
    where the server is running. To send real SMS, call your provider's API here
    (Twilio, or a local bulk-SMS service) and return True when it succeeds.
    """
    print(f"[SMS -> {phone}] {text}", flush=True)
    return True


def _hash_otp(user_id, otp):
    key = current_app.config["SECRET_KEY"].encode("utf-8")
    return hmac.new(key, f"{user_id}:{otp}".encode("utf-8"), hashlib.sha256).hexdigest()


def issue_otp(user):
    """Create a new code for `user`, 'send' it, and return it (for demo display)."""
    otp = f"{secrets.randbelow(10 ** OTP_LENGTH):0{OTP_LENGTH}d}"
    now = int(time.time())
    conn = db.get_db()
    conn.execute(
        "INSERT OR REPLACE INTO phone_otps (user_id, otp_hash, expires_at, attempts, created_at) "
        "VALUES (?, ?, ?, 0, ?)",
        (user["id"], _hash_otp(user["id"], otp), now + OTP_TTL, now),
    )
    conn.commit()
    send_sms(user["phone"],
             f"DehadiQ verification code: {otp}. Valid for {OTP_TTL // 60} minutes.")
    return otp


def flash_demo_otp(otp):
    if current_app.config["DEV_SHOW_OTP"]:
        flash(f"Demo mode - your verification code is {otp} "
              "(it is also printed in the server terminal).", "info")


def check_otp(user_id, code):
    """Return (True, "") if `code` is right, else (False, message)."""
    conn = db.get_db()
    row = conn.execute(
        "SELECT otp_hash, expires_at, attempts FROM phone_otps WHERE user_id = ?",
        (user_id,)).fetchone()

    if row is None:
        return False, "No active code. Please request a new one."
    if row["expires_at"] < int(time.time()):
        return False, "This code has expired. Please request a new one."
    if row["attempts"] >= OTP_MAX_ATTEMPTS:
        return False, "Too many wrong attempts. Please request a new code."
    if not (code.isascii() and code.isdigit() and len(code) == OTP_LENGTH):
        return False, f"Enter the {OTP_LENGTH}-digit code."

    # Count this try *before* comparing, so parallel requests cannot get around the limit.
    cur = conn.execute(
        "UPDATE phone_otps SET attempts = attempts + 1 WHERE user_id = ? AND attempts < ?",
        (user_id, OTP_MAX_ATTEMPTS))
    conn.commit()
    if cur.rowcount == 0:
        return False, "Too many wrong attempts. Please request a new code."

    if hmac.compare_digest(row["otp_hash"], _hash_otp(user_id, code)):
        return True, ""

    left = OTP_MAX_ATTEMPTS - row["attempts"] - 1
    if left > 0:
        return False, f"Incorrect code. {left} attempt(s) left."
    return False, "Incorrect code. Please request a new code."


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def dashboard_url(role):
    endpoint = {
        "labor": "labor_dashboard",
        "admin": "admin_dashboard",
        "employee": "employee_dashboard",
    }[role]
    return url_for(endpoint)


def current_user():
    user_id = session.get("user_id")
    if user_id is None:
        return None
    return db.get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def login_required(*roles, api=False):
    """Allow only logged-in users (optionally only the given roles)."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = current_user()
            if user is None:
                session.pop("user_id", None)   # keep any pending phone-verification
                if api:
                    return jsonify(success=False, message="Please log in first."), 401
                flash("Please log in to continue.", "error")
                return redirect(url_for("login"))
            if roles and user["role"] not in roles:
                if api:
                    return jsonify(success=False,
                                   message="You do not have permission to do this."), 403
                return redirect(dashboard_url(user["role"]))
            g.user = user
            return view(*args, **kwargs)
        return wrapped
    return decorator


def pending_user():
    """The user who registered/logged in but has not verified their phone yet."""
    user_id = session.get("pending_user_id")
    if user_id is None:
        return None
    user = db.get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if user is None or user["phone_verified"]:
        session.pop("pending_user_id", None)
        return None
    return user


def find_user(identifier):
    """Find a user by e-mail or by phone number."""
    conn = db.get_db()
    if "@" in identifier:
        return conn.execute("SELECT * FROM users WHERE email = ?",
                            (identifier.lower(),)).fetchone()
    phone = normalize_phone(identifier)
    if phone:
        return conn.execute("SELECT * FROM users WHERE phone = ?", (phone,)).fetchone()
    return None


def haversine_km(lat1, lon1, lat2, lon2):
    """Distance in kilometres between two points on Earth."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    d_phi = p2 - p1
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(d_lambda / 2) ** 2
    return 2 * 6371.0 * math.asin(min(1.0, math.sqrt(a)))


def parse_coordinates(lat_text, lng_text):
    """Return (lat, lng) as floats, or None if missing / out of range."""
    try:
        lat, lng = float(lat_text), float(lng_text)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(lat) and math.isfinite(lng)):
        return None
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return None
    return lat, lng


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

def _register_routes(app):

    @app.after_request
    def no_cache(response):
        # Stops the browser "Back" button from showing a dashboard after logout.
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.context_processor
    def inject_globals():
        return {"skills": SKILLS}

    # ----- public pages ----------------------------------------------------

    @app.route("/")
    def index():
        return render_template("index.html")

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "GET":
            return render_template("register.html", form={}, errors=[])

        form = {key: request.form.get(key, "").strip() for key in (
            "name", "email", "cnic", "phone", "role", "skill", "experience_years",
            "area", "latitude", "longitude")}
        password = request.form.get("password", "")
        errors = []

        def fail():
            return render_template("register.html", form=form, errors=errors), 400

        # --- check every field ---
        if not 2 <= len(form["name"]) <= 100:
            errors.append("Enter your full name (2 to 100 characters).")

        email = form["email"].lower()
        if not EMAIL_RE.fullmatch(email) or len(email) > 150:
            errors.append("Enter a valid email address.")

        cnic = normalize_cnic(form["cnic"])
        if cnic is None:
            errors.append("Enter a valid 13-digit CNIC, for example 35202-1234567-1.")

        phone = normalize_phone(form["phone"])
        if phone is None:
            errors.append("Enter a valid Pakistani mobile number, for example 0300-1234567.")

        if not MIN_PASSWORD_LENGTH <= len(password) <= 128:
            errors.append(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")

        role = form["role"]
        if role not in ROLES:
            errors.append("Please select a role.")

        skill, experience = "N/A", 0
        if role == "labor":
            skill = form["skill"]
            if skill not in SKILLS:
                errors.append("Please select your skill.")
            if form["experience_years"]:
                try:
                    experience = int(form["experience_years"])
                    if not 0 <= experience <= 60:
                        raise ValueError
                except ValueError:
                    errors.append("Experience must be a number between 0 and 60.")

        if not form["area"] or len(form["area"]) > 150:
            errors.append("Enter your area / city (up to 150 characters).")

        coords = parse_coordinates(form["latitude"], form["longitude"])
        if coords is None:
            errors.append("Please detect your location or choose it on the map.")

        if errors:
            return fail()

        # --- already registered? (only verified accounts block a new sign-up) ---
        conn = db.get_db()
        existing = conn.execute(
            "SELECT email, cnic, phone, phone_verified FROM users "
            "WHERE email = ? OR cnic = ? OR phone = ?", (email, cnic, phone)).fetchall()
        taken = [row for row in existing if row["phone_verified"]]
        if any(row["email"].lower() == email for row in taken):
            errors.append("This email is already registered.")
        if any(row["cnic"] == cnic for row in taken):
            errors.append("An account with this CNIC already exists.")
        if any(row["phone"] == phone for row in taken):
            errors.append("An account with this phone number already exists.")

        # Stops someone from using this form to spam a phone with SMS codes.
        if not errors and conn.execute(
                "SELECT 1 FROM users WHERE phone = ? AND phone_verified = 0 "
                "AND created_at > datetime('now', '-60 seconds')", (phone,)).fetchone():
            errors.append("A code was just sent to this number. Please wait a minute and try again.")

        if errors:
            return fail()

        try:
            # Sign-ups that were never verified are abandoned - replace them.
            conn.execute(
                "DELETE FROM users WHERE phone_verified = 0 "
                "AND (email = ? OR cnic = ? OR phone = ?)", (email, cnic, phone))
            cur = conn.execute(
                "INSERT INTO users (name, email, password, role, cnic, phone, skill, "
                "experience_years, area, latitude, longitude) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (form["name"], email, generate_password_hash(password), role, cnic, phone,
                 skill, experience, form["area"], coords[0], coords[1]))
            conn.commit()
        except sqlite3.IntegrityError:
            conn.rollback()
            errors.append("This email, CNIC or phone number is already registered.")
            return fail()

        user = {"id": cur.lastrowid, "phone": phone}
        otp = issue_otp(user)
        session.clear()
        session["pending_user_id"] = user["id"]
        flash("Account created. Please verify your phone number to finish.", "success")
        flash_demo_otp(otp)
        return redirect(url_for("verify_phone"))

    @app.route("/verify-phone", methods=["GET", "POST"])
    def verify_phone():
        user = pending_user()
        if user is None:
            return redirect(url_for("login"))

        if request.method == "POST":
            ok, message = check_otp(user["id"], request.form.get("otp", "").strip())
            if ok:
                conn = db.get_db()
                conn.execute("UPDATE users SET phone_verified = 1 WHERE id = ?", (user["id"],))
                conn.execute("DELETE FROM phone_otps WHERE user_id = ?", (user["id"],))
                conn.commit()
                session.pop("pending_user_id", None)
                flash("Phone number verified. You can log in now.", "success")
                return redirect(url_for("login"))
            flash(message, "error")

        return render_template("verify_phone.html", phone=mask_phone(user["phone"]))

    @app.route("/resend-otp", methods=["POST"])
    def resend_otp():
        user = pending_user()
        if user is None:
            return redirect(url_for("login"))

        row = db.get_db().execute(
            "SELECT created_at FROM phone_otps WHERE user_id = ?", (user["id"],)).fetchone()
        wait = OTP_RESEND_WAIT - (int(time.time()) - row["created_at"]) if row else 0
        if wait > 0:
            flash(f"Please wait {wait} seconds before requesting another code.", "error")
        else:
            flash_demo_otp(issue_otp(user))
            flash("A new code has been sent.", "success")
        return redirect(url_for("verify_phone"))

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "GET":
            return render_template("login.html", identifier="")

        identifier = request.form.get("identifier", "").strip()
        password = request.form.get("password", "")

        if not identifier or not password:
            flash("Please enter your email or phone number and your password.", "error")
            return render_template("login.html", identifier=identifier), 400

        user = find_user(identifier)
        password_ok = check_password_hash(user["password"] if user else _DUMMY_HASH, password)
        if user is None or not password_ok:
            flash("Incorrect email / phone number or password.", "error")
            return render_template("login.html", identifier=identifier), 401

        session.clear()
        if not user["phone_verified"]:
            session["pending_user_id"] = user["id"]
            flash("Please verify your phone number to continue.", "info")
            flash_demo_otp(issue_otp(user))
            return redirect(url_for("verify_phone"))

        session["user_id"] = user["id"]
        return redirect(dashboard_url(user["role"]))

    @app.route("/logout")
    def logout():
        session.clear()
        flash("You have been logged out.", "success")
        return redirect(url_for("index"))

    # ----- dashboards ------------------------------------------------------

    @app.route("/labor-dashboard")
    @login_required("labor")
    def labor_dashboard():
        user = g.user
        return render_template(
            "labor_dashboard.html", user=user,
            phone=mask_phone(user["phone"]), cnic=mask_cnic(user["cnic"]))

    def employer_dashboard(label, intro):
        available = db.get_db().execute(
            "SELECT COUNT(*) FROM users WHERE role = 'labor' AND availability = 'available' "
            "AND phone_verified = 1").fetchone()[0]
        return render_template("employer_dashboard.html", user=g.user, label=label,
                               intro=intro, available_labor=available)

    @app.route("/admin-dashboard")
    @login_required("admin")
    def admin_dashboard():
        return employer_dashboard(
            "ADMIN / EMPLOYEE DASHBOARD",
            "Manage work opportunities and connect suitable workers with available jobs.")

    @app.route("/employee-dashboard")
    @login_required("employee")
    def employee_dashboard():
        return employer_dashboard(
            "EMPLOYEE DASHBOARD",
            "Find available daily-wage workers near your location based on the skill you need.")

    # ----- API: nearby workers --------------------------------------------

    @app.route("/api/nearby-labors", methods=["POST"])
    @login_required(*EMPLOYER_ROLES, api=True)
    def nearby_labors():
        coords = parse_coordinates(request.form.get("latitude"), request.form.get("longitude"))
        if coords is None:
            return jsonify(success=False, message="Your location is required."), 400
        lat, lng = coords

        skill = request.form.get("skill", "").strip()
        if skill and skill not in SKILLS:
            return jsonify(success=False, message="Unknown skill."), 400

        sql = ("SELECT id, name, skill, experience_years, area, latitude, longitude "
               "FROM users WHERE role = 'labor' AND availability = 'available' "
               "AND phone_verified = 1 AND latitude IS NOT NULL AND longitude IS NOT NULL")
        params = []
        if skill:
            sql += " AND skill = ?"
            params.append(skill)

        found = []
        for row in db.get_db().execute(sql, params):
            distance = haversine_km(lat, lng, row["latitude"], row["longitude"])
            found.append((distance, row))
        found.sort(key=lambda item: item[0])

        workers = [{
            "id": row["id"],
            "name": row["name"],
            "skill": row["skill"],
            "experience_years": row["experience_years"],
            "area": row["area"],
            # rounded to ~100 m so a worker's exact home position is not exposed
            "latitude": round(row["latitude"], 3),
            "longitude": round(row["longitude"], 3),
            "distance": round(distance, 2),
        } for distance, row in found[:20]]

        return jsonify(success=True, count=len(workers), workers=workers)

    # ----- errors ----------------------------------------------------------

    @app.errorhandler(404)
    @app.errorhandler(405)
    @app.errorhandler(500)
    def error_page(error):
        code = getattr(error, "code", 500) or 500
        message = {404: "Page not found.", 405: "This page does not accept that request."}.get(
            code, "Something went wrong on our side. Please try again.")
        if request.path.startswith("/api/"):
            return jsonify(success=False, message=message), code
        return render_template("error.html", code=code, message=message), code


# Vercel looks for this top-level `app` variable.
app = create_app()


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=int(os.environ.get("PORT", "5000")),
        debug=os.environ.get("FLASK_DEBUG") == "1",
    )
