from functools import wraps
from flask import redirect, session, url_for


def login_required(f):
    # Decorator borrowed from CS50 Finance — redirects to login if no session exists
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if session.get("user_id") is None:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated_function


def onboarding_required(f):
    # Similar to login_required but checks whether the user finished the questionnaire
    # New users get sent to the questionnaire before they can access any main pages
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get("onboarded"):
            return redirect(url_for("questionnaire"))
        return f(*args, **kwargs)
    return decorated_function


def apology(message, code=400):
    # Renders a simple error page — same pattern as CS50 Finance
    from flask import render_template
    return render_template("apology.html", message=message), code


def bmi(weight_kg, height_cm):
    # Basic BMI calculation — useful for the profile summary
    if not height_cm:
        return None
    return round(weight_kg / ((height_cm / 100) ** 2), 1)


def display_weight(weight_kg, units):
    # Everything is stored in kg internally — this converts for display only
    if units == "imperial":
        return round(weight_kg * 2.20462, 1), "lbs"
    return round(weight_kg, 1), "kg"


def display_height(height_cm, units):
    # Returns height as a formatted string and a unit label
    # Imperial comes back as feet and inches, metric just returns cm
    if units == "imperial":
        total_inches = height_cm / 2.54
        feet = int(total_inches // 12)
        inches = round(total_inches % 12, 1)
        return f"{feet}'{inches}\"", ""
    return round(height_cm, 1), "cm"


def to_kg(value, units):
    # Converts user input to kg before writing to the database
    if units == "imperial":
        return round(float(value) / 2.20462, 2)
    return round(float(value), 2)


def to_cm(value, units):
    # Converts user input to cm before writing to the database
    if units == "imperial":
        return round(float(value) * 2.54, 2)
    return round(float(value), 2)
