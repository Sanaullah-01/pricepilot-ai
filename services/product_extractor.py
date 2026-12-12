from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class ProductObservation(BaseModel):
    product_name: Optional[str] = None
    price: Optional[float] = None
    currency: Optional[str] = None
    availability: Optional[str] = None
    discount_text: Optional[str] = None
    variant: Optional[str] = None
    source_url: str
    observed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc).replace(microsecond=0))
    extraction_status: str = "success"
    needs_review: bool = False
    extraction_note: Optional[str] = None

    @field_validator("price")
    @classmethod
    def validate_positive_price(cls, value: Optional[float]) -> Optional[float]:
        if value is not None and value <= 0:
            raise ValueError("price must be a positive number when present")
        return round(value, 2) if value is not None else None


_CURRENCY_PREFIX_PATTERN = re.compile(
    r"(?<!\w)(US\$|CA\$|A\$|Rs\.?|PKR|USD|EUR|GBP|CAD|AUD|INR|\$|€|£|₹)\s*(\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)(?!\d)",
    re.IGNORECASE,
)
_CURRENCY_SUFFIX_PATTERN = re.compile(
    r"(?<!\d)(\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)\s*(USD|EUR|GBP|CAD|AUD|INR|PKR)\b",
    re.IGNORECASE,
)

_CURRENCY_NORMALIZATION = {
    "US$": "USD",
    "USD": "USD",
    "CA$": "CAD",
    "CAD": "CAD",
    "A$": "AUD",
    "AUD": "AUD",
    "€": "EUR",
    "EUR": "EUR",
    "£": "GBP",
    "GBP": "GBP",
    "₹": "INR",
    "INR": "INR",
    "RS": "PKR",
    "RS.": "PKR",
    "PKR": "PKR",
    "$": "$",
}

_NON_PRODUCT_PRICE_HINTS = (
    "shipping",
    "delivery",
    "/mo",
    "per month",
    "monthly",
    "installment",
    "apr",
    "payments of",
    "you save",
    "save ",
    "orders over",
    "spend ",
    "free over",
    "per oz",
    "/oz",
    "/lb",
    "/kg",
    "/100g",
    "was ",
    "list price",
    "msrp",
    "compare at",
)

_AVAILABILITY_PATTERNS = [
    (re.compile(r"\b(out of stock|sold out|currently unavailable|unavailable)\b", re.IGNORECASE), "Out of Stock"),
    (re.compile(r"\b(pre-?order)\b", re.IGNORECASE), "Pre-order"),
    (re.compile(r"\b(low stock|only \d+ left)\b", re.IGNORECASE), "Low Stock"),
    (re.compile(r"\b(in stock|available now|available)\b", re.IGNORECASE), "In Stock"),
]

_DISCOUNT_PATTERN = re.compile(
    r"\b(?:save\s+(?:\d+%|\$\d+(?:\.\d{2})?)|\d+%\s+off)(?!\w)",
    re.IGNORECASE,
)

_VARIANT_PATTERN = re.compile(
    r"^\s*(?:[-*]\s*)?(Color|Colour|Size|Capacity|Storage|Style|Edition|Model)\s*:\s*(.+?)\s*$",
    re.IGNORECASE | re.MULTILINE,
)

_STRIKETHROUGH_PATTERN = re.compile(r"~~[^~]+~~")


def _normalize_currency(raw: str) -> str:
    cleaned = raw.strip().upper()
    return _CURRENCY_NORMALIZATION.get(cleaned, raw.strip())


def _extract_product_name(markdown: str, page_title: Optional[str]) -> Optional[str]:
    for line in markdown.splitlines()[:60]:
        stripped = line.strip()
        if stripped.startswith("# "):
            heading = stripped[2:].strip()
            heading = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", heading).strip()
            if 2 <= len(heading) <= 200:
                return heading
    if page_title and page_title.strip():
        return page_title.strip()[:200]
    return None


