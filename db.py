"""Storage layer. SQLite by default; PostgreSQL when DATABASE_URL starts with postgres."""
import os, sqlite3
from contextlib import contextmanager
from pathlib import Path

DATA_DIR = Path(os.getenv("DATA_DIR", Path(__file__).parent / "data"))
DATABASE_URL = os.getenv("DATABASE_URL", "")
IS_PG = DATABASE_URL.startswith("postgres")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE, pw_hash TEXT NOT NULL,
  created_at TEXT NOT NULL, consent_version TEXT NOT NULL, consent_at TEXT NOT NULL, train_consent INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS profiles (user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  data TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS weights (user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  day TEXT NOT NULL, weight_kg REAL NOT NULL, PRIMARY KEY (user_id, day));
CREATE TABLE IF NOT EXISTS meal_logs (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  day TEXT NOT NULL, time TEXT NOT NULL, meal TEXT NOT NULL, food TEXT NOT NULL, grams REAL NOT NULL, nutrients TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_meal_user_day ON meal_logs (user_id, day);
CREATE TABLE IF NOT EXISTS workouts (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  day TEXT NOT NULL, time TEXT NOT NULL, kind TEXT NOT NULL, minutes REAL NOT NULL, kcal INTEGER NOT NULL,
  source TEXT NOT NULL, steps INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS ix_work_user_day ON workouts (user_id, day);
CREATE TABLE IF NOT EXISTS feedback (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  image TEXT NOT NULL, predictions TEXT NOT NULL, model_version TEXT NOT NULL, label TEXT, status TEXT NOT NULL,
  created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS photo_data (id TEXT PRIMARY KEY REFERENCES feedback(id) ON DELETE CASCADE,
  features TEXT NOT NULL, jpeg TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS photo_seed (id TEXT PRIMARY KEY, label TEXT NOT NULL, features TEXT NOT NULL, jpeg TEXT NOT NULL,
  created_at TEXT NOT NULL);
"""

class Conn:
    def __init__(self, raw): self.raw = raw
    def run(self, sql, args=()):
        """Run SQL written with ? placeholders. Returns a cursor."""
        if IS_PG:
            cur = self.raw.cursor(); cur.execute(sql.replace("?", "%s"), args); return cur
        return self.raw.execute(sql, args)
    def all(self, sql, args=()):
        cur = self.run(sql, args); names = [d[0] for d in cur.description]
        return [dict(zip(names, row)) for row in cur.fetchall()]
    def one(self, sql, args=()):
        rows = self.all(sql, args); return rows[0] if rows else None

@contextmanager
def connect():
    """One transaction: commits on success, rolls back on error."""
    if IS_PG:
        import psycopg2
        raw = psycopg2.connect(DATABASE_URL)
    else:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        raw = sqlite3.connect(DATA_DIR / "nutriscan.db", timeout=15)
        raw.execute("PRAGMA foreign_keys = ON")
    try:
        yield Conn(raw); raw.commit()
    except BaseException:
        raw.rollback(); raise
    finally:
        raw.close()

def init():
    with connect() as c:
        if not IS_PG: c.raw.execute("PRAGMA journal_mode = WAL")
        for stmt in SCHEMA.split(";"):
            if stmt.strip(): c.run(stmt)
