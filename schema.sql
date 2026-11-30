-- DehadiQ database schema (SQLite).
-- Created automatically the first time the app runs.

CREATE TABLE IF NOT EXISTS users (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    name             TEXT    NOT NULL,
    email            TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    password         TEXT    NOT NULL,                       -- hashed, never plain text
    role             TEXT    NOT NULL CHECK (role IN ('labor', 'employee', 'admin')),
    cnic             TEXT    NOT NULL UNIQUE,                -- 13 digits, no dashes
    phone            TEXT    NOT NULL UNIQUE,                -- 03XXXXXXXXX
    phone_verified   INTEGER NOT NULL DEFAULT 0,             -- 1 after the SMS code is confirmed
    skill            TEXT    NOT NULL,
    experience_years INTEGER NOT NULL DEFAULT 0,
    area             TEXT    NOT NULL,
    latitude         REAL,
    longitude        REAL,
    availability     TEXT    NOT NULL DEFAULT 'available'
                             CHECK (availability IN ('available', 'unavailable')),
    created_at       TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_users_role_availability ON users (role, availability);
CREATE INDEX IF NOT EXISTS idx_users_skill             ON users (skill);

-- One active phone-verification code per user (only a keyed hash is stored).
CREATE TABLE IF NOT EXISTS phone_otps (
    user_id    INTEGER PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
    otp_hash   TEXT    NOT NULL,
    expires_at INTEGER NOT NULL,
    attempts   INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL
);
