from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from database.db import (
    DEFAULT_DB_PATH,
    get_latest_observation_any_status,
    get_latest_two_successful_observations,
    list_tracked_products,
)


def compare_prices(
    previous: Optional[float],
    current: Optional[float],
    previous_currency: Optional[str] = None,
    current_currency: Optional[str] = None,
    previous_variant: Optional[str] = None,
    current_variant: Optional[str] = None,
) -> dict[str, Any]:
    if previous is None or current is None:
        return {
            "change_amount": None,
            "change_percent": None,
            "status": "Insufficient data",
        }

    if (
        previous_currency
        and current_currency
        and previous_currency.strip().upper() != current_currency.strip().upper()
    ):
        return {
            "change_amount": None,
            "change_percent": None,
            "status": "Currency mismatch",
        }

    if (
        previous_variant
        and current_variant
        and previous_variant.strip().lower() != current_variant.strip().lower()
    ):
        return {
            "change_amount": None,
            "change_percent": None,
            "status": "Variant mismatch",
        }

    change = current - previous
    percent = (change / previous * 100) if previous != 0 else None

    if change < 0:
        status = "Price decreased"
    elif change > 0:
        status = "Price increased"
    else:
        status = "No change"

    return {
        "change_amount": round(change, 2),
        "change_percent": round(percent, 2) if percent is not None else None,
        "status": status,
    }


def build_dashboard_rows(db_path: Path | str = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    products = list_tracked_products(db_path=db_path)
    rows: list[dict[str, Any]] = []

    for prod in products:
        pid = prod["id"]
        latest_any = get_latest_observation_any_status(pid, db_path=db_path)
        latest_valid, previous_valid = get_latest_two_successful_observations(pid, db_path=db_path)

        if latest_any is None:
            rows.append(
                {
                    "tracked_product_id": pid,
                    "product_label": prod["product_label"],
                    "competitor_name": prod["competitor_name"],
                    "category": prod["category"],
                    "product_url": prod["product_url"],
                    "extracted_name": None,
                    "current_price": None,
                    "currency": None,
                    "availability": None,
                    "discount_text": None,
                    "variant": None,
                    "previous_price": None,
                    "change_amount": None,
                    "change_percent": None,
                    "price_status": "Not checked yet",
                    "last_checked": None,
                    "extraction_status": "Pending",
                    "extraction_note": None,
                }
            )
            continue

        obs_status = latest_any["extraction_status"]
        if obs_status == "failed":
            display_status = "Extraction failed"
        elif obs_status == "needs_review" or latest_any["needs_review"]:
            display_status = "Needs review"
        else:
            display_status = "Success"

        if obs_status == "success" and latest_valid is not None:
            comp = compare_prices(
                previous=previous_valid["price"] if previous_valid else None,
                current=latest_valid["price"],
                previous_currency=previous_valid["currency"] if previous_valid else None,
                current_currency=latest_valid["currency"],
                previous_variant=previous_valid["variant"] if previous_valid else None,
                current_variant=latest_valid["variant"],
            )
            price_status = comp["status"]
            change_amount = comp["change_amount"]
            change_percent = comp["change_percent"]
            prev_price = previous_valid["price"] if previous_valid else None
            curr_price = latest_valid["price"]
            currency = latest_valid["currency"]
        else:
            price_status = display_status
            change_amount = None
            change_percent = None
            prev_price = latest_valid["price"] if latest_valid else None
            curr_price = None
            currency = latest_any["currency"]

        rows.append(
            {
                "tracked_product_id": pid,
                "product_label": prod["product_label"],
                "competitor_name": prod["competitor_name"],
                "category": prod["category"],
                "product_url": prod["product_url"],
                "extracted_name": latest_any["product_name"],
                "current_price": curr_price,
                "currency": currency,
                "availability": latest_any["availability"],
                "discount_text": latest_any["discount_text"],
                "variant": latest_any["variant"],
                "previous_price": prev_price,
                "change_amount": change_amount,
                "change_percent": change_percent,
                "price_status": price_status,
                "last_checked": latest_any["observed_at"],
                "extraction_status": display_status,
                "extraction_note": latest_any["extraction_note"],
            }
        )

    return rows


def compute_kpis(rows: list[dict[str, Any]]) -> dict[str, int]:
    total = len(rows)
    successful = sum(1 for r in rows if r["extraction_status"] == "Success")
    decreases = sum(1 for r in rows if r["price_status"] == "Price decreased")
    increases = sum(1 for r in rows if r["price_status"] == "Price increased")
    issues = sum(
        1 for r in rows if r["extraction_status"] in ("Needs review", "Extraction failed")
    )
    return {
        "products_tracked": total,
        "successful_checks": successful,
        "price_decreases": decreases,
        "price_increases": increases,
        "issues_count": issues,
    }


def build_market_summary(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "No products are currently tracked. Add 3-5 competitor product URLs to begin tracking."

    kpis = compute_kpis(rows)
    checked = sum(1 for r in rows if r["last_checked"] is not None)
    if checked == 0:
        return (
            f"Tracking {kpis['products_tracked']} product(s), none checked yet. "
            "Click **Refresh prices** to run your first live Olostep scrape."
        )

    parts = [
        f"Tracking **{kpis['products_tracked']}** product(s): "
        f"**{kpis['successful_checks']}** with valid latest prices, "
        f"**{kpis['price_decreases']}** price decrease(s), "
        f"**{kpis['price_increases']}** price increase(s), and "
        f"**{kpis['issues_count']}** needing review or failed."
    ]

    movers = [
        r
        for r in rows
        if r["price_status"] in ("Price decreased", "Price increased")
        and r["change_amount"] is not None
    ]
    if movers:
        mover_notes = []
        for m in movers[:5]:
            curr = m["currency"] or ""
            pct = f" ({m['change_percent']:+.2f}%)" if m["change_percent"] is not None else ""
            mover_notes.append(
                f"{m['product_label']} at {m['competitor_name']}: "
                f"{m['price_status']} by {curr} {abs(m['change_amount']):.2f}{pct}"
            )
        parts.append("Notable movements: " + "; ".join(mover_notes) + ".")

    return " ".join(parts)
