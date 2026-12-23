
import os
import uuid
import boto3
sns_client = boto3.client(
    "sns",
    region_name=os.environ.get("AWS_DEFAULT_REGION", "ap-southeast-2")
)

from datetime import date
from functools import wraps
from boto3.dynamodb.conditions import Attr
from botocore.exceptions import ClientError

from flask import (
    Flask, render_template, request,
    redirect, url_for, session, flash
)

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)


app = Flask(__name__)

app.secret_key = os.environ.get(
    "SECRET_KEY",
    "change-this-to-a-long-random-secret"
)


# --------------------------------
# DYNAMODB CONNECTION
# --------------------------------

dynamodb = boto3.resource(
    "dynamodb",
    region_name=os.environ.get("AWS_DEFAULT_REGION")
)

users_table = dynamodb.Table("users")
bookings_table = dynamodb.Table("bookings")
photographers_table = dynamodb.Table("photographers")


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
# INITIALIZE PHOTOGRAPHERS
# --------------------------------

def init_db():

    response = photographers_table.scan()
    existing_photographers = response.get("Items", [])

    while response.get("LastEvaluatedKey"):
        response = photographers_table.scan(
            ExclusiveStartKey=response["LastEvaluatedKey"]
        )
        existing_photographers.extend(
            response.get("Items", [])
        )

    if not existing_photographers:

        photographers = [
            {
                "photographer_id": "P001",
                "name": "Priya Sharma",
                "specialty": "Wedding & Portrait Photography",
                "description": "Creative photography for unforgettable memories.",
                "image": "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=600"
            },
            {
                "photographer_id": "P002",
                "name": "Rahul Kumar",
                "specialty": "Event & Candid Photography",
                "description": "Capturing natural emotions and celebrations.",
                "image": "https://images.unsplash.com/photo-1500648767791-00dcc994a43e?w=600"
            },
            {
                "photographer_id": "P003",
                "name": "Ananya Reddy",
                "specialty": "Fashion & Pre-Wedding Photography",
                "description": "Beautiful concepts and artistic photographs.",
                "image": "https://images.unsplash.com/photo-1531123897727-8f129e1688ce?w=600"
            }
        ]

        for photographer in photographers:
            photographers_table.put_item(Item=photographer)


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

        try:

            users_table.put_item(
                Item={
                    "email": email,
                    "name": name,
                    "phone": phone,
                    "password": hashed_password
                },
                ConditionExpression="attribute_not_exists(email)"
            )

        except ClientError as error:

            if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return render_template(
                    "register.html",
                    error="This email is already registered."
                )

            raise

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

        response = users_table.get_item(
            Key={"email": email}
        )

        user = response.get("Item")

        if user and check_password_hash(user["password"], password):

            session.clear()
            session["user_id"] = email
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

    response = photographers_table.scan()
    photographer_list = response.get("Items", [])

    while response.get("LastEvaluatedKey"):
        response = photographers_table.scan(
            ExclusiveStartKey=response["LastEvaluatedKey"]
        )
        photographer_list.extend(
            response.get("Items", [])
        )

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

    response = photographers_table.scan()
    photographer_records = response.get("Items", [])

    while response.get("LastEvaluatedKey"):
        response = photographers_table.scan(
            ExclusiveStartKey=response["LastEvaluatedKey"]
        )
        photographer_records.extend(
            response.get("Items", [])
        )

    photographer_list = [
        {"name": item["name"]}
        for item in photographer_records
    ]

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
            photographer,
            package_name,
            time_slot,
            photography_type,
            booking_date,
            location,
            phone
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

        # Check existing bookings
        response = bookings_table.scan(
            FilterExpression=(
                Attr("photographer").eq(photographer)
                & Attr("booking_date").eq(booking_date)
                & Attr("time_slot").eq(time_slot)
            )
        )

        existing_bookings = response.get("Items", [])

        while response.get("LastEvaluatedKey"):
            response = bookings_table.scan(
                FilterExpression=(
                    Attr("photographer").eq(photographer)
                    & Attr("booking_date").eq(booking_date)
                    & Attr("time_slot").eq(time_slot)
                ),
                ExclusiveStartKey=response["LastEvaluatedKey"]
            )
            existing_bookings.extend(
                response.get("Items", [])
            )

        if existing_bookings:
            return show_error(
                "This time slot is already booked. Please choose another."
            )

        booking_id = str(uuid.uuid4())

        bookings_table.put_item(
            Item={
                "booking_id": booking_id,
                "id": booking_id,
                "user_id": session["user_id"],
                "photographer": photographer,
                "photography_type": photography_type,
                "booking_date": booking_date,
                "location": location,
                "phone": phone,
                "message": message,
                "status": "Pending",
                "package_name": package_name,
                "package_price": package_price,
                "time_slot": time_slot
            }
        )
        try:
                    sns_client.publish(
                TopicArn=os.environ["SNS_TOPIC_ARN"],
                Subject="New Capture Moments Booking",
                Message=f"""
A new photography booking has been received!

Booking ID: {booking_id}
Customer Email: {session["user_id"]}
Photographer: {photographer}
Photography Type: {photography_type}
Booking Date: {booking_date}
Time Slot: {time_slot}
Package: {package_name}
Package Price: {package_price}
Location: {location}
Phone: {phone}
Message: {message}
Status: Pending
"""
            )
        except Exception as e:
            print("SNS notification failed:", e)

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

    response = users_table.get_item(
        Key={"email": session["user_id"]}
    )

    user = response.get("Item")

    if not user:
        session.clear()
        flash("Please login again.")
        return redirect(url_for("login"))

    # Keep an id field for templates that use user.id
    user["id"] = user["email"]

    response = bookings_table.scan(
        FilterExpression=Attr("user_id").eq(session["user_id"])
    )

    bookings = response.get("Items", [])

    while response.get("LastEvaluatedKey"):
        response = bookings_table.scan(
            FilterExpression=Attr("user_id").eq(session["user_id"]),
            ExclusiveStartKey=response["LastEvaluatedKey"]
        )
        bookings.extend(response.get("Items", []))

    bookings.sort(
        key=lambda item: item.get("booking_date", ""),
        reverse=True
    )

    return render_template(
        "dashboard.html",
        user=user,
        bookings=bookings
    )


# --------------------------------
# START APPLICATION
# --------------------------------

init_db()

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000,
        debug=True
    )
