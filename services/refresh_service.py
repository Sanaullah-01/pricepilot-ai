from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from database.db import DEFAULT_DB_PATH, insert_observation, list_tracked_products, utc_now_iso
from services.olostep_client import DEFAULT_MAX_CONCURRENCY, scrape_urls_bounded
from services.product_extractor import extract_product_observation

MAX_URLS_PER_RUN = 10


@dataclass
class RefreshOutcome:
    tracked_product_id: int
    product_label: str
    competitor_name: str
    url: str
    status: str  # "success" | "needs_review" | "failed"
    price: Optional[float] = None
    currency: Optional[str] = None
    message: Optional[str] = None
    credits_consumed: Optional[int] = None


def refresh_tracked_products(
    product_ids: Optional[list[int]] = None,
    max_urls: int = MAX_URLS_PER_RUN,
    max_workers: int = DEFAULT_MAX_CONCURRENCY,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> tuple[list[RefreshOutcome], int]:
    """
    Scrape tracked products with Olostep, extract & validate observations,
    and persist every outcome (success, needs_review, or failed) to SQLite.
    Returns (outcomes, skipped_due_to_limit).
    """
    all_products = list_tracked_products(db_path=db_path)
    if product_ids is not None:
        id_set = set(product_ids)
        targets = [p for p in all_products if p["id"] in id_set]
    else:
        targets = all_products

    skipped = 0
    if len(targets) > max_urls:
        skipped = len(targets) - max_urls
        targets = targets[:max_urls]

    if not targets:
        return [], 0

    urls = [p["product_url"] for p in targets]
    scrape_results = scrape_urls_bounded(urls=urls, max_workers=max_workers)

    outcomes: list[RefreshOutcome] = []
    for prod in targets:
        pid = prod["id"]
        url = prod["product_url"]
        scrape_res = scrape_results.get(url)
        observed_at = utc_now_iso()

        if scrape_res is None or not scrape_res.ok or not scrape_res.markdown_content:
            err = scrape_res.error_message if scrape_res else "No scrape result returned."
            insert_observation(
                tracked_product_id=pid,
                product_name=None,
                price=None,
                currency=None,
                availability=None,
                discount_text=None,
                variant=None,
                source_url=url,
                observed_at=observed_at,
                extraction_status="failed",
                needs_review=True,
                extraction_note=err,
                db_path=db_path,
            )
            outcomes.append(
                RefreshOutcome(
                    tracked_product_id=pid,
                    product_label=prod["product_label"],
                    competitor_name=prod["competitor_name"],
                    url=url,
                    status="failed",
                    message=err,
                    credits_consumed=scrape_res.credits_consumed if scrape_res else None,
                )
            )
            continue

        obs = extract_product_observation(
            source_url=url,
            markdown_content=scrape_res.markdown_content,
            page_title=scrape_res.page_title,
        )
        insert_observation(
            tracked_product_id=pid,
            product_name=obs.product_name,
            price=obs.price,
            currency=obs.currency,
            availability=obs.availability,
            discount_text=obs.discount_text,
            variant=obs.variant,
            source_url=obs.source_url,
            observed_at=obs.observed_at.isoformat(),
            extraction_status=obs.extraction_status,
            needs_review=obs.needs_review,
            extraction_note=obs.extraction_note,
            db_path=db_path,
        )
        outcomes.append(
            RefreshOutcome(
                tracked_product_id=pid,
                product_label=prod["product_label"],
                competitor_name=prod["competitor_name"],
                url=url,
                status=obs.extraction_status,
                price=obs.price,
                currency=obs.currency,
                message=obs.extraction_note or "Extracted successfully",
                credits_consumed=scrape_res.credits_consumed,
            )
        )

    return outcomes, skipped
