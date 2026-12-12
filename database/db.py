from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "pricepilot.db"
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def get_connection(db_path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: Path | str = DEFAULT_DB_PATH) -> None:
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    with get_connection(db_path) as conn:
        conn.executescript(schema_sql)
        conn.commit()


def add_tracked_product(
    competitor_name: str,
    product_label: str,
    product_url: str,
    category: Optional[str] = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> int:
    created_at = utc_now_iso()
    clean_category = category.strip() if category and category.strip() else None
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO tracked_products (
                competitor_name, product_label, product_url, category, created_at
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (
                competitor_name.strip(),
                product_label.strip(),
                product_url.strip(),
                clean_category,
                created_at,
            ),
        )
        conn.commit()
        return int(cursor.lastrowid)


def list_tracked_products(db_path: Path | str = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, competitor_name, product_label, product_url, category, created_at
            FROM tracked_products
            ORDER BY id DESC
            """
        ).fetchall()
        return [dict(r) for r in rows]


def delete_tracked_product(product_id: int, db_path: Path | str = DEFAULT_DB_PATH) -> bool:
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            "DELETE FROM tracked_products WHERE id = ?",
            (product_id,),
        )
        conn.commit()
        return cursor.rowcount > 0


def insert_observation(
    tracked_product_id: int,
    product_name: Optional[str],
    price: Optional[float],
    currency: Optional[str],
    availability: Optional[str],
    discount_text: Optional[str],
    variant: Optional[str],
    source_url: str,
    observed_at: str,
    extraction_status: str,
    needs_review: bool,
    extraction_note: Optional[str],
    db_path: Path | str = DEFAULT_DB_PATH,
) -> int:
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO price_observations (
                tracked_product_id, product_name, price, currency, availability,
                discount_text, variant, source_url, observed_at,
                extraction_status, needs_review, extraction_note
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                tracked_product_id,
                product_name,
                price,
                currency,
                availability,
                discount_text,
                variant,
                source_url,
                observed_at,
                extraction_status,
                1 if needs_review else 0,
                extraction_note,
            ),
        )
        conn.commit()
        return int(cursor.lastrowid)


def get_latest_two_successful_observations(
    tracked_product_id: int,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> tuple[Optional[dict[str, Any]], Optional[dict[str, Any]]]:
    """Return (latest_valid, previous_valid) successful observations with non-null price."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT *
            FROM price_observations
            WHERE tracked_product_id = ?
              AND extraction_status = 'success'
              AND price IS NOT NULL
            ORDER BY observed_at DESC, id DESC
            LIMIT 2
            """,
            (tracked_product_id,),
        ).fetchall()
        latest = dict(rows[0]) if len(rows) >= 1 else None
        previous = dict(rows[1]) if len(rows) >= 2 else None
        return latest, previous


def get_latest_observation_any_status(
    tracked_product_id: int,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> Optional[dict[str, Any]]:
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT *
            FROM price_observations
            WHERE tracked_product_id = ?
            ORDER BY observed_at DESC, id DESC
            LIMIT 1
            """,
            (tracked_product_id,),
        ).fetchone()
        return dict(row) if row else None


def get_observations_for_product(
    tracked_product_id: int,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT *
            FROM price_observations
            WHERE tracked_product_id = ?
            ORDER BY observed_at ASC, id ASC
            """,
            (tracked_product_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def get_all_observations(db_path: Path | str = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT
                o.id AS observation_id,
                o.tracked_product_id,
                p.competitor_name,
                p.product_label,
                p.category,
                o.product_name,
                o.price,
                o.currency,
                o.availability,
                o.discount_text,
                o.variant,
                o.source_url,
                o.observed_at,
                o.extraction_status,
                o.needs_review,
                o.extraction_note
            FROM price_observations o
            JOIN tracked_products p ON p.id = o.tracked_product_id
            ORDER BY o.observed_at DESC, o.id DESC
            """
        ).fetchall()
        return [dict(r) for r in rows]
