CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE,
    hash TEXT NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE,
    name TEXT,
    age INTEGER,
    sex TEXT,
    height_cm REAL,
    weight_kg REAL,
    -- Crohn's specific
    diagnosis_year INTEGER,
    current_status TEXT,        -- 'remission' | 'mild' | 'moderate' | 'severe'
    had_surgery INTEGER DEFAULT 0,
    energy_level INTEGER,       -- 1-5
    -- preferences
    activity_level TEXT,        -- 'sedentary' | 'light' | 'moderate' | 'athlete'
    goal TEXT,                  -- 'muscle' | 'strength' | 'weight_loss' | 'maintenance'
    days_per_week INTEGER,
    equipment TEXT,             -- 'gym' | 'home' | 'none'
    flare_preference TEXT,      -- 'pause' | 'gentle' | 'reduced'
    onboarded INTEGER DEFAULT 0,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS exercises (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    category TEXT,              -- 'strength' | 'cardio' | 'mobility' | 'gentle'
    muscle_group TEXT,
    equipment TEXT,
    crohns_safe INTEGER DEFAULT 1,  -- 0 = avoid during flare
    high_pressure INTEGER DEFAULT 0 -- 1 = avoid post-surgery (e.g. heavy deadlift)
);

CREATE TABLE IF NOT EXISTS plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    goal TEXT,
    week_start DATE,
    is_flare_plan INTEGER DEFAULT 0,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS plan_days (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_id INTEGER NOT NULL,
    day_of_week TEXT,           -- 'Monday', 'Tuesday' etc.
    focus TEXT,                 -- e.g. 'Upper body push'
    FOREIGN KEY (plan_id) REFERENCES plans(id)
);

CREATE TABLE IF NOT EXISTS plan_exercises (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_day_id INTEGER NOT NULL,
    exercise_id INTEGER NOT NULL,
    sets INTEGER,
    reps TEXT,                  -- stored as '8-12' or '5' etc.
    rest_seconds INTEGER,
    FOREIGN KEY (plan_day_id) REFERENCES plan_days(id),
    FOREIGN KEY (exercise_id) REFERENCES exercises(id)
);

CREATE TABLE IF NOT EXISTS logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    exercise_id INTEGER NOT NULL,
    logged_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    sets_done INTEGER,
    reps_done INTEGER,
    weight_kg REAL,
    perceived_effort INTEGER,   -- 1-10 (RPE scale)
    gut_feeling TEXT,           -- 'good' | 'okay' | 'rough'
    notes TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (exercise_id) REFERENCES exercises(id)
);

CREATE TABLE IF NOT EXISTS flare_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    started_at DATE DEFAULT CURRENT_DATE,
    ended_at DATE,
    severity INTEGER,           -- 1 mild, 2 moderate, 3 severe
    notes TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id)
);