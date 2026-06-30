import os
import json
from cs50 import SQL
from flask import Flask, redirect, render_template, request, session, url_for, flash, jsonify
from flask_session import Session
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename
from helpers import login_required, onboarding_required, apology, display_weight, display_height, to_kg, to_cm
from workout_engine import generate_plan, generate_flare_plan

app = Flask(__name__)

# Same session and cache config as CS50 Finance — keeping it simple with filesystem sessions
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.config["SESSION_PERMANENT"] = False
app.config["SESSION_TYPE"] = "filesystem"
Session(app)

db = SQL("sqlite:///workout.db")


@app.after_request
def after_request(response):
    # Disable caching so users always see fresh data after logging workouts or updating profile
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Expires"] = 0
    response.headers["Pragma"] = "no-cache"
    return response


# ── AUTH ──────────────────────────────────────────────────────────────────────

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        email = request.form.get("email")
        password = request.form.get("password")
        confirmation = request.form.get("confirmation")

        if not email or not password or not confirmation:
            return apology("all fields required", 400)
        if password != confirmation:
            return apology("passwords do not match", 400)

        try:
            # cs50's SQL raises ValueError on duplicate unique columns
            user_id = db.execute(
                "INSERT INTO users (email, hash) VALUES (?, ?)",
                email, generate_password_hash(password)
            )
        except ValueError:
            return apology("email already registered", 400)

        # Log them in immediately and send to onboarding
        session["user_id"] = user_id
        session["onboarded"] = False
        return redirect(url_for("questionnaire"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    # Clear any existing session first — important if someone logs in as a different user
    session.clear()

    if request.method == "POST":
        email = request.form.get("email")
        password = request.form.get("password")
        rows = db.execute("SELECT * FROM users WHERE email = ?", email)

        # Must find exactly one row and the password hash has to match
        if len(rows) != 1 or not check_password_hash(rows[0]["hash"], password):
            return apology("invalid email or password", 403)

        session["user_id"] = rows[0]["id"]

        # Store onboarding status in session so the decorator can check it without a DB hit
        profile = db.execute("SELECT onboarded FROM profiles WHERE user_id = ?", rows[0]["id"])
        session["onboarded"] = bool(profile and profile[0]["onboarded"])

        # Store profile pic path in session so the navbar can render it on every page
        pic = db.execute("SELECT profile_pic FROM profiles WHERE user_id = ?", rows[0]["id"])
        session["profile_pic"] = pic[0]["profile_pic"] if pic else None

        return redirect(url_for("index"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ── ONBOARDING ────────────────────────────────────────────────────────────────

@app.route("/questionnaire", methods=["GET", "POST"])
@login_required
def questionnaire():
    if request.method == "POST":
        user_id = session["user_id"]

        # Check if a profile already exists — could happen if user redoes onboarding
        existing = db.execute("SELECT id FROM profiles WHERE user_id = ?", user_id)

        # Collect all form fields into one dict so we can use named placeholders cleanly
        data = {
            "name": request.form.get("name"),
            "age": request.form.get("age"),
            "sex": request.form.get("sex"),
            "height_cm": request.form.get("height_cm"),
            "weight_kg": request.form.get("weight_kg"),
            "diagnosis_year": request.form.get("diagnosis_year") or None,
            "current_status": request.form.get("current_status"),
            "had_surgery": request.form.get("had_surgery", 0),
            "energy_level": request.form.get("energy_level", 3),
            "activity_level": request.form.get("activity_level"),
            "goal": request.form.get("goal"),
            "days_per_week": request.form.get("days_per_week", 3),
            "equipment": request.form.get("equipment"),
            "flare_preference": request.form.get("flare_preference"),
            "units": request.form.get("units", "metric"),
        }

        if existing:
            db.execute("""
                UPDATE profiles SET
                    name=:name, age=:age, sex=:sex,
                    height_cm=:height_cm, weight_kg=:weight_kg,
                    diagnosis_year=:diagnosis_year, current_status=:current_status,
                    had_surgery=:had_surgery, energy_level=:energy_level,
                    activity_level=:activity_level, goal=:goal,
                    days_per_week=:days_per_week, equipment=:equipment,
                    flare_preference=:flare_preference, units=:units, onboarded=1
                WHERE user_id=:user_id
            """, **data, user_id=user_id)
        else:
            db.execute("""
                INSERT INTO profiles
                    (user_id, name, age, sex, height_cm, weight_kg,
                     diagnosis_year, current_status, had_surgery, energy_level,
                     activity_level, goal, days_per_week, equipment,
                     flare_preference, units, onboarded)
                VALUES
                    (:user_id, :name, :age, :sex, :height_cm, :weight_kg,
                     :diagnosis_year, :current_status, :had_surgery, :energy_level,
                     :activity_level, :goal, :days_per_week, :equipment,
                     :flare_preference, :units, 1)
            """, user_id=user_id, **data)

        session["onboarded"] = True

        # Generate the workout plan immediately so the user lands on something real
        generate_plan(session["user_id"])
        flash("Profile saved! Here's your personalised plan.")
        return redirect(url_for("plan"))

    return render_template("questionnaire.html")


# ── CORE PAGES ────────────────────────────────────────────────────────────────

@app.route("/")
@login_required
@onboarding_required
def index():
    user_id = session["user_id"]

    # Guard against the edge case where a session exists but the profile was deleted
    profile_rows = db.execute("SELECT * FROM profiles WHERE user_id = ?", user_id)
    if not profile_rows:
        return redirect(url_for("questionnaire"))
    profile = profile_rows[0]

    # Always show the most recently generated plan
    plans = db.execute(
        "SELECT * FROM plans WHERE user_id = ? ORDER BY created_at DESC LIMIT 1",
        user_id
    )
    if not plans:
        return render_template("index.html", today=None, profile=profile, streak=0, recent_logs=[])

    plan = plans[0]

    # Figure out what day it is so we can pull the right workout
    from datetime import date
    today_name = date.today().strftime("%A")

    today_day = db.execute(
        "SELECT * FROM plan_days WHERE plan_id = ? AND day_of_week = ?",
        plan["id"], today_name
    )

    today_exercises = []
    if today_day:
        today_exercises = db.execute(
            """SELECT e.name, e.muscle_group, pe.sets, pe.reps, pe.rest_seconds, pe.id as pe_id
               FROM plan_exercises pe
               JOIN exercises e ON e.id = pe.exercise_id
               WHERE pe.plan_day_id = ?
               ORDER BY pe.id""",
            today_day[0]["id"]
        )

    # Calculate streak by walking backwards through logged dates
    # Stop counting as soon as there's a gap of more than one day
    logs = db.execute(
        """SELECT DATE(logged_at) as log_date
           FROM logs WHERE user_id = ?
           GROUP BY DATE(logged_at)
           ORDER BY log_date DESC""",
        user_id
    )
    streak = 0
    check = date.today()
    for row in logs:
        from datetime import datetime, timedelta
        log_date = datetime.strptime(row["log_date"], "%Y-%m-%d").date()
        if log_date == check or log_date == check - timedelta(days=1):
            streak += 1
            check = log_date - timedelta(days=1)
        else:
            break

    # Just the last 5 entries for the recent activity feed on the dashboard
    recent_logs = db.execute(
        """SELECT e.name, l.sets_done, l.reps_done, l.weight_kg,
                  l.gut_feeling, l.perceived_effort, l.logged_at
           FROM logs l JOIN exercises e ON e.id = l.exercise_id
           WHERE l.user_id = ?
           ORDER BY l.logged_at DESC LIMIT 5""",
        user_id
    )

    # Convert weight for display depending on what units the user set
    w, w_unit = display_weight(profile["weight_kg"], profile.get("units", "metric"))

    return render_template(
        "index.html",
        profile=profile,
        today_name=today_name,
        today_exercises=today_exercises,
        today_focus=today_day[0]["focus"] if today_day else None,
        streak=streak,
        recent_logs=recent_logs,
        is_flare_plan=plan["is_flare_plan"],
        display_weight=w,
        weight_unit=w_unit
    )


@app.route("/plan")
@login_required
@onboarding_required
def plan():
    user_id = session["user_id"]

    # Most recent plan wins — this is the one that gets displayed
    plans = db.execute(
        "SELECT * FROM plans WHERE user_id = ? ORDER BY created_at DESC LIMIT 1",
        user_id
    )
    if not plans:
        return render_template("plan.html", plan_days=[], goal_label="", week_start="", is_flare_plan=False)

    p = plans[0]

    goal_labels = {
        "muscle":      "Build muscle",
        "strength":    "Build strength",
        "weight_loss": "Lose weight",
        "maintenance": "Stay active",
    }

    days_raw = db.execute(
        "SELECT * FROM plan_days WHERE plan_id = ? ORDER BY id",
        p["id"]
    )

    # Build a list of dicts so Jinja can loop over days and their exercises easily
    plan_days = []
    for day in days_raw:
        exercises = db.execute(
            """SELECT e.name, e.muscle_group, pe.sets, pe.reps, pe.rest_seconds
               FROM plan_exercises pe
               JOIN exercises e ON e.id = pe.exercise_id
               WHERE pe.plan_day_id = ?
               ORDER BY pe.id""",
            day["id"]
        )
        plan_days.append({
            "day_of_week": day["day_of_week"],
            "focus":       day["focus"],
            "exercises":   exercises
        })

    return render_template(
        "plan.html",
        plan_days=plan_days,
        goal_label=goal_labels.get(p["goal"], p["goal"]),
        week_start=p["week_start"],
        is_flare_plan=p["is_flare_plan"]
    )


@app.route("/log", methods=["GET", "POST"])
@login_required
@onboarding_required
def log_workout():
    user_id = session["user_id"]

    if request.method == "POST":
        # The form submits multiple exercises as indexed arrays:
        # exercise_id_0, exercise_id_1, etc. — collect them all
        gut_feeling = request.form.get("gut_feeling")
        session_notes = request.form.get("session_notes", "")

        if not gut_feeling:
            return apology("please rate how your gut felt", 400)

        # Count how many exercise rows were submitted
        i = 0
        logged = 0
        while request.form.get(f"exercise_id_{i}"):
            exercise_id = request.form.get(f"exercise_id_{i}")
            sets_done   = request.form.get(f"sets_done_{i}")
            reps_done   = request.form.get(f"reps_done_{i}")
            weight_kg   = request.form.get(f"weight_kg_{i}") or 0
            effort      = request.form.get(f"perceived_effort_{i}", 7)

            if exercise_id and sets_done and reps_done:
                db.execute(
                    """INSERT INTO logs
                       (user_id, exercise_id, sets_done, reps_done, weight_kg,
                        perceived_effort, gut_feeling, notes)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    user_id, exercise_id, sets_done, reps_done,
                    weight_kg, effort, gut_feeling, session_notes
                )
                logged += 1
            i += 1

        if logged == 0:
            return apology("please add at least one exercise", 400)

        flash(f"Session logged — {logged} exercise{'s' if logged > 1 else ''} recorded.")
        return redirect(url_for("index"))

    # On GET, check if we came from a specific day card on the plan page
    # If so, pre-load that day's exercises as the starting rows
    day = request.args.get("day")
    plans = db.execute(
        "SELECT id FROM plans WHERE user_id = ? ORDER BY created_at DESC LIMIT 1",
        user_id
    )

    suggested = []
    if plans and day:
        plan_day = db.execute(
            "SELECT id FROM plan_days WHERE plan_id = ? AND day_of_week = ?",
            plans[0]["id"], day
        )
        if plan_day:
            suggested = db.execute(
                """SELECT e.id, e.name, e.muscle_group, pe.sets, pe.reps
                   FROM plan_exercises pe
                   JOIN exercises e ON e.id = pe.exercise_id
                   WHERE pe.plan_day_id = ?
                   ORDER BY pe.id""",
                plan_day[0]["id"]
            )

    # Full exercise list for the search dropdown on each row
    all_exercises = db.execute(
        "SELECT id, name, muscle_group FROM exercises ORDER BY name"
    )

    return render_template(
        "log.html",
        suggested=suggested,
        all_exercises=all_exercises,
        day=day
    )


@app.route("/progress")
@login_required
@onboarding_required
def progress():
    user_id = session["user_id"]
    profile = db.execute("SELECT * FROM profiles WHERE user_id = ?", user_id)[0]
    units = profile.get("units", "metric")

    # Body weight entries — convert on the way out so the chart always gets the right unit
    weight_logs = db.execute(
        """SELECT DATE(logged_at) as date, weight, time_of_day
           FROM weight_logs WHERE user_id = ?
           ORDER BY logged_at ASC""",
        user_id
    )
    weight_data = [
        {
            "date": row["date"],
            "weight": round(row["weight"] * 2.20462, 1) if units == "imperial" else round(row["weight"], 1),
            "time_of_day": row["time_of_day"]
        }
        for row in weight_logs
    ]
    weight_unit = "lbs" if units == "imperial" else "kg"

    # Group logs by week to show training volume trends over time
    volume_data = db.execute(
        """SELECT
               strftime('%Y-W%W', logged_at) as week,
               SUM(sets_done) as total_sets,
               COUNT(DISTINCT DATE(logged_at)) as days_trained
           FROM logs WHERE user_id = ?
           GROUP BY week ORDER BY week ASC""",
        user_id
    )

    # Gut feeling per workout day — used for the stacked bar chart
    gut_data = db.execute(
        """SELECT DATE(logged_at) as date, gut_feeling, COUNT(*) as count
           FROM logs WHERE user_id = ?
           GROUP BY date, gut_feeling
           ORDER BY date ASC""",
        user_id
    )

    # Pivot gut data into a per-date dict so the chart gets one row per day
    gut_by_date = {}
    for row in gut_data:
        d = row["date"]
        if d not in gut_by_date:
            gut_by_date[d] = {"good": 0, "okay": 0, "rough": 0}
        gut_by_date[d][row["gut_feeling"]] = row["count"]
    gut_timeline = [
        {"date": d, **counts}
        for d, counts in sorted(gut_by_date.items())
    ]

    # Find the top 5 exercises by max weight so the strength chart has something meaningful to show
    top_exercises = db.execute(
        """SELECT e.name,
               MAX(l.weight_kg) as max_weight,
               COUNT(*) as sessions
           FROM logs l JOIN exercises e ON e.id = l.exercise_id
           WHERE l.user_id = ? AND l.weight_kg > 0
           GROUP BY e.id ORDER BY max_weight DESC LIMIT 5""",
        user_id
    )
    for ex in top_exercises:
        if units == "imperial":
            ex["max_weight"] = round(ex["max_weight"] * 2.20462, 1)

    # For each top exercise, pull the max weight per day to show progression over time
    strength_progress = {}
    for ex in top_exercises:
        rows = db.execute(
            """SELECT DATE(logged_at) as date, MAX(weight_kg) as weight
               FROM logs l JOIN exercises e ON e.id = l.exercise_id
               WHERE l.user_id = ? AND e.name = ? AND l.weight_kg > 0
               GROUP BY date ORDER BY date ASC""",
            user_id, ex["name"]
        )
        strength_progress[ex["name"]] = [
            {
                "date": r["date"],
                "weight": round(r["weight"] * 2.20462, 1) if units == "imperial" else round(r["weight"], 1)
            }
            for r in rows
        ]

    # Flare events get passed to the charts as shaded bands so you can see
    # how Crohn's activity correlates with training output
    flare_events = db.execute(
        "SELECT started_at, ended_at, severity FROM flare_events WHERE user_id = ? ORDER BY started_at ASC",
        user_id
    )

    # Summary stats for the top stat cards
    total_sessions = db.execute(
        "SELECT COUNT(DISTINCT DATE(logged_at)) as n FROM logs WHERE user_id = ?", user_id
    )[0]["n"] or 0

    total_sets = db.execute(
        "SELECT SUM(sets_done) as n FROM logs WHERE user_id = ?", user_id
    )[0]["n"] or 0

    good_gut = db.execute(
        "SELECT COUNT(*) as n FROM logs WHERE user_id = ? AND gut_feeling = 'good'", user_id
    )[0]["n"] or 0

    # Avoid division by zero if no logs yet
    total_logs = db.execute(
        "SELECT COUNT(*) as n FROM logs WHERE user_id = ?", user_id
    )[0]["n"] or 1

    return render_template(
        "progress.html",
        weight_data=weight_data,
        weight_unit=weight_unit,
        volume_data=list(volume_data),
        gut_timeline=gut_timeline,
        top_exercises=list(top_exercises),
        strength_progress=strength_progress,
        flare_events=list(flare_events),
        total_sessions=total_sessions,
        total_sets=total_sets,
        good_gut_pct=round(good_gut / total_logs * 100),
        units=units
    )


@app.route("/flare", methods=["GET", "POST"])
@login_required
@onboarding_required
def flare():
    user_id = session["user_id"]

    if request.method == "POST":
        severity = request.form.get("severity", 1)
        notes = request.form.get("notes", "")

        # Record the flare event so it shows up as a shaded band on the progress charts
        db.execute(
            "INSERT INTO flare_events (user_id, severity, notes) VALUES (?, ?, ?)",
            user_id, severity, notes
        )
        generate_flare_plan(user_id)
        flash("Flare mode activated. Your plan has been adjusted.")
        return redirect(url_for("plan"))

    # Check whether the current active plan is already a flare plan
    active = db.execute(
        "SELECT is_flare_plan FROM plans WHERE user_id = ? ORDER BY created_at DESC LIMIT 1",
        user_id
    )
    in_flare = active and active[0]["is_flare_plan"]

    # Translate the stored preference into a readable sentence for the warning box
    profile = db.execute("SELECT flare_preference FROM profiles WHERE user_id = ?", user_id)[0]
    pref_labels = {
        "pause":   "pause your plan completely",
        "gentle":  "switch to gentle movement only",
        "reduced": "reduce intensity and keep going"
    }
    flare_preference_label = pref_labels.get(profile["flare_preference"], "adjust your plan")

    flare_history = db.execute(
        "SELECT * FROM flare_events WHERE user_id = ? ORDER BY started_at DESC LIMIT 10",
        user_id
    )

    return render_template("flare.html",
        in_flare=in_flare,
        flare_preference_label=flare_preference_label,
        flare_history=flare_history
    )


@app.route("/flare_end", methods=["POST"])
@login_required
def flare_end():
    user_id = session["user_id"]

    # Close any open flare event by setting the end date to today
    db.execute(
        """UPDATE flare_events SET ended_at = DATE('now')
           WHERE user_id = ? AND ended_at IS NULL""",
        user_id
    )
    generate_plan(user_id)
    flash("Welcome back! Your normal plan has been restored.")
    return redirect(url_for("plan"))


@app.route("/log_weight", methods=["POST"])
@login_required
def log_weight():
    user_id = session["user_id"]
    p = db.execute("SELECT units FROM profiles WHERE user_id = ?", user_id)[0]
    units = p["units"]

    raw_weight = request.form.get("weight")
    time_of_day = request.form.get("time_of_day", "morning")

    if not raw_weight:
        flash("Please enter a weight.")
        return redirect(url_for("index"))

    # Always store in kg internally — convert on display so charts are consistent
    weight_kg = to_kg(raw_weight, units)
    db.execute(
        "INSERT INTO weight_logs (user_id, weight, units, time_of_day) VALUES (?, ?, ?, ?)",
        user_id, weight_kg, units, time_of_day
    )
    flash("Weight logged!")
    return redirect(url_for("index"))


# ── DEV ONLY — not something you'd ship to production ────────────────────────

@app.route("/dev/reset", methods=["GET", "POST"])
def dev_reset():
    if request.method == "POST":
        email = request.form.get("email")
        user = db.execute("SELECT id FROM users WHERE email = ?", email)
        if user:
            uid = user[0]["id"]

            # Delete in reverse dependency order so foreign key constraints don't complain
            db.execute("DELETE FROM plan_exercises WHERE plan_day_id IN (SELECT id FROM plan_days WHERE plan_id IN (SELECT id FROM plans WHERE user_id = ?))", uid)
            db.execute("DELETE FROM plan_days WHERE plan_id IN (SELECT id FROM plans WHERE user_id = ?)", uid)
            db.execute("DELETE FROM plans WHERE user_id = ?", uid)
            db.execute("DELETE FROM logs WHERE user_id = ?", uid)
            db.execute("DELETE FROM weight_logs WHERE user_id = ?", uid)
            db.execute("DELETE FROM flare_events WHERE user_id = ?", uid)
            db.execute("DELETE FROM profiles WHERE user_id = ?", uid)
            db.execute("DELETE FROM users WHERE id = ?", uid)

            # Wipe Flask session files too — stale sessions cause 500 errors after deletion
            session_dir = os.path.join(os.path.dirname(__file__), "flask_session")
            if os.path.exists(session_dir):
                for f in os.listdir(session_dir):
                    try:
                        os.remove(os.path.join(session_dir, f))
                    except Exception:
                        pass
            session.clear()
            flash(f"User {email} fully reset and all sessions cleared.")
        else:
            flash(f"No user found with email {email}.")
        return redirect("/dev/reset")

    return """
        <form method="post" style="padding:2rem;font-family:sans-serif">
            <h3>Dev reset</h3>
            <input name="email" placeholder="email to delete" style="padding:8px;width:300px">
            <button type="submit" style="padding:8px 16px;margin-left:8px">Delete user</button>
            <p style="color:#888;font-size:13px;margin-top:8px">This also clears all Flask session files automatically.</p>
        </form>
    """


# ── PROFILE ───────────────────────────────────────────────────────────────────

# Only allow image types that browsers can actually display
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


@app.route("/profile", methods=["GET", "POST"])
@login_required
@onboarding_required
def profile():
    user_id = session["user_id"]

    p_rows = db.execute("SELECT * FROM profiles WHERE user_id = ?", user_id)
    if not p_rows:
        return redirect(url_for("questionnaire"))
    p = p_rows[0]
    units = p.get("units", "metric")

    if request.method == "POST":
        action = request.form.get("action")

        if action == "upload_pic":
            file = request.files.get("profile_pic")
            if file and allowed_file(file.filename):
                # Prefix with user ID so multiple users can't overwrite each other's files
                filename = secure_filename(f"user_{user_id}_{file.filename}")
                file.save(os.path.join("static/uploads", filename))
                db.execute("UPDATE profiles SET profile_pic = ? WHERE user_id = ?", filename, user_id)
                flash("Profile picture updated.")
            else:
                flash("Invalid file type. Use PNG, JPG, or WEBP.")
            return redirect(url_for("profile"))

        if action == "change_password":
            current = request.form.get("current_password")
            new_pw  = request.form.get("new_password")
            confirm = request.form.get("confirm_password")
            user = db.execute("SELECT hash FROM users WHERE id = ?", user_id)[0]

            if not check_password_hash(user["hash"], current):
                flash("Current password is incorrect.")
                return redirect(url_for("profile"))
            if new_pw != confirm:
                flash("New passwords do not match.")
                return redirect(url_for("profile"))

            db.execute("UPDATE users SET hash = ? WHERE id = ?",
                       generate_password_hash(new_pw), user_id)
            flash("Password updated.")
            return redirect(url_for("profile"))

        # General profile fields — convert height/weight back to metric for storage
        new_units  = request.form.get("units", "metric")
        raw_height = request.form.get("height")
        raw_weight = request.form.get("weight")

        height_cm = to_cm(raw_height, new_units) if raw_height else p["height_cm"]
        weight_kg = to_kg(raw_weight, new_units) if raw_weight else p["weight_kg"]

        db.execute("""
            UPDATE profiles SET
                name=?, age=?, sex=?, height_cm=?, weight_kg=?,
                current_status=?, activity_level=?, goal=?,
                days_per_week=?, equipment=?, flare_preference=?, units=?
            WHERE user_id=?
        """,
            request.form.get("name"), request.form.get("age"),
            request.form.get("sex"), height_cm, weight_kg,
            request.form.get("current_status"), request.form.get("activity_level"),
            request.form.get("goal"), request.form.get("days_per_week"),
            request.form.get("equipment"), request.form.get("flare_preference"),
            new_units, user_id
        )
        flash("Profile updated.")
        return redirect(url_for("profile"))

    # Convert stored metric values to the user's preferred units for display
    w, w_unit = display_weight(p["weight_kg"], units)
    h, h_unit = display_height(p["height_cm"], units)

    return render_template("profile.html",
        p=p, units=units,
        display_weight=w, weight_unit=w_unit,
        display_height=h, height_unit=h_unit
    )


@app.route("/profile/preview_plan", methods=["POST"])
@login_required
def preview_plan():
    # Generate a sample plan for the new goal without saving anything to the database
    # This is just for the side-by-side comparison modal on the profile page
    user_id = session["user_id"]
    new_goal = request.form.get("goal")
    p = db.execute("SELECT * FROM profiles WHERE user_id = ?", user_id)[0]

    days = int(p["days_per_week"])
    from workout_engine import SPLITS, SPLIT_MUSCLES, SESSION_VOLUMES, DAYS_OF_WEEK
    split_days = SPLITS.get(days, SPLITS[3])
    vol = SESSION_VOLUMES.get(new_goal, SESSION_VOLUMES["maintenance"])

    preview = []
    for i, focus in enumerate(split_days):
        muscles = SPLIT_MUSCLES.get(focus, [])
        equip = p["equipment"]

        # Match the equipment filter logic from the engine
        if equip == "gym":
            equip_list = ("gym", "home", "none")
        elif equip == "home":
            equip_list = ("home", "none")
        else:
            equip_list = ("none",)

        placeholders = ",".join("?" * len(equip_list))
        muscle_placeholders = ",".join("?" * len(muscles))

        if muscles:
            exs = db.execute(
                f"""SELECT name FROM exercises
                    WHERE category='strength'
                    AND muscle_group IN ({muscle_placeholders})
                    AND equipment IN ({placeholders})
                    AND crohns_safe=1
                    ORDER BY RANDOM() LIMIT ?""",
                *muscles, *equip_list,
                max(3, round(vol["exercises"] * 0.8))
            )
        else:
            exs = []

        preview.append({
            "day": DAYS_OF_WEEK[i],
            "focus": focus,
            "exercises": [e["name"] for e in exs],
            "sets": vol["sets"],
            "reps": vol["reps"]
        })

    return jsonify(preview)


@app.route("/profile/confirm_plan", methods=["POST"])
@login_required
def confirm_plan():
    # User confirmed the goal change — update the profile and regenerate for real this time
    user_id = session["user_id"]
    new_goal = request.form.get("goal")
    db.execute("UPDATE profiles SET goal=? WHERE user_id=?", new_goal, user_id)
    generate_plan(user_id)
    flash("Goal updated and new plan generated!")
    return redirect(url_for("plan"))


@app.route("/api/current_plan")
@login_required
def api_current_plan():
    # Returns the current plan as JSON so the profile page comparison modal can fetch it
    user_id = session["user_id"]
    plans = db.execute(
        "SELECT id FROM plans WHERE user_id = ? ORDER BY created_at DESC LIMIT 1",
        user_id
    )
    if not plans:
        return jsonify([])

    plan_id = plans[0]["id"]
    days_raw = db.execute("SELECT * FROM plan_days WHERE plan_id = ? ORDER BY id", plan_id)

    result = []
    for day in days_raw:
        exercises = db.execute(
            """SELECT e.name, pe.sets, pe.reps FROM plan_exercises pe
               JOIN exercises e ON e.id = pe.exercise_id
               WHERE pe.plan_day_id = ? ORDER BY pe.id""",
            day["id"]
        )
        result.append({
            "day_of_week": day["day_of_week"],
            "focus": day["focus"],
            "exercises": [dict(e) for e in exercises]
        })

    return jsonify(result)
