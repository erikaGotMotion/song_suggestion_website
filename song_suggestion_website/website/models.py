import json
import sqlite3
 #SCHEMA 
SCHEMA = """
CREATE TABLE IF NOT EXISTS artist_cache (
    artist_key      TEXT PRIMARY KEY,   -- lowercase name the user typed
    artist_name     TEXT,               -- canonical name from Last.fm
    tags            TEXT,               -- JSON: {"indie": 1.0, "folk": 0.8}
    similar_artists TEXT,               -- JSON: [{"name": "...", "match": 0.93}]
    listeners       INTEGER,
    last_updated    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
 
CREATE TABLE IF NOT EXISTS feedback (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id    TEXT,
    artist_name   TEXT,
    feedback_type TEXT,                 -- 'like' or 'dislike'
    created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
 
CREATE TABLE IF NOT EXISTS evaluation_runs (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    run_at                  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    k                       INTEGER,
    baseline_precision_at_k REAL,
    model_precision_at_k    REAL,
    baseline_recall_at_k    REAL,
    model_recall_at_k       REAL,
    notes                   TEXT
);

CREATE TABLE IF NOT EXISTS users (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    username               TEXT NOT NULL UNIQUE,
    email                  TEXT NOT NULL UNIQUE,
    pass_hash              TEXT NOT NULL
    created_at             TIMESTAMP DEFAULT CURRENT_TIMESTAMP)
);

CREATE TABLE IF NOT EXISTS profile_artists (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id                INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    artist_name            TEXT NOT NULL,
    source                 TEXT,
    created_at             TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (users_id, artist_name)
);

CREATE TABLE IF NOT EXISTS saved_suggestions (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id                INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    artist_name            TEXT NOT NULL,
    created_at             TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (users_id, artist_name)
);
"""
 
 
def get_connection(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn
 
 
def init_db(db_path):
    conn = get_connection(db_path)
    conn.executescript(SCHEMA)
    conn.commit()
    conn.close()
 
 
def get_cached_artist(db_path, name):
    conn = get_connection(db_path)
    row = conn.execute(
        "SELECT * FROM artist_cache WHERE artist_key = ?",
        (name.strip().lower(),),
    ).fetchone()
    conn.close()
    if row is None:
        return None
    return {
        "name": row["artist_name"],
        "tags": json.loads(row["tags"]),
        "similar": json.loads(row["similar_artists"]),
        "listeners": row["listeners"],
    }
 
 
def save_artist(db_path, key_name, data):
    conn = get_connection(db_path)
    conn.execute(
        """INSERT OR REPLACE INTO artist_cache (artist_key, artist_name, tags, similar_artists, listeners) VALUES (?, ?, ?, ?, ?)""",
        (
            key_name.strip().lower(),
            data["name"],
            json.dumps(data["tags"]),
            json.dumps(data["similar"]),
            data["listeners"],
        ),
    )
    conn.commit()
    conn.close()

#Users
def create_user(db_path, username, email, pass_hash):
    onn = get_connection(db_path)
    try:
        current = conn.executive(
            "INSERT INTO users (username, email, pass_hash) VALUES (?, ?, ?)", (username, email, pass_hash),)
        conn.commit()
        return current.lastrowid
    
    finally:
        conn.close()

def get_user_by_email(db_path, email):
    conn = get_connection(db_path)
    row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    conn.close()
    return row

def get_user_by_id(db_path, user_id):
    conn = get_connection(db_path)
    row = conn.execute("SELECT * FROM users WHERE id = ?", (id,)).fetchone()
    conn.close()
    return row

#Artists from user
def add_profile_artists(db_path, user_id):
    conn = get_connection(db_path)
    conn.executemany(
        "INSERT OR IGNORE INTO profile_artists (user_id, artist_name, source) VALUES (?, ?, ?)", [(user_id, name, source) for name, source in items],)
    conn.commit()
    conn.close()

def get_profile_artists(db_path, user_id):
    conn = get_connection(db_path)
    rows = conn.execute(
        "SELECT * FROM profile_artists WHERE user_id = ? ORDER BY created_at DESC, id DESC", (user_id,),).fetchall()
    conn.commit()
    conn.close()
    return rows

def delete_profile_artist(db_path, user_id, artist_id):
    conn = get_connection(db_path)
    conn.execute("DELETE FROM profile_artists WHERE id = ? AND user_id = ?", (artist_id, user_id))
    conn.commit()
    conn.close()

#Suggestions 
def save_suggestion(db_path, user_id, artist_name):
    conn = get_connection(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO saved_suggestions (user_id, artist_name) VALUES (?, ?)", (user_id, artist_name),)
    conn.commit()
    conn.close()

def get_saved_suggestions(db_path, user_id):
    conn = get_connection(db_path)
    rows = conn.execute(
        "SELECT * FROM saved_suggestions WHERE user_id = ? ORDER BY created_at DESC, id DESC", (user_id,),).fetchall()
    conn.close()
    return rows

def delete_saved_suggestion(db_path, user_id, suggestion_id):
    conn = get_connection(db_path)
    conn.execute("DELETE FROM saved_suggestions WHERE id = ? AND user_id = ?", (suggestion_id, user_id))
    conn.commit()
    conn.close()