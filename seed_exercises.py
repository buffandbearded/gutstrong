from cs50 import SQL

db = SQL("sqlite:///workout.db")

exercises = [
    # ── GYM / STRENGTH ──────────────────────────────────────────────
    ("Barbell back squat",      "strength", "legs",       "gym",  1, 1),
    ("Barbell Romanian deadlift","strength","hamstrings",  "gym",  1, 1),
    ("Barbell bench press",     "strength", "chest",       "gym",  1, 0),
    ("Barbell overhead press",  "strength", "shoulders",   "gym",  1, 0),
    ("Barbell row",             "strength", "back",        "gym",  1, 0),
    ("Lat pulldown",            "strength", "back",        "gym",  1, 0),
    ("Cable row",               "strength", "back",        "gym",  1, 0),
    ("Leg press",               "strength", "legs",        "gym",  1, 0),
    ("Leg curl",                "strength", "hamstrings",  "gym",  1, 0),
    ("Leg extension",           "strength", "quads",       "gym",  1, 0),
    ("Cable chest fly",         "strength", "chest",       "gym",  1, 0),
    ("Tricep pushdown",         "strength", "triceps",     "gym",  1, 0),
    ("Barbell curl",            "strength", "biceps",      "gym",  1, 0),
    ("Incline dumbbell press",  "strength", "chest",       "gym",  1, 0),
    ("Dumbbell lateral raise",  "strength", "shoulders",   "gym",  1, 0),
    ("Face pull",               "strength", "shoulders",   "gym",  1, 0),
    ("Seated calf raise",       "strength", "calves",      "gym",  1, 0),
    ("Hip thrust",              "strength", "glutes",      "gym",  1, 0),
    ("Dumbbell row",            "strength", "back",        "gym",  1, 0),
    ("Dumbbell shoulder press", "strength", "shoulders",   "gym",  1, 0),

    # ── HOME / MINIMAL ───────────────────────────────────────────────
    ("Push-up",                 "strength", "chest",       "home", 1, 0),
    ("Pike push-up",            "strength", "shoulders",   "home", 1, 0),
    ("Diamond push-up",         "strength", "triceps",     "home", 1, 0),
    ("Dumbbell goblet squat",   "strength", "legs",        "home", 1, 0),
    ("Dumbbell Romanian deadlift","strength","hamstrings",  "home", 1, 0),
    ("Dumbbell curl",           "strength", "biceps",      "home", 1, 0),
    ("Dumbbell tricep extension","strength","triceps",      "home", 1, 0),
    ("Resistance band row",     "strength", "back",        "home", 1, 0),
    ("Resistance band pull-apart","strength","shoulders",   "home", 1, 0),
    ("Glute bridge",            "strength", "glutes",      "home", 1, 0),
    ("Reverse lunge",           "strength", "legs",        "home", 1, 0),
    ("Step-up",                 "strength", "legs",        "home", 1, 0),

    # ── BODYWEIGHT ONLY ──────────────────────────────────────────────
    ("Bodyweight squat",        "strength", "legs",        "none", 1, 0),
    ("Wall sit",                "strength", "legs",        "none", 1, 0),
    ("Plank",                   "strength", "core",        "none", 1, 0),
    ("Side plank",              "strength", "core",        "none", 1, 0),
    ("Dead bug",                "strength", "core",        "none", 1, 0),
    ("Bird dog",                "strength", "core",        "none", 1, 0),
    ("Superman hold",           "strength", "back",        "none", 1, 0),
    ("Glute bridge (BW)",       "strength", "glutes",      "none", 1, 0),
    ("Clamshell",               "strength", "glutes",      "none", 1, 0),
    ("Bodyweight lunge",        "strength", "legs",        "none", 1, 0),

    # ── CARDIO ───────────────────────────────────────────────────────
    ("Brisk walk",              "cardio",   "full body",   "none", 1, 0),
    ("Treadmill walk incline",  "cardio",   "full body",   "gym",  1, 0),
    ("Stationary bike (easy)",  "cardio",   "full body",   "gym",  1, 0),
    ("Stationary bike (moderate)","cardio", "full body",   "gym",  1, 0),
    ("Elliptical",              "cardio",   "full body",   "gym",  1, 0),
    ("Rowing machine",          "cardio",   "full body",   "gym",  1, 0),
    ("Jump rope",               "cardio",   "full body",   "none", 1, 0),
    ("Jogging",                 "cardio",   "full body",   "none", 1, 0),

    # ── GENTLE / FLARE-SAFE ──────────────────────────────────────────
    ("Gentle walk",             "gentle",   "full body",   "none", 1, 0),
    ("Seated leg raises",       "gentle",   "legs",        "none", 1, 0),
    ("Seated marching",         "gentle",   "legs",        "none", 1, 0),
    ("Supine knee hug",         "gentle",   "core",        "none", 1, 0),
    ("Cat-cow stretch",         "gentle",   "back",        "none", 1, 0),
    ("Child's pose",            "gentle",   "back",        "none", 1, 0),
    ("Supine spinal twist",     "gentle",   "back",        "none", 1, 0),
    ("Diaphragmatic breathing", "gentle",   "core",        "none", 1, 0),
    ("Wall supported squat",    "gentle",   "legs",        "none", 1, 0),
    ("Ankle circles",           "gentle",   "mobility",    "none", 1, 0),
    ("Shoulder rolls",          "gentle",   "shoulders",   "none", 1, 0),
    ("Standing hip circles",    "gentle",   "hips",        "none", 1, 0),

    # ── MOBILITY ─────────────────────────────────────────────────────
    ("Hip flexor stretch",      "mobility", "hips",        "none", 1, 0),
    ("Hamstring stretch",       "mobility", "hamstrings",  "none", 1, 0),
    ("Chest opener stretch",    "mobility", "chest",       "none", 1, 0),
    ("Doorway pec stretch",     "mobility", "chest",       "none", 1, 0),
    ("Thoracic rotation",       "mobility", "back",        "none", 1, 0),
    ("90-90 hip stretch",       "mobility", "hips",        "none", 1, 0),
    ("Couch stretch",           "mobility", "hips",        "none", 1, 0),
    ("Foam roll quads",         "mobility", "quads",       "gym",  1, 0),
    ("Foam roll IT band",       "mobility", "legs",        "gym",  1, 0),
]

# Clear existing and re-seed
db.execute("DELETE FROM exercises")

for ex in exercises:
    name, category, muscle_group, equipment, crohns_safe, high_pressure = ex
    db.execute(
        """INSERT INTO exercises
           (name, category, muscle_group, equipment, crohns_safe, high_pressure)
           VALUES (?, ?, ?, ?, ?, ?)""",
        name, category, muscle_group, equipment, crohns_safe, high_pressure
    )

print(f"Seeded {len(exercises)} exercises.")