from __future__ import annotations

import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable, Iterator


def _database_path() -> str:
    url = os.getenv("DATABASE_URL", "")
    if url.startswith("sqlite:///"):
        return url.removeprefix("sqlite:///")
    return os.getenv("STORE_INTELLIGENCE_DB", "store_intelligence.sqlite3")


DB_PATH = _database_path()


def _connect_raw() -> sqlite3.Connection:
    path = DB_PATH
    if path not in {":memory:", ""}:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    conn = _connect_raw()
    _ensure_schema(conn)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS events (
            event_id TEXT PRIMARY KEY,
            store_id TEXT NOT NULL,
            camera_id TEXT NOT NULL,
            visitor_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            zone_id TEXT,
            dwell_ms INTEGER NOT NULL DEFAULT 0,
            is_staff INTEGER NOT NULL DEFAULT 0,
            confidence REAL NOT NULL,
            metadata_json TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_events_store_time
            ON events(store_id, timestamp);
        CREATE INDEX IF NOT EXISTS idx_events_store_visitor
            ON events(store_id, visitor_id);

        CREATE TABLE IF NOT EXISTS pos_transactions (
            transaction_id TEXT PRIMARY KEY,
            store_id TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            basket_value_inr REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_pos_store_time
            ON pos_transactions(store_id, timestamp);
        """
    )


def _row_to_event(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "event_id": row["event_id"],
        "store_id": row["store_id"],
        "camera_id": row["camera_id"],
        "visitor_id": row["visitor_id"],
        "event_type": row["event_type"],
        "timestamp": row["timestamp"],
        "zone_id": row["zone_id"],
        "dwell_ms": row["dwell_ms"],
        "is_staff": bool(row["is_staff"]),
        "confidence": row["confidence"],
        "metadata": json.loads(row["metadata_json"]),
    }


def insert_pos(conn: sqlite3.Connection, transactions: Iterable[dict[str, Any]]) -> int:
    inserted = 0
    for txn in transactions:
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO pos_transactions
                (transaction_id, store_id, timestamp, basket_value_inr)
            VALUES (?, ?, ?, ?)
            """,
            (
                str(txn["transaction_id"]),
                str(txn["store_id"]),
                str(txn["timestamp"]),
                float(txn["basket_value_inr"]),
            ),
        )
        inserted += cur.rowcount
    return inserted


class StoreDatastore:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        with connect():
            pass

    def add_event_if_idempotent(self, event: dict[str, Any]) -> bool:
        metadata = event.get("metadata") or {}
        with self._lock, connect() as conn:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO events
                    (event_id, store_id, camera_id, visitor_id, event_type, timestamp,
                     zone_id, dwell_ms, is_staff, confidence, metadata_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(event["event_id"]),
                    str(event["store_id"]),
                    str(event["camera_id"]),
                    str(event["visitor_id"]),
                    str(event["event_type"]),
                    event["timestamp"],
                    event.get("zone_id"),
                    int(event.get("dwell_ms") or 0),
                    1 if event.get("is_staff") else 0,
                    float(event["confidence"]),
                    json.dumps(metadata, separators=(",", ":")),
                ),
            )
            return cur.rowcount == 1

    def get_store_events(self, store_id: str) -> list[dict[str, Any]]:
        with self._lock, connect() as conn:
            rows = conn.execute(
                "SELECT * FROM events WHERE store_id = ? ORDER BY timestamp, event_id",
                (store_id,),
            ).fetchall()
        return [_row_to_event(row) for row in rows]

    def list_store_ids(self) -> list[str]:
        with self._lock, connect() as conn:
            rows = conn.execute("SELECT DISTINCT store_id FROM events ORDER BY store_id").fetchall()
        return [row["store_id"] for row in rows]

    def get_pos_transactions(self, store_id: str) -> list[dict[str, Any]]:
        with self._lock, connect() as conn:
            rows = conn.execute(
                "SELECT * FROM pos_transactions WHERE store_id = ? ORDER BY timestamp",
                (store_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def clear_all(self) -> None:
        with self._lock, connect() as conn:
            conn.execute("DELETE FROM events")
            conn.execute("DELETE FROM pos_transactions")


datastore = StoreDatastore()
