from __future__ import annotations

import sqlite3
from pathlib import Path


DB_PATH = Path(__file__).resolve().parent.parent / "plans.db"


def initialize_database() -> None:
    with sqlite3.connect(DB_PATH) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS plans (
                id TEXT PRIMARY KEY,
                week_start TEXT NOT NULL,
                plan_json TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )


def save_plan(plan_id: str, week_start: str, plan_json: str) -> None:
    with sqlite3.connect(DB_PATH) as connection:
        connection.execute(
            "INSERT OR REPLACE INTO plans (id, week_start, plan_json) VALUES (?, ?, ?)",
            (plan_id, week_start, plan_json),
        )


def get_plan(plan_id: str) -> str | None:
    with sqlite3.connect(DB_PATH) as connection:
        row = connection.execute(
            "SELECT plan_json FROM plans WHERE id = ?", (plan_id,)
        ).fetchone()
    return row[0] if row else None


def list_plans() -> list[dict]:
    with sqlite3.connect(DB_PATH) as connection:
        rows = connection.execute(
            """
            SELECT id, week_start, created_at
            FROM plans
            ORDER BY created_at DESC
            """
        ).fetchall()
    return [
        {"id": row[0], "week_start": row[1], "created_at": row[2]}
        for row in rows
    ]
