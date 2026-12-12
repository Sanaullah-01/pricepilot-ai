from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import requests

from database.db import (
    add_tracked_product,
    delete_tracked_product,
    get_observations_for_product,
    init_db,
    list_tracked_products,
)
from services.olostep_client import ScrapeResponse, scrape_url
from services.price_comparator import build_dashboard_rows, compare_prices, compute_kpis
from services.product_extractor import ProductObservation, extract_product_observation
from services.refresh_service import refresh_tracked_products


@pytest.fixture()
def temp_db(tmp_path: Path) -> Path:
    db_file = tmp_path / "test_pricepilot.db"
    init_db(db_file)
    return db_file


def test_db_crud_and_duplicate_rejection(temp_db: Path) -> None:
    pid = add_tracked_product(
        competitor_name="Store A",
        product_label="Widget Pro",
        product_url="https://example.com/widget-pro",
        category="Electronics",
        db_path=temp_db,
    )
    assert pid > 0

    products = list_tracked_products(db_path=temp_db)
    assert len(products) == 1
    assert products[0]["product_label"] == "Widget Pro"

    with pytest.raises(sqlite3.IntegrityError):
        add_tracked_product(
            competitor_name="Store A",
            product_label="Widget Pro Dup",
            product_url="https://example.com/widget-pro",
            db_path=temp_db,
        )

    assert delete_tracked_product(pid, db_path=temp_db) is True
    assert list_tracked_products(db_path=temp_db) == []


def test_pydantic_positive_price_validation() -> None:
    obs = ProductObservation(
        product_name="Test",
        price=19.995,
        currency="USD",
        source_url="https://example.com/p",
    )
    assert obs.price == 20.0

    with pytest.raises(ValueError):
        ProductObservation(
            product_name="Bad",
            price=0.0,
            currency="USD",
            source_url="https://example.com/p",
        )


def test_extract_single_price_and_metadata() -> None:
    md = """
# Wireless Noise-Canceling Headphones

Color: Matte Black
In Stock
Save 20%
~~$199.99~~
$159.99
Free shipping on orders over $35.00
Or $15.00/mo for 12 months
"""
    obs = extract_product_observation(
        source_url="https://store-a.example/headphones",
        markdown_content=md,
        page_title="Headphones | Store A",
    )
    assert obs.extraction_status == "success"
    assert obs.needs_review is False
    assert obs.product_name == "Wireless Noise-Canceling Headphones"
    assert obs.price == 159.99
    assert obs.currency == "$"
    assert obs.availability == "In Stock"
    assert obs.discount_text == "Save 20%"
    assert obs.variant == "Color: Matte Black"


def test_extract_missing_price_marks_needs_review_never_zero() -> None:
    md = """
# Enterprise Router X1
Contact sales for pricing.
Currently unavailable
"""
    obs = extract_product_observation(
        source_url="https://store-b.example/router",
        markdown_content=md,
    )
    assert obs.price is None
    assert obs.needs_review is True
    assert obs.extraction_status == "needs_review"
    assert obs.availability == "Out of Stock"


def test_extract_ambiguous_prices_marks_needs_review() -> None:
    md = """
# Coffee Grinder
Small: $79.00
Large: $129.00
"""
    obs = extract_product_observation(
        source_url="https://store-c.example/grinder",
        markdown_content=md,
    )
    assert obs.price is None
    assert obs.needs_review is True
    assert obs.extraction_status == "needs_review"
    assert "Ambiguous pricing" in (obs.extraction_note or "")


def test_compare_prices_rules() -> None:
    dec = compare_prices(100.0, 80.0, "USD", "USD", "Black", "Black")
    assert dec == {"change_amount": -20.0, "change_percent": -20.0, "status": "Price decreased"}

    inc = compare_prices(80.0, 100.0, "USD", "USD", "Black", "Black")
    assert inc == {"change_amount": 20.0, "change_percent": 25.0, "status": "Price increased"}

    same = compare_prices(50.0, 50.0, "EUR", "EUR")
    assert same == {"change_amount": 0.0, "change_percent": 0.0, "status": "No change"}

    insuff = compare_prices(None, 50.0)
    assert insuff["status"] == "Insufficient data"

    curr_mismatch = compare_prices(50.0, 50.0, "USD", "EUR")
    assert curr_mismatch["status"] == "Currency mismatch"
    assert curr_mismatch["change_amount"] is None

    var_mismatch = compare_prices(50.0, 60.0, "USD", "USD", "Size: S", "Size: L")
    assert var_mismatch["status"] == "Variant mismatch"
    assert var_mismatch["change_amount"] is None


