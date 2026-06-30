from cs50 import SQL

db = SQL("sqlite:///workout.db")

# These dicts define how each goal type translates into actual training parameters.
# Sets, reps, rest time, and exercise count per session all vary by goal.
SESSION_VOLUMES = {
    "muscle":      {"sets": 4, "reps": "8-12", "rest": 90,  "exercises": 5},
    "strength":    {"sets": 5, "reps": "3-6",  "rest": 180, "exercises": 4},
    "weight_loss": {"sets": 3, "reps": "12-15","rest": 60,  "exercises": 6},
    "maintenance": {"sets": 3, "reps": "10-12","rest": 75,  "exercises": 4},
}

# Maps number of training days to a weekly split structure.
# 3 days gives Push/Pull/Legs which is a classic beginner-to-intermediate split.
SPLITS = {
    1: ["Full body"],
    2: ["Upper body", "Lower body"],
    3: ["Push", "Pull", "Legs"],
    4: ["Upper body", "Lower body", "Push", "Pull"],
    5: ["Push", "Pull", "Legs", "Upper body", "Lower body"],
    6: ["Push", "Pull", "Legs", "Push", "Pull", "Legs"],
}

# Which muscle groups get trained on each type of split day
SPLIT_MUSCLES = {
    "Full body":   ["chest", "back", "legs", "shoulders", "biceps", "triceps", "core"],
    "Upper body":  ["chest", "back", "shoulders", "biceps", "triceps"],
    "Lower body":  ["legs", "hamstrings", "quads", "glutes", "calves", "core"],
    "Push":        ["chest", "shoulders", "triceps"],
    "Pull":        ["back", "biceps", "hamstrings"],
    "Legs":        ["legs", "quads", "hamstrings", "glutes", "calves"],
}

# Separate split used when the user is in a flare — alternates between gentle movement and mobility
GENTLE_SPLIT = {
    1: ["Gentle full body"],
    2: ["Gentle upper", "Gentle lower"],
    3: ["Gentle full body", "Mobility", "Gentle full body"],
    4: ["Gentle full body", "Mobility", "Gentle full body", "Mobility"],
    5: ["Gentle full body", "Mobility", "Gentle full body", "Mobility", "Gentle full body"],
    6: ["Gentle full body", "Mobility", "Gentle full body", "Mobility", "Gentle full body", "Mobility"],
}

DAYS_OF_WEEK = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _energy_modifier(energy_level):
    # Scales down training volume for users with low energy.
    # Someone at energy level 1 or 2 gets 60% of the normal volume — enough to stay consistent
    # without burning out on days when Crohn's fatigue is a factor.
    if energy_level <= 2:
        return 0.6
    elif energy_level == 3:
        return 0.8
    else:
        return 1.0


def _get_exercises_for_muscles(muscles, equipment, limit, exclude_high_pressure=False):
    # Pulls random exercises that match the target muscle groups and available equipment.
    # Gym users can do home and bodyweight exercises too, so we widen the filter for them.
    if equipment == "gym":
        equip_filter = ("gym", "home", "none")
    elif equipment == "home":
        equip_filter = ("home", "none")
    else:
        equip_filter = ("none",)

    placeholders = ",".join("?" * len(equip_filter))
    muscle_placeholders = ",".join("?" * len(muscles))

    # exclude_high_pressure removes exercises that can be risky after bowel surgery —
    # things like heavy deadlifts that significantly raise intra-abdominal pressure
    rows = db.execute(
        f"""SELECT id, name FROM exercises
            WHERE category = 'strength'
            AND muscle_group IN ({muscle_placeholders})
            AND equipment IN ({placeholders})
            AND crohns_safe = 1
            {"AND high_pressure = 0" if exclude_high_pressure else ""}
            ORDER BY RANDOM()
            LIMIT ?""",
        *muscles, *equip_filter, limit
    )
    return rows


def _get_gentle_exercises(limit):
    # Used for flare plans — only pulls from the gentle and mobility categories
    rows = db.execute(
        "SELECT id, name FROM exercises WHERE category IN ('gentle','mobility') ORDER BY RANDOM() LIMIT ?",
        limit
    )
    return rows


def _get_cardio_exercises(equipment, limit):
    # Cardio gets added to weight loss plans — treadmills and bikes only if the user has gym access
    if equipment == "gym":
        equip_filter = ("gym", "none")
    else:
        equip_filter = ("none",)

    placeholders = ",".join("?" * len(equip_filter))
    rows = db.execute(
        f"SELECT id, name FROM exercises WHERE category = 'cardio' AND equipment IN ({placeholders}) ORDER BY RANDOM() LIMIT ?",
        *equip_filter, limit
    )
    return rows


