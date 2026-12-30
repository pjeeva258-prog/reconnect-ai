import os, sqlite3
from contextlib import contextmanager
from pathlib import Path
from werkzeug.security import generate_password_hash

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "database" / "reconnect.db"

@contextmanager
def get_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def init_db():
    with get_db() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
          password_hash TEXT NOT NULL,
          role TEXT NOT NULL DEFAULT 'receiver' CHECK(role IN ('donor','receiver','admin')),
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS items (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          title TEXT NOT NULL, description TEXT NOT NULL,
          category TEXT NOT NULL, condition TEXT NOT NULL,
          location TEXT NOT NULL, image TEXT,
          status TEXT NOT NULL DEFAULT 'available'
            CHECK(status IN ('available','reserved','reused','removed')),
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS requests (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
          requester_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          message TEXT NOT NULL DEFAULT '',
          status TEXT NOT NULL DEFAULT 'pending'
            CHECK(status IN ('pending','approved','rejected','completed','cancelled')),
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(item_id, requester_id)
        );
        CREATE TABLE IF NOT EXISTS reports (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
          reporter_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          reason TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'open',
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """)
        # Demo data is inserted only when the platform has no users.
        if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            demo_hash = generate_password_hash("DemoPass123!")
            db.execute("INSERT INTO users(name,email,password_hash,role) VALUES(?,?,?,?)",
                       ("Demo Donor", "donor@example.com", demo_hash, "donor"))
            db.execute("INSERT INTO users(name,email,password_hash,role) VALUES(?,?,?,?)",
                       ("Demo Receiver", "receiver@example.com", demo_hash, "receiver"))
            donor_id = db.execute("SELECT id FROM users WHERE email=?", ("donor@example.com",)).fetchone()[0]
            samples = [
              ("Engineering textbooks", "A set of first-year engineering textbooks in good readable condition.", "Books", "Good", "Kariapatti"),
              ("Study table", "A compact wooden study table. Minor scratches, structurally sound.", "Furniture", "Used - good", "Madurai"),
              ("School backpack", "Clean backpack with working zips, suitable for school or college.", "Bags", "Good", "Virudhunagar"),
              ("Desk lamp", "LED desk lamp in working condition. Includes USB cable.", "Electronics", "Like new", "Kariapatti")
            ]
            db.executemany("""INSERT INTO items(user_id,title,description,category,condition,location)
                              VALUES(?,?,?,?,?,?)""",
                           [(donor_id,*x) for x in samples])