def test_olostep_client_missing_key_and_normalization(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OLOSTEP_API_KEY", raising=False)
    with patch("services.olostep_client.load_dotenv"):
        res = scrape_url("https://example.com/item")
        assert res.ok is False
        assert "missing" in (res.error_message or "").lower()

    monkeypatch.setenv("OLOSTEP_API_KEY", "test-key-not-real")
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "id": "scrape_123",
        "object": "scrape",
        "credits_consumed": 1,
        "result": {
            "markdown_content": "# Demo Item\n€49.90\nIn Stock",
            "page_metadata": {"status_code": 200, "title": "Demo Item"},
        },
    }
    with patch("services.olostep_client.requests.post", return_value=mock_resp):
        res_ok = scrape_url("https://example.com/item")
        assert res_ok.ok is True
        assert res_ok.scrape_id == "scrape_123"
        assert res_ok.page_title == "Demo Item"
        assert "€49.90" in (res_ok.markdown_content or "")

    with patch("services.olostep_client.requests.post", side_effect=requests.Timeout()):
        res_to = scrape_url("https://example.com/item")
        assert res_to.ok is False
        assert "timed out" in (res_to.error_message or "").lower()


def test_refresh_isolated_per_url_failure_and_second_refresh_comparison(temp_db: Path) -> None:
    pid_ok = add_tracked_product("Store A", "Item A", "https://a.example/item", db_path=temp_db)
    pid_bad = add_tracked_product("Store B", "Item B", "https://b.example/item", db_path=temp_db)

    first_batch = {
        "https://a.example/item": ScrapeResponse(
            url="https://a.example/item",
            ok=True,
            markdown_content="# Item A\n$100.00\nIn Stock",
            page_title="Item A",
        ),
        "https://b.example/item": ScrapeResponse(
            url="https://b.example/item",
            ok=False,
            error_message="Olostep error (502): Bad Gateway",
        ),
    }

    with patch("services.refresh_service.scrape_urls_bounded", return_value=first_batch):
        outcomes, skipped = refresh_tracked_products(db_path=temp_db)
        assert skipped == 0
        assert len(outcomes) == 2

    second_batch = {
        "https://a.example/item": ScrapeResponse(
            url="https://a.example/item",
            ok=True,
            markdown_content="# Item A\n$85.00\nIn Stock",
            page_title="Item A",
        ),
        "https://b.example/item": ScrapeResponse(
            url="https://b.example/item",
            ok=False,
            error_message="Olostep error (502): Bad Gateway",
        ),
    }

    with patch("services.refresh_service.scrape_urls_bounded", return_value=second_batch):
        refresh_tracked_products(db_path=temp_db)

    obs_a = get_observations_for_product(pid_ok, db_path=temp_db)
    assert len(obs_a) == 2
    assert len(get_observations_for_product(pid_bad, db_path=temp_db)) == 2

    rows = build_dashboard_rows(db_path=temp_db)
    row_a = next(r for r in rows if r["tracked_product_id"] == pid_ok)
    row_b = next(r for r in rows if r["tracked_product_id"] == pid_bad)

    assert row_a["current_price"] == 85.0
    assert row_a["previous_price"] == 100.0
    assert row_a["change_amount"] == -15.0
    assert row_a["change_percent"] == -15.0
    assert row_a["price_status"] == "Price decreased"

    assert row_b["extraction_status"] == "Extraction failed"
    kpis = compute_kpis(rows)
    assert kpis["products_tracked"] == 2
    assert kpis["successful_checks"] == 1
    assert kpis["price_decreases"] == 1
    assert kpis["issues_count"] == 1