def generate_plan(user_id):
    # Main entry point — reads the user's profile and builds a full weekly plan.
    # If the user is currently in a moderate or severe flare, it automatically
    # generates a gentle plan instead of a normal training plan.
    profile = db.execute("SELECT * FROM profiles WHERE user_id = ?", user_id)
    if not profile:
        raise ValueError("No profile found for user.")
    p = profile[0]

    goal        = p["goal"]
    days        = int(p["days_per_week"])
    equipment   = p["equipment"]
    energy      = int(p["energy_level"])
    had_surgery = bool(p["had_surgery"])
    status      = p["current_status"]

    # Force a gentle plan if the user reported moderate or severe symptoms during onboarding
    is_flare_plan = status in ("moderate", "severe")

    plan_id = db.execute(
        """INSERT INTO plans (user_id, goal, week_start, is_flare_plan)
           VALUES (?, ?, DATE('now'), ?)""",
        user_id, goal, 1 if is_flare_plan else 0
    )

    modifier = _energy_modifier(energy)

    if is_flare_plan:
        _build_gentle_plan(plan_id, days, modifier)
    else:
        _build_normal_plan(plan_id, goal, days, equipment, modifier, had_surgery)

    return plan_id


def _build_normal_plan(plan_id, goal, days, equipment, modifier, had_surgery):
    vol = SESSION_VOLUMES.get(goal, SESSION_VOLUMES["maintenance"])
    split_days = SPLITS.get(days, SPLITS[3])

    # For weight loss goals, add a cardio exercise to every other session
    cardio_days = set()
    if goal == "weight_loss" and days >= 3:
        cardio_days = {split_days[i] for i in range(0, len(split_days), 2)}

    # Apply the energy modifier so lower-energy users get fewer sets and exercises
    sets     = max(2, round(vol["sets"] * modifier))
    ex_count = max(3, round(vol["exercises"] * modifier))
    reps     = vol["reps"]
    rest     = vol["rest"]

    for i, focus in enumerate(split_days):
        day_name = DAYS_OF_WEEK[i]
        day_id = db.execute(
            "INSERT INTO plan_days (plan_id, day_of_week, focus) VALUES (?, ?, ?)",
            plan_id, day_name, focus
        )

        muscles = SPLIT_MUSCLES.get(focus, SPLIT_MUSCLES["Full body"])
        exercises = _get_exercises_for_muscles(
            muscles, equipment, ex_count,
            exclude_high_pressure=had_surgery
        )

        if focus in cardio_days:
            cardio = _get_cardio_exercises(equipment, 1)
            exercises = exercises + cardio

        for ex in exercises:
            db.execute(
                """INSERT INTO plan_exercises
                   (plan_day_id, exercise_id, sets, reps, rest_seconds)
                   VALUES (?, ?, ?, ?, ?)""",
                day_id, ex["id"], sets, reps, rest
            )


def _build_gentle_plan(plan_id, days, modifier):
    # Used for flare plans — keeps sessions short and low intensity
    # Sets are capped at 2 and only gentle/mobility exercises are included
    split_days = GENTLE_SPLIT.get(days, GENTLE_SPLIT[3])

    for i, focus in enumerate(split_days):
        day_name = DAYS_OF_WEEK[i]
        day_id = db.execute(
            "INSERT INTO plan_days (plan_id, day_of_week, focus) VALUES (?, ?, ?)",
            plan_id, day_name, focus
        )
        ex_count = max(3, round(4 * modifier))
        exercises = _get_gentle_exercises(ex_count)

        for ex in exercises:
            db.execute(
                """INSERT INTO plan_exercises
                   (plan_day_id, exercise_id, sets, reps, rest_seconds)
                   VALUES (?, ?, ?, ?, ?)""",
                day_id, ex["id"], 2, "8-10", 60
            )


def generate_flare_plan(user_id):
    # Called when the user manually activates flare mode from the flare page mid-programme.
    # Creates a new gentle plan and leaves the old one in the database for history.
    profile = db.execute("SELECT * FROM profiles WHERE user_id = ?", user_id)[0]
    days = int(profile["days_per_week"])
    energy = int(profile["energy_level"])
    modifier = _energy_modifier(energy)

    plan_id = db.execute(
        """INSERT INTO plans (user_id, goal, week_start, is_flare_plan)
           VALUES (?, 'maintenance', DATE('now'), 1)""",
        user_id
    )
    _build_gentle_plan(plan_id, days, modifier)
    return plan_id