def _extract_availability(markdown: str) -> Optional[str]:
    snippet = "\n".join(markdown.splitlines()[:200])
    for pattern, label in _AVAILABILITY_PATTERNS:
        if pattern.search(snippet):
            return label
    return None


def _extract_discount_text(markdown: str) -> Optional[str]:
    snippet = "\n".join(markdown.splitlines()[:200])
    match = _DISCOUNT_PATTERN.search(snippet)
    return match.group(0).strip() if match else None


def _extract_variant(markdown: str) -> Optional[str]:
    snippet = "\n".join(markdown.splitlines()[:200])
    matches = _VARIANT_PATTERN.findall(snippet)
    if not matches:
        return None
    parts: list[str] = []
    seen_keys: set[str] = set()
    for key, value in matches:
        k_norm = key.strip().title()
        v_norm = value.strip()
        if k_norm not in seen_keys and 1 <= len(v_norm) <= 60:
            seen_keys.add(k_norm)
            parts.append(f"{k_norm}: {v_norm}")
    return ", ".join(parts[:3]) if parts else None


def _extract_candidate_prices(markdown: str) -> list[tuple[str, float]]:
    candidates: list[tuple[str, float]] = []
    seen: set[tuple[str, float]] = set()

    for raw_line in markdown.splitlines()[:200]:
        line_clean = _STRIKETHROUGH_PATTERN.sub("", raw_line).strip()
        if not line_clean:
            continue
        lowered = line_clean.lower()
        if any(hint in lowered for hint in _NON_PRODUCT_PRICE_HINTS):
            continue

        for curr_raw, num_raw in _CURRENCY_PREFIX_PATTERN.findall(line_clean):
            try:
                amount = round(float(num_raw.replace(",", "")), 2)
            except ValueError:
                continue
            if amount <= 0:
                continue
            currency = _normalize_currency(curr_raw)
            pair = (currency, amount)
            if pair not in seen:
                seen.add(pair)
                candidates.append(pair)

        for num_raw, curr_raw in _CURRENCY_SUFFIX_PATTERN.findall(line_clean):
            try:
                amount = round(float(num_raw.replace(",", "")), 2)
            except ValueError:
                continue
            if amount <= 0:
                continue
            currency = _normalize_currency(curr_raw)
            pair = (currency, amount)
            if pair not in seen:
                seen.add(pair)
                candidates.append(pair)

    return candidates


def extract_product_observation(
    source_url: str,
    markdown_content: str,
    page_title: Optional[str] = None,
    observed_at: Optional[datetime] = None,
) -> ProductObservation:
    obs_time = observed_at or datetime.now(timezone.utc).replace(microsecond=0)
    product_name = _extract_product_name(markdown_content, page_title)
    availability = _extract_availability(markdown_content)
    discount_text = _extract_discount_text(markdown_content)
    variant = _extract_variant(markdown_content)
    candidates = _extract_candidate_prices(markdown_content)

    if len(candidates) == 0:
        return ProductObservation(
            product_name=product_name,
            price=None,
            currency=None,
            availability=availability,
            discount_text=discount_text,
            variant=variant,
            source_url=source_url,
            observed_at=obs_time,
            extraction_status="needs_review",
            needs_review=True,
            extraction_note="No clear product price found in scraped Markdown.",
        )

    if len(candidates) > 1:
        formatted = ", ".join(f"{curr} {amt:.2f}" for curr, amt in candidates[:5])
        return ProductObservation(
            product_name=product_name,
            price=None,
            currency=None,
            availability=availability,
            discount_text=discount_text,
            variant=variant,
            source_url=source_url,
            observed_at=obs_time,
            extraction_status="needs_review",
            needs_review=True,
            extraction_note=f"Ambiguous pricing: multiple candidates found ({formatted}).",
        )

    currency, price = candidates[0]
    return ProductObservation(
        product_name=product_name,
        price=price,
        currency=currency,
        availability=availability,
        discount_text=discount_text,
        variant=variant,
        source_url=source_url,
        observed_at=obs_time,
        extraction_status="success",
        needs_review=False,
        extraction_note=None,
    )
