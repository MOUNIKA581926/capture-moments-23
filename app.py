import os
import sqlite3
from datetime import date
from functools import wraps

from flask import (
    Flask, render_template, request,
    redirect, url_for, session, flash
)

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

app = Flask(__name__)

# Application settings
app.secret_key = os.environ.get(
    "SECRET_KEY",
    "change-this-to-a-long-random-secret"
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "database.db")


# --------------------------------
# PHOTOGRAPHY PACKAGES AND PRICES
# --------------------------------

PACKAGES = {
    "Priya Sharma": {
        "Portrait Shoot": 2000,
        "Wedding Shoot": 15000
    },
    "Rahul Kumar": {
        "Event Shoot": 3000,
        "Full Event Package": 8000
    },
    "Ananya Reddy": {
        "Fashion Shoot": 2500,
        "Pre-Wedding Shoot": 5000
    }
}

TIME_SLOTS = [
    "09:00 AM - 11:00 AM",
    "11:00 AM - 01:00 PM",
    "02:00 PM - 04:00 PM",
    "04:00 PM - 06:00 PM"
]


# --------------------------------
# DATABASE CONNECTION
# --------------------------------

def get_db():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


# --------------------------------
# CREATE DATABASE TABLES
# --------------------------------

def init_db():
    connection = get_db()

    connection.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            phone TEXT NOT NULL,
            password TEXT NOT NULL
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS photographers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            specialty TEXT NOT NULL,
            description TEXT,
            image TEXT
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            photographer TEXT NOT NULL,
            photography_type TEXT NOT NULL,
            booking_date TEXT NOT NULL,
            location TEXT NOT NULL,
            phone TEXT NOT NULL,
            message TEXT,
            status TEXT DEFAULT 'Pending',
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    # Add new booking columns safely to existing databases
    existing_columns = {
        row["name"]
        for row in connection.execute(
            "PRAGMA table_info(bookings)"
        ).fetchall()
    }

    new_columns = {
        "package_name": "TEXT",
        "package_price": "INTEGER",
        "time_slot": "TEXT"
    }

    for column, data_type in new_columns.items():
        if column not in existing_columns:
            connection.execute(
                f"ALTER TABLE bookings ADD COLUMN {column} {data_type}"
            )

    count = connection.execute(
        "SELECT COUNT(*) FROM photographers"
    ).fetchone()[0]

    if count == 0:
        photographers = [
            (
                "Priya Sharma",
                "Wedding & Portrait Photography",
                "Creative photography for unforgettable memories.",
                "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=600"
            ),
            (
                "Rahul Kumar",
                "Event & Candid Photography",
                "Capturing natural emotions and celebrations.",
                "https://images.unsplash.com/photo-1500648767791-00dcc994a43e?w=600"
            ),
            (
                "Ananya Reddy",
                "Fashion & Pre-Wedding Photography",
                "Beautiful concepts and artistic photographs.",
                "https://images.unsplash.com/photo-1531123897727-8f129e1688ce?w=600"
            )
        ]

        connection.executemany("""
            INSERT INTO photographers
            (name, specialty, description, image)
            VALUES (?, ?, ?, ?)
        """, photographers)

    connection.commit()
    connection.close()


# --------------------------------
# LOGIN REQUIRED
# --------------------------------

def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Please login first.")
            return redirect(url_for("login"))

        return function(*args, **kwargs)

    return wrapper


# --------------------------------
# HOME PAGE
# --------------------------------

@app.route("/")
def home():
    return render_template("index.html")


# --------------------------------
# REGISTER
# --------------------------------

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not all([name, email, phone, password, confirm_password]):
            return render_template(
                "register.html",
                error="Please fill in all fields."
            )

        if password != confirm_password:
            return render_template(
                "register.html",
                error="Passwords do not match."
            )

        if len(password) < 6:
            return render_template(
                "register.html",
                error="Password must contain at least 6 characters."
            )

        hashed_password = generate_password_hash(password)

        connection = get_db()

        try:
            connection.execute("""
                INSERT INTO users (name, email, phone, password)
                VALUES (?, ?, ?, ?)
            """, (name, email, phone, hashed_password))

            connection.commit()

        except sqlite3.IntegrityError:
            connection.close()
            return render_template(
                "register.html",
                error="This email is already registered."
            )

        connection.close()

        flash("Registration successful! Please login.")
        return redirect(url_for("login"))

    return render_template("register.html")


