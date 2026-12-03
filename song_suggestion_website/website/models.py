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
    pass_hash              TEXT NOT NULL,
    created_at             TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS profile_artists (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id                INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    artist_name            TEXT NOT NULL,
    source                 TEXT,
    created_at             TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (user_id, artist_name)
);
CREATE TABLE IF NOT EXISTS track_cache (
    artist_key     TEXT PRIMARY KEY,   -- lowercase artist name
    tracks         TEXT,               -- JSON: ["Song A", "Song B", ...] (most popular first)
    last_updated   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS playlists (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name           TEXT NOT NULL,
    created_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS playlist_tracks (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    playlist_id    INTEGER NOT NULL REFERENCES playlists(id) ON DELETE CASCADE,
    position       INTEGER NOT NULL,
    artist_name    TEXT NOT NULL,
    track_name     TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS downvoted_artists (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    artist_name    TEXT NOT NULL COLLATE NOCASE,
    created_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (user_id, artist_name)
);
CREATE TABLE IF NOT EXISTS saved_suggestions (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id                INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    artist_name            TEXT NOT NULL,
    created_at             TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (user_id, artist_name)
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
    conn = get_connection(db_path)
    try:
        current = conn.execute(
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
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    return row

#Artists from user
def add_profile_artists(db_path, user_id, items):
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

    #Top tracks cache
def get_cached_tracks(db_path, artist_name):
    conn = get_connection(db_path)
    row = conn.execute(
        "SELECT tracks FROM track_cache WHERE artist_key = ?", (artist_name.strip().lower(),),).fetchone()
    conn.close()
    return json.loads(row["tracks"]) if row else None

def save_tracks(db_path, artist_name, tracks):
    conn = get_connection(db_path)
    conn.execute(
        "INSERT OR REPLACE INTO track_cache (artist_key, tracks) VALUES (?, ?)",
        (artist_name.strip().lower(), json.dumps(tracks)),)
    conn.commit()
    conn.close()

#Saved playlists
def save_playlist(db_path, user_id, name, tracks):
    conn = get_connection(db_path)
    try:
        cur = conn.execute("INSERT INTO playlists (user_id, name) VALUES (?, ?)", (user_id, name))
        playlist_id = cur.lastrowid
        conn.executemany(
            "INSERT INTO playlist_tracks (playlist_id, position, artist_name, track_name) VALUES (?, ?, ?, ?)",
            [(playlist_id, i, t["artist"], t["track"]) for i, t in enumerate(tracks)],)
        conn.commit()
        return playlist_id
    finally:
        conn.close()

def get_playlists(db_path, user_id):
    """All of a user's playlists, newest first, each with its tracks attached."""
    conn = get_connection(db_path)
    playlists = conn.execute(
        "SELECT * FROM playlists WHERE user_id = ? ORDER BY created_at DESC, id DESC", (user_id,),).fetchall()
    result = []
    for p in playlists:
        rows = conn.execute(
            "SELECT artist_name, track_name FROM playlist_tracks WHERE playlist_id = ? ORDER BY position",
            (p["id"],),).fetchall()
        result.append({"id": p["id"], "name": p["name"], "created_at": p["created_at"],
                       "tracks": [{"artist": r["artist_name"], "track": r["track_name"]} for r in rows]})
    conn.close()
    return result

def get_playlist(db_path, user_id, playlist_id):
    for p in get_playlists(db_path, user_id):
        if p["id"] == playlist_id:
            return p
    return None

def delete_playlist(db_path, user_id, playlist_id):
    conn = get_connection(db_path)
    owned = conn.execute("SELECT id FROM playlists WHERE id = ? AND user_id = ?", (playlist_id, user_id)).fetchone()
    if owned:
        conn.execute("DELETE FROM playlist_tracks WHERE playlist_id = ?", (playlist_id,))
        conn.execute("DELETE FROM playlists WHERE id = ?", (playlist_id,))
        conn.commit()
    conn.close()

#Downvoted (hidden) artists
def add_downvote(db_path, user_id, artist_name):
    conn = get_connection(db_path)
    conn.execute("INSERT OR IGNORE INTO downvoted_artists (user_id, artist_name) VALUES (?, ?)", (user_id, artist_name))
    conn.commit()
    conn.close()

def get_downvotes(db_path, user_id):
    conn = get_connection(db_path)
    rows = conn.execute(
        "SELECT id, artist_name FROM downvoted_artists WHERE user_id = ? ORDER BY created_at DESC, id DESC", (user_id,),).fetchall()
    conn.close()
    return rows

def delete_downvote(db_path, user_id, downvote_id):
    conn = get_connection(db_path)
    conn.execute("DELETE FROM downvoted_artists WHERE id = ? AND user_id = ?", (downvote_id, user_id))
    conn.commit()
    conn.close()