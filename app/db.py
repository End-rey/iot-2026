from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import settings


@dataclass
class NormalizedReading:
    device_id: str
    ts: datetime
    temperature_c: float | None = None
    humidity_percent: float | None = None
    co2_ppm: float | None = None
    pm25_ugm3: float | None = None
    pm10_ugm3: float | None = None
    tvoc_ppb: float | None = None
    noise_db: float | None = None
    raw_payload: dict[str, Any] | list[Any] | str | None = None


def _connection() -> sqlite3.Connection:
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id TEXT NOT NULL,
                ts TEXT NOT NULL,
                temperature_c REAL,
                humidity_percent REAL,
                co2_ppm REAL,
                pm25_ugm3 REAL,
                pm10_ugm3 REAL,
                tvoc_ppb REAL,
                noise_db REAL,
                raw_payload TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_readings_device_ts
            ON readings(device_id, ts DESC)
            """
        )


def insert_reading(reading: NormalizedReading) -> int:
    raw_payload_text = None
    if reading.raw_payload is not None:
        raw_payload_text = json.dumps(reading.raw_payload, ensure_ascii=False)

    with _connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO readings (
                device_id,
                ts,
                temperature_c,
                humidity_percent,
                co2_ppm,
                pm25_ugm3,
                pm10_ugm3,
                tvoc_ppb,
                noise_db,
                raw_payload
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                reading.device_id,
                reading.ts.astimezone(timezone.utc).isoformat(),
                reading.temperature_c,
                reading.humidity_percent,
                reading.co2_ppm,
                reading.pm25_ugm3,
                reading.pm10_ugm3,
                reading.tvoc_ppb,
                reading.noise_db,
                raw_payload_text,
            ),
        )
        return int(cursor.lastrowid)


def _rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        if item.get("raw_payload"):
            item["raw_payload"] = json.loads(item["raw_payload"])
        result.append(item)
    return result


def get_recent_readings(limit: int = 100, device_id: str | None = None) -> list[dict[str, Any]]:
    query = "SELECT * FROM readings"
    params: list[Any] = []
    if device_id:
        query += " WHERE device_id = ?"
        params.append(device_id)
    query += " ORDER BY ts DESC LIMIT ?"
    params.append(limit)

    with _connection() as conn:
        rows = conn.execute(query, params).fetchall()
    return _rows_to_dicts(rows)


def get_summary(device_id: str | None = None) -> dict[str, Any]:
    conditions = ""
    params: list[Any] = []
    if device_id:
        conditions = "WHERE device_id = ?"
        params.append(device_id)

    with _connection() as conn:
        latest = conn.execute(
            f"SELECT * FROM readings {conditions} ORDER BY ts DESC LIMIT 1",
            params,
        ).fetchone()
        count = conn.execute(
            f"SELECT COUNT(*) AS total FROM readings {conditions}",
            params,
        ).fetchone()

    latest_payload = None
    if latest:
        latest_payload = dict(latest)
        if latest_payload.get("raw_payload"):
            latest_payload["raw_payload"] = json.loads(latest_payload["raw_payload"])

    return {
        "latest": latest_payload,
        "total_readings": int(count["total"]) if count else 0,
    }


def get_timeseries(hours: int = 24, device_id: str | None = None) -> list[dict[str, Any]]:
    conditions = "WHERE ts >= datetime('now', ?)"
    params: list[Any] = [f"-{hours} hours"]
    if device_id:
        conditions += " AND device_id = ?"
        params.append(device_id)

    with _connection() as conn:
        rows = conn.execute(
            f"""
            SELECT *
            FROM readings
            {conditions}
            ORDER BY ts ASC
            """,
            params,
        ).fetchall()
    return _rows_to_dicts(rows)