# --------------------------------
# LOGIN
# --------------------------------

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        connection = get_db()

        user = connection.execute("""
            SELECT * FROM users WHERE email = ?
        """, (email,)).fetchone()

        connection.close()

        if user and check_password_hash(user["password"], password):

            session.clear()
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]

            flash("Login successful!")
            return redirect(url_for("dashboard"))

        return render_template(
            "login.html",
            error="Invalid email or password."
        )

    return render_template("login.html")


# --------------------------------
# LOGOUT
# --------------------------------

@app.route("/logout")
def logout():
    session.clear()
    flash("You have logged out.")
    return redirect(url_for("home"))


# --------------------------------
# PHOTOGRAPHERS
# --------------------------------

@app.route("/photographers")
def photographers():

    connection = get_db()

    photographer_list = connection.execute("""
        SELECT * FROM photographers
    """).fetchall()

    connection.close()

    return render_template(
        "photographers.html",
        photographers=photographer_list
    )


# --------------------------------
# BOOKING
# --------------------------------

@app.route("/booking", methods=["GET", "POST"])
@login_required
def booking():

    connection = get_db()

    photographer_list = connection.execute("""
        SELECT name FROM photographers
    """).fetchall()

    connection.close()

    selected_photographer = request.args.get("photographer", "")

    if request.method == "POST":

        photographer = request.form.get("photographer", "").strip()
        package_name = request.form.get("package_name", "").strip()
        time_slot = request.form.get("time_slot", "").strip()
        photography_type = request.form.get(
            "photography_type", ""
        ).strip()

        booking_date = request.form.get("booking_date", "").strip()
        location = request.form.get("location", "").strip()
        phone = request.form.get("phone", "").strip()
        message = request.form.get("message", "").strip()

        def show_error(error):
            return render_template(
                "booking.html",
                photographers=photographer_list,
                selected_photographer=photographer,
                packages=PACKAGES,
                time_slots=TIME_SLOTS,
                error=error
            )

        if not all([
            photographer, package_name, time_slot,
            photography_type, booking_date, location, phone
        ]):
            return show_error("Please fill in all required fields.")

        try:
            selected_date = date.fromisoformat(booking_date)
        except ValueError:
            return show_error("Please enter a valid booking date.")

        if selected_date < date.today():
            return show_error("Please choose today or a future date.")

        if photographer not in PACKAGES:
            return show_error("Please select a valid photographer.")

        if package_name not in PACKAGES[photographer]:
            return show_error("Please select a valid photography package.")

        if time_slot not in TIME_SLOTS:
            return show_error("Please select a valid time slot.")

        package_price = PACKAGES[photographer][package_name]

        connection = get_db()

        # Check whether this photographer already has a booking
        # for the same date and time.
        existing_booking = connection.execute("""
            SELECT id FROM bookings
            WHERE photographer = ?
            AND booking_date = ?
            AND time_slot = ?
        """, (photographer, booking_date, time_slot)).fetchone()

        if existing_booking:
            connection.close()
            return show_error(
                "This time slot is already booked. Please choose another."
            )

        connection.execute("""
            INSERT INTO bookings (
                user_id,
                photographer,
                photography_type,
                booking_date,
                location,
                phone,
                message,
                package_name,
                package_price,
                time_slot
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            session["user_id"],
            photographer,
            photography_type,
            booking_date,
            location,
            phone,
            message,
            package_name,
            package_price,
            time_slot
        ))

        connection.commit()
        connection.close()

        flash("Your booking has been submitted successfully!")
        return redirect(url_for("dashboard"))

    return render_template(
        "booking.html",
        photographers=photographer_list,
        selected_photographer=selected_photographer,
        packages=PACKAGES,
        time_slots=TIME_SLOTS
    )


# --------------------------------
# CUSTOMER DASHBOARD
# --------------------------------

@app.route("/dashboard")
@login_required
def dashboard():

    connection = get_db()

    user = connection.execute("""
        SELECT id, name, email, phone
        FROM users WHERE id = ?
    """, (session["user_id"],)).fetchone()

    bookings = connection.execute("""
        SELECT * FROM bookings
        WHERE user_id = ?
        ORDER BY id DESC
    """, (session["user_id"],)).fetchall()

    connection.close()

    return render_template(
        "dashboard.html",
        user=user,
        bookings=bookings
    )


# --------------------------------
# START APPLICATION
# --------------------------------

if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=True)
