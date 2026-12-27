import json
import secrets
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS users (
 id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE COLLATE NOCASE,
 name TEXT NOT NULL, password_hash TEXT NOT NULL,
 role TEXT NOT NULL CHECK(role IN ('fan','admin')), created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS matches (
 id TEXT PRIMARY KEY, state TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS balls (
 match_id TEXT NOT NULL REFERENCES matches(id), seq INTEGER NOT NULL,
 cycle INTEGER NOT NULL, innings INTEGER NOT NULL, over_no INTEGER NOT NULL,
 payload TEXT NOT NULL, PRIMARY KEY(match_id, seq)
);
CREATE INDEX IF NOT EXISTS balls_over_idx ON balls(match_id,cycle,innings,over_no);
CREATE TABLE IF NOT EXISTS predictions (
 id TEXT PRIMARY KEY, match_id TEXT NOT NULL REFERENCES matches(id),
 user_id TEXT NOT NULL REFERENCES users(id), cycle INTEGER NOT NULL,
 innings INTEGER NOT NULL, over_no INTEGER NOT NULL,
 bucket TEXT NOT NULL CHECK(bucket IN ('0-5','6-10','11+')),
 points INTEGER, actual_runs INTEGER, created_at TEXT NOT NULL,
 UNIQUE(match_id,user_id,cycle,innings,over_no)
);
CREATE INDEX IF NOT EXISTS prediction_rank_idx ON predictions(match_id,points);
CREATE TABLE IF NOT EXISTS chat (
 id TEXT PRIMARY KEY, match_id TEXT NOT NULL REFERENCES matches(id),
 user_id TEXT NOT NULL REFERENCES users(id), text TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS chat_match_idx ON chat(match_id,created_at);
CREATE TABLE IF NOT EXISTS chat_attempts (user_id TEXT NOT NULL, ts REAL NOT NULL);
CREATE INDEX IF NOT EXISTS chat_attempts_idx ON chat_attempts(user_id,ts);
CREATE TABLE IF NOT EXISTS summaries (
 match_id TEXT NOT NULL, cycle INTEGER NOT NULL, innings INTEGER NOT NULL,
 payload TEXT NOT NULL, PRIMARY KEY(match_id,cycle,innings)
);
"""

@contextmanager
def connect():
    Path(config.DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=10000")
    conn.execute("PRAGMA synchronous=NORMAL")
    try:
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()

def init_db():
    with connect() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(SCHEMA)
        c.execute("INSERT OR IGNORE INTO settings VALUES ('jwt_secret',?)", (secrets.token_urlsafe(48),))
        return config.JWT_SECRET or c.execute("SELECT value FROM settings WHERE key='jwt_secret'").fetchone()[0]

def encode(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)

def decode(value):
    return json.loads(value)
