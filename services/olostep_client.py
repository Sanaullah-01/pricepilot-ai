from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import Any, Optional

import requests
from dotenv import load_dotenv

API_BASE = "https://api.olostep.com/v1"
DEFAULT_TIMEOUT_SECONDS = 90
DEFAULT_MAX_CONCURRENCY = 3


@dataclass
class ScrapeResponse:
    url: str
    ok: bool
    markdown_content: Optional[str] = None
    page_title: Optional[str] = None
    status_code: Optional[int] = None
    scrape_id: Optional[str] = None
    credits_consumed: Optional[int] = None
    error_message: Optional[str] = None


def get_api_key() -> Optional[str]:
    load_dotenv(override=False)
    key = os.getenv("OLOSTEP_API_KEY", "").strip()
    return key if key else None


def has_api_key() -> bool:
    return get_api_key() is not None


def _extract_error_detail(response: requests.Response) -> str:
    try:
        payload = response.json()
        if isinstance(payload, dict):
            for key in ("message", "error", "detail"):
                val = payload.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()
                if isinstance(val, dict) and isinstance(val.get("message"), str):
                    return val["message"].strip()
    except ValueError:
        pass
    text = (response.text or "").strip()
    return text[:200] if text else f"HTTP {response.status_code}"


def _normalize_scrape_payload(url: str, payload: Any, timeout: int) -> ScrapeResponse:
    if not isinstance(payload, dict):
        return ScrapeResponse(
            url=url,
            ok=False,
            error_message="Unexpected Olostep response schema (expected JSON object).",
        )

    result = payload.get("result")
    if not isinstance(result, dict):
        return ScrapeResponse(
            url=url,
            ok=False,
            scrape_id=payload.get("id"),
            error_message="Unexpected Olostep response schema (missing 'result' object).",
        )

    markdown = result.get("markdown_content")
    hosted_url = result.get("markdown_hosted_url")

    if (not isinstance(markdown, str) or not markdown.strip()) and isinstance(hosted_url, str) and hosted_url.strip():
        try:
            hosted_resp = requests.get(hosted_url.strip(), timeout=timeout)
            hosted_resp.raise_for_status()
            markdown = hosted_resp.text
        except requests.RequestException as exc:
            return ScrapeResponse(
                url=url,
                ok=False,
                scrape_id=payload.get("id"),
                error_message=f"Failed to download hosted markdown: {exc}",
            )

    if not isinstance(markdown, str) or not markdown.strip():
        return ScrapeResponse(
            url=url,
            ok=False,
            scrape_id=payload.get("id"),
            error_message="Olostep returned empty markdown_content.",
        )

    page_metadata = result.get("page_metadata")
    page_title: Optional[str] = None
    page_status_code: Optional[int] = None
    if isinstance(page_metadata, dict):
        raw_title = page_metadata.get("title")
        if isinstance(raw_title, str) and raw_title.strip():
            page_title = raw_title.strip()
        raw_status = page_metadata.get("status_code")
        if isinstance(raw_status, int):
            page_status_code = raw_status

    credits_consumed = payload.get("credits_consumed")
    if not isinstance(credits_consumed, int):
        credits_consumed = None

    return ScrapeResponse(
        url=url,
        ok=True,
        markdown_content=markdown,
        page_title=page_title,
        status_code=page_status_code,
        scrape_id=payload.get("id") if isinstance(payload.get("id"), str) else None,
        credits_consumed=credits_consumed,
    )


def scrape_url(url: str, timeout: int = DEFAULT_TIMEOUT_SECONDS) -> ScrapeResponse:
    api_key = get_api_key()
    if not api_key:
        return ScrapeResponse(
            url=url,
            ok=False,
            error_message="OLOSTEP_API_KEY is missing. Add it to your .env file.",
        )

    try:
        response = requests.post(
            f"{API_BASE}/scrapes",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "url_to_scrape": url,
                "formats": ["markdown"],
            },
            timeout=timeout,
        )
    except requests.Timeout:
        return ScrapeResponse(
            url=url,
            ok=False,
            error_message=f"Olostep request timed out after {timeout}s.",
        )
    except requests.RequestException as exc:
        return ScrapeResponse(
            url=url,
            ok=False,
            error_message=f"Network error contacting Olostep: {exc}",
        )

    if response.status_code in (401, 403):
        return ScrapeResponse(
            url=url,
            ok=False,
            status_code=response.status_code,
            error_message="Authentication failed (401/403). Check OLOSTEP_API_KEY in .env.",
        )
    if response.status_code == 402:
        return ScrapeResponse(
            url=url,
            ok=False,
            status_code=402,
            error_message="Olostep credits exhausted or billing required (HTTP 402).",
        )
    if response.status_code == 429:
        return ScrapeResponse(
            url=url,
            ok=False,
            status_code=429,
            error_message="Olostep rate limit reached (HTTP 429). Try again shortly.",
        )
    if response.status_code >= 400:
        detail = _extract_error_detail(response)
        return ScrapeResponse(
            url=url,
            ok=False,
            status_code=response.status_code,
            error_message=f"Olostep error ({response.status_code}): {detail}",
        )

    try:
        payload = response.json()
    except ValueError:
        return ScrapeResponse(
            url=url,
            ok=False,
            status_code=response.status_code,
            error_message="Olostep returned non-JSON response.",
        )

    return _normalize_scrape_payload(url=url, payload=payload, timeout=timeout)


def scrape_urls_bounded(
    urls: list[str],
    max_workers: int = DEFAULT_MAX_CONCURRENCY,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
) -> dict[str, ScrapeResponse]:
    if not urls:
        return {}

    workers = max(1, min(max_workers, len(urls)))
    results: dict[str, ScrapeResponse] = {}

    with ThreadPoolExecutor(max_workers=workers) as executor:
        future_map = {executor.submit(scrape_url, url, timeout): url for url in urls}
        for future in as_completed(future_map):
            url = future_map[future]
            try:
                results[url] = future.result()
            except Exception as exc:  # pragma: no cover - defensive guard
                results[url] = ScrapeResponse(
                    url=url,
                    ok=False,
                    error_message=f"Unexpected worker error: {exc}",
                )

    return results
