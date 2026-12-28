"""SQLite-backed persistence per synthetic application.

Each service process uses a separate SQLite file. Changes persist across restarts.
"""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from fixtures import SEED


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self, path: str, kind: str):
        self.path = str(path)
        self.kind = kind
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self.db() as db:
            db.execute("CREATE TABLE IF NOT EXISTS records (collection TEXT NOT NULL, record_id TEXT NOT NULL, data TEXT NOT NULL, updated_at TEXT NOT NULL, PRIMARY KEY(collection, record_id))")
            db.execute("CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, action TEXT NOT NULL, collection TEXT NOT NULL, record_id TEXT NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL)")
            for collection, records in SEED.get(kind, {}).items():
                for record in records:
                    db.execute(
                        "INSERT OR IGNORE INTO records (collection,record_id,data,updated_at) VALUES(?,?,?,?)",
                        (collection, record["id"], json.dumps(record), utcnow()),
                    )

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=8)
        db.row_factory = sqlite3.Row
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def get(self, collection: str, record_id: str) -> dict | None:
        with self.db() as db:
            row = db.execute(
                "SELECT data FROM records WHERE collection=? AND record_id=?",
                (collection, record_id),
            ).fetchone()
        return json.loads(row["data"]) if row else None

    def all(self, collection: str) -> list[dict]:
        with self.db() as db:
            rows = db.execute(
                "SELECT data FROM records WHERE collection=? ORDER BY record_id",
                (collection,),
            ).fetchall()
        return [json.loads(r["data"]) for r in rows]

    def put(self, collection: str, record: dict, action: str = "upsert") -> dict:
        data = json.dumps(record)
        with self.db() as db:
            db.execute(
                "INSERT INTO records(collection, record_id, data, updated_at) VALUES(?,?,?,?) ON CONFLICT(collection,record_id) DO UPDATE SET data=excluded.data,updated_at=excluded.updated_at",
                (collection, record["id"], data, utcnow()),
            )
            db.execute(
                "INSERT INTO events(action,collection,record_id,payload,created_at) VALUES(?,?,?,?,?)",
                (action, collection, record["id"], data, utcnow()),
            )
        return record

    def events(self, limit: int = 30) -> list[dict]:
        with self.db() as db:
            rows = db.execute(
                "SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]
