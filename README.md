# PricePilot AI

**Track competitors. Detect price changes. Make smarter pricing decisions.**

PricePilot AI is a local competitor price intelligence application built with **Streamlit, Python, SQLite, Plotly, Pydantic, and the Olostep Scrape API**. It lets you track public competitor product URLs, scrape live product pages on demand, validate extracted pricing data, store timestamped observations in SQLite, and compare price movements over time.

## Problem & Solution

E-commerce teams and builders need to monitor competitor prices without maintaining fragile browser scrapers or guessing when prices change. PricePilot AI uses Olostep to fetch clean Markdown from public product pages, applies a strict Pydantic-validated extraction layer, and persists every observation locally so changes are backed by dated evidence.

## Architecture

- **UI & Local App Layer (`app.py`, `components/`)**: Streamlit dashboard with KPI metrics, tracked-product management, comparison table, Plotly price history chart, and CSV exports.
- **Olostep Client (`services/olostep_client.py`)**: Calls Olostep Scrape with bounded concurrency (`max_workers=3`) and per-URL error isolation.
- **Extraction & Validation (`services/product_extractor.py`)**: Parses Markdown for product title, price, currency, availability, discount text, and variant, then validates with Pydantic (`ProductObservation`). Missing or ambiguous prices are marked `needs_review` and never replaced with `0`.
- **Comparison Engine (`services/price_comparator.py`)**: Compares each URL's latest valid price against its own previous valid observation, refusing to compare mismatched currencies or variants.
- **Persistence (`database/db.py`, `database/schema.sql`)**: Local SQLite database (`data/pricepilot.db`) with foreign keys enabled.

## Olostep Integration

- **Exact endpoint integrated:** `POST https://api.olostep.com/v1/scrapes`
- **Request payload:** `{"url_to_scrape": "<url>", "formats": ["markdown"]}`
- **Response handling:** Reads `result.markdown_content` (and falls back to `result.markdown_hosted_url` when large payloads are hosted externally) along with `result.page_metadata`.
- **Authentication:** `Authorization: Bearer <OLOSTEP_API_KEY>` loaded server-side from `.env` via `python-dotenv`.

## Setup & Run

```powershell
# 1. Create and activate virtual environment
python -m venv .venv
.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment variables
Copy-Item .env.example .env
# Edit .env and set OLOSTEP_API_KEY=your_actual_key_here

# 4. Run the application
streamlit run app.py
```

## Environment Variables

| Variable | Required | Description |
| --- | --- | --- |
| `OLOSTEP_API_KEY` | Yes (for live scraping) | Your Olostep API key, stored in `.env` and never exposed in the UI or Git. |
| `LLM_API_KEY` | No | Reserved for optional future LLM-assisted extraction/summarization. |

## Credit-Conscious Usage & Data Validation Rules

- **Bounded runs:** Manual refresh is capped at **10 URLs per run** with **3 simultaneous requests** to conserve Olostep credits.
- **No invented data:** Missing prices remain `None` (`Needs review`), never `0`.
- **No silent conversions:** Currencies are preserved as extracted; different currencies or different variants are never compared against each other.
- **Per-URL fault tolerance:** One failed scrape records an `Extraction failed` observation and does not stop other URLs in the run.

## Known Limitations

- **Manual refresh only (P0):** Scheduled Olostep Monitors and Batch API jobs are not yet enabled in this MVP.
- **Heuristic Markdown extraction:** Pages with multiple conflicting prices (e.g., multi-variant selectors or upsells) are flagged as `Needs review` rather than guessed.
- **JavaScript-heavy or bot-protected pages:** Some storefronts may block or omit prices in static Markdown, resulting in `Needs review` or `Extraction failed`.
