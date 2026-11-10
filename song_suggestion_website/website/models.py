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
        """INSERT OR REPLACE INTO artist_cache
           (artist_key, artist_name, tags, similar_artists, listeners)
           VALUES (?, ?, ?, ?, ?)""",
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