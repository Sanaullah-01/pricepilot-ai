# PricePilot AI --- Google Antigravity Build Blueprint

**Competitor Price Intelligence Agent \| Streamlit + Python + Olostep**

## Mission

Build a working local Streamlit application that tracks competitor
product prices from user-provided public product URLs. Olostep is the
web-data infrastructure: it fetches live product-page content and
optionally monitors pages for recurring changes. Python validates and
normalizes extracted prices, SQLite stores dated observations, and
Streamlit + Plotly displays comparisons and historical movements.

**Primary objective:** deliver a credible end-to-end demo quickly. Build
a small working application, not a production SaaS platform.

## 1. Product definition

**Name:** PricePilot AI\
**Tagline:** Track competitors. Detect price changes. Make smarter
pricing decisions.

A user adds product URLs from competitor stores, assigns each URL a
competitor and product label, then clicks **Refresh prices**. The
application scrapes the URLs through Olostep, extracts product details,
validates the values, saves a timestamped observation and compares it
with the previous observation.

### Demo scenario

Use 3--5 publicly accessible product pages from 2--3 competing stores.
Prefer a single product category and comparable products/variants. Do
not assume the example URLs or prices are valid; the developer must test
the actual pages.

### Core user journey

1.  Add a competitor name, product name/label and public product URL.
2.  Click **Refresh prices**.
3.  The backend calls Olostep Scrape for each URL.
4.  Extract product name, current price, currency, availability,
    discount and variant where available.
5.  Validate the extraction and show missing/uncertain fields honestly.
6.  Save each successful observation to SQLite with a UTC timestamp.
7.  Compare the new observation to the previous observation for that
    same tracked URL.
8.  Display the current comparison table, price-change badges, history
    chart and a concise summary.
9.  Allow CSV export.

## 2. Scope and priorities

### P0 --- Must work for the hackathon

-   Streamlit app with clean dashboard.
-   Add, view and remove tracked product URLs.
-   Server-side Olostep Scrape integration using the real API key.
-   Structured product extraction.
-   Data validation and currency preservation.
-   SQLite storage of historical observations.
-   Price change calculation against the previous successful
    observation.
-   Current competitor comparison table.
-   Product price history chart.
-   Manual **Refresh prices** action.
-   Per-URL success/failure reporting; one failed URL must not stop the
    run.
-   CSV export.
-   `.env.example`, `requirements.txt`, README and setup instructions.

### P1 --- If P0 is stable

-   Olostep Monitor API integration for scheduled checks and change
    alerts.
-   Batch API for larger URL sets.
-   Product categories, filters and search.
-   AI-written market summary using an LLM provider already available to
    the team.

### P2 --- Not for the first demo

-   User accounts, billing, teams, multi-tenant SaaS.
-   Email sending, Slack integration, hosted deployment.
-   Browser automation or custom scraping infrastructure.
-   Complex price prediction, recommendations or automatic repricing.

**Do not build P1/P2 before a real scrape-to-database-to-dashboard cycle
works.**

## 3. Olostep integration --- source of truth

Use the official Olostep documentation as the authority for current
request and response schemas: - API overview:
https://www.olostep.com/api-endpoints - Scrape endpoint:
https://www.olostep.com/api-endpoints/scrapes - Monitor endpoint:
https://www.olostep.com/api-endpoints/monitors - Batch endpoint:
https://www.olostep.com/api-endpoints/batches - Official docs:
https://docs.olostep.com/

### P0: Scrape API

For known product URLs, use:

-   Method: `POST`
-   Endpoint: `https://api.olostep.com/v1/scrapes`
-   Authentication: `Authorization: Bearer <OLOSTEP_API_KEY>`
-   Content type: `application/json`
-   Required request fields documented by Olostep: `url_to_scrape` and
    `formats`.
-   Start with `formats: ["markdown"]`; inspect the real response and
    use the returned `markdown_content`.
-   Olostep also supports other output formats and structured extraction
    options. Do not add optional fields until verified against current
    docs.

Example basic request:

``` python
import os
import requests

API_BASE = "https://api.olostep.com/v1"

def scrape_url(url: str) -> dict:
    api_key = os.getenv("OLOSTEP_API_KEY")
    if not api_key:
        raise RuntimeError("OLOSTEP_API_KEY is missing.")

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
        timeout=90,
    )
    response.raise_for_status()
    return response.json()
```

The response must be inspected during implementation. Do not assume
nested response fields without checking the actual returned JSON. Add a
small normalization function that safely extracts `markdown_content` or
the equivalent documented field.

### Product extraction strategy

**Fastest dependable MVP approach:** 1. Ask Olostep for Markdown. 2.
Extract candidate price and product information from the returned
Markdown using a small, testable extraction layer. 3. If an LLM key is
available, optionally ask an LLM to map the Markdown into the strict
JSON schema below. 4. Validate the JSON with Pydantic. 5. If a price is
ambiguous or multiple variants/prices appear, mark it `needs_review`; do
not guess.

If using Olostep's documented `llm_extract` or parser options instead of
a separate LLM, follow the exact current schema in the Scrape API
documentation. Do not invent request properties or parser IDs.

### P1: Monitor API

Olostep documents the Monitor endpoint as a persistent scheduled monitor
that captures snapshots, detects changes and can send alerts. The
published create example uses `POST https://api.olostep.com/v1/monitors`
with a natural-language `query`, a `frequency`, and optional URL /
notification configuration. Verify the current schema and account
availability before coding.

Important: - A monitor may take time to provision and become active. -
Schedules are documented in UTC. - Monitoring is a recurring service and
may consume credits; show this to the user and keep it opt-in. - Do not
make the MVP depend on Monitor. Manual refresh + SQLite history is
enough for the demo. - Do not promise scheduled monitoring while the
local app or user's machine is off. Olostep-hosted monitors may continue
independently if the account supports them.

### P1: Batch API

Use Batch only when there are enough URLs to justify asynchronous job
handling. For 3--10 URLs, individual parallel Scrape calls are simpler
and easier to debug. If Batch is implemented, follow the current submit
→ poll → list items → retrieve workflow documented by Olostep.

## 4. Technology stack

-   Python 3.11 or newer (use the version already installed if
    compatible).
-   Streamlit --- UI and local application server.
-   requests --- Olostep REST API calls.
-   python-dotenv --- local environment variables.
-   SQLite --- local historical data.
-   pandas --- tables and CSV.
-   Plotly --- interactive charts.
-   Pydantic --- validate extracted product data.
-   Optional LLM SDK only if a valid provider key is available.

Keep the project lightweight. Do not add LangChain, vector databases,
Redis, Docker, FastAPI or a separate frontend unless a real requirement
emerges.

## 5. Suggested project structure

``` text
pricepilot-ai/
├── app.py
├── requirements.txt
├── .env
├── .env.example
├── README.md
├── services/
│   ├── olostep_client.py
│   ├── product_extractor.py
│   └── price_comparator.py
├── database/
│   ├── db.py
│   └── schema.sql
├── components/
│   ├── sidebar.py
│   ├── metrics.py
│   ├── product_table.py
│   └── price_chart.py
└── data/
    └── pricepilot.db
```

Create only what is useful. A simple implementation is preferable to
unnecessary abstraction.

## 6. Data model

Use Pydantic for validation.

### Extracted product observation

``` python
from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime

class ProductObservation(BaseModel):
    product_name: Optional[str] = None
    price: Optional[float] = None
    currency: Optional[str] = None
    availability: Optional[str] = None
    discount_text: Optional[str] = None
    variant: Optional[str] = None
    source_url: str
    observed_at: datetime
    extraction_status: str = "success"
    needs_review: bool = False
    extraction_note: Optional[str] = None
```

Rules: - `price` must be a positive number when present. - Preserve the
currency code/symbol as extracted; never convert currencies silently. -
Do not compare prices across different currencies without an explicit
conversion step and timestamped FX rate. - Do not confuse list price,
sale price, installment amount, unit price, shipping charge or monthly
payment. - If the page has multiple sizes, colors or storage variants,
record the selected variant or mark it ambiguous. - If a page does not
reveal a price, store `price = None`, not zero. - Save the source URL
and observation timestamp for every record. - Save scrape errors
separately from valid observations.

### SQLite schema

``` sql
CREATE TABLE IF NOT EXISTS tracked_products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    competitor_name TEXT NOT NULL,
    product_label TEXT NOT NULL,
    product_url TEXT NOT NULL UNIQUE,
    category TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS price_observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tracked_product_id INTEGER NOT NULL,
    product_name TEXT,
    price REAL,
    currency TEXT,
    availability TEXT,
    discount_text TEXT,
    variant TEXT,
    source_url TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    extraction_status TEXT NOT NULL,
    needs_review INTEGER NOT NULL DEFAULT 0,
    extraction_note TEXT,
    FOREIGN KEY (tracked_product_id) REFERENCES tracked_products(id)
);

CREATE INDEX IF NOT EXISTS idx_observations_product_time
ON price_observations(tracked_product_id, observed_at);
```

Enable SQLite foreign keys on each connection. Use parameterized SQL,
not string interpolation.

## 7. Price comparison rules

Compare the latest successful, non-null price with the previous
successful, non-null observation for the same tracked product.

``` python
def compare_prices(previous: float | None, current: float | None):
    if previous is None or current is None:
        return {
            "change_amount": None,
            "change_percent": None,
            "status": "Insufficient data",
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
```

Never compare: - Different currencies. - Different variants or pack
sizes. - A current price against an old price for a different product. -
A missing price against zero. - A sale price against a previous regular
price without labeling the distinction.

For the MVP, compare each tracked URL with its own history. A
cross-store product comparison should only be shown when the
products/variants and currencies are reasonably comparable. Label
uncertain matches.

## 8. Streamlit UI blueprint

Build a compact, polished, desktop-first dashboard.

### Sidebar

-   PricePilot AI logo / title.
-   Dashboard.
-   Tracked Products.
-   Price History.
-   Settings / API status (minimal).

### Dashboard header

-   Heading: `Competitor Price Intelligence`
-   Subtitle: `Track product prices and discover competitor movements.`
-   Button: `Refresh prices`

### KPI cards

-   Products tracked.
-   Successful checks in latest run.
-   Price decreases.
-   Price increases.
-   Extraction failures / needs review.

Counts must come from SQLite, not hardcoded demo values.

### Add product form

Fields: - Competitor name. - Product label. - Product URL. - Category
(optional).

Validate that the URL is HTTP(S), reject duplicate URLs, and display a
helpful error.

### Current price table

Columns: - Product. - Competitor. - Current price. - Currency. -
Availability. - Previous price. - Change amount / percentage. - Last
checked. - Extraction status.

Use clear status labels: - Price decreased. - Price increased. - No
change. - Needs review. - Extraction failed.

### Product detail / history

-   Product URL link.
-   Latest extracted fields.
-   Historical price chart.
-   Observation timestamps.
-   Extraction notes and errors.

### AI / market insight panel

For the first version, generate a deterministic summary from database
facts. If an LLM provider is configured, optionally rewrite that summary
in natural language. Never let the model invent values or claim that an
unobserved competitor changed its price.

### Export

Add a CSV download button for current observations and a separate option
for historical observations.

## 9. Rapid implementation phases

### Phase 1 --- Scaffold (15--30 minutes)

-   Inspect existing workspace.
-   Create the Streamlit app.
-   Create requirements and environment example.
-   Build sidebar, KPI layout, add-product form and empty table.
-   Create SQLite database and tables.

**Exit check:** app starts and can add/list/delete tracked product URLs.

### Phase 2 --- Real Olostep integration (30--60 minutes)

-   Read current Olostep Scrape docs.
-   Implement server-side Python request.
-   Test one known public product URL.
-   Inspect the actual JSON response.
-   Normalize Markdown content.
-   Show a useful error if key, credits, site or API fails.

**Exit check:** clicking refresh makes a real Olostep request and
displays returned page content or extracted product fields.

### Phase 3 --- Price extraction (30--60 minutes)

-   Implement extraction and Pydantic validation.
-   Handle missing price, currency, multiple variants and ambiguous
    prices.
-   Test 3--5 real product pages.
-   Add per-product success and failure reporting.

**Exit check:** at least three real pages produce valid, reviewable
observations, where the pages expose prices.

### Phase 4 --- History and comparison (30--45 minutes)

-   Save each successful observation.
-   Compare latest and previous observations for the same URL.
-   Build current price table and Plotly history chart.
-   Add CSV export.

**Exit check:** refreshing a URL twice creates two dated observations
and the dashboard calculates the change.

### Phase 5 --- Demo polish (20--40 minutes)

-   Improve spacing, labels, empty states and loading feedback.
-   Add a clear Olostep attribution / powered-by note.
-   Test bad URL, missing key, API failure, no price and duplicate URL.
-   Write README and record demo.

**Exit check:** a judge can understand and operate the app without
developer explanation.

### Phase 6 --- Optional Monitor integration

Only after the manual refresh workflow is reliable: - Add a button to
create an Olostep Monitor for a tracked product URL. - Let the user
choose a documented supported frequency. - Show monitor ID and
provisioning/active status. - Add list/pause/delete actions only if
verified and time permits. - Explain that monitor billing/credits and
schedules are controlled by Olostep.

## 10. Environment variables

`.env.example`:

``` bash
OLOSTEP_API_KEY=
# Optional; only if a separate LLM provider is used:
LLM_API_KEY=
```

Create `.env` locally and never commit it. Add `.env`, SQLite database
files and Python cache directories to `.gitignore`.

Never place secrets in Streamlit UI, logs, screenshots or GitHub. Use
`st.secrets` only if the app is later deployed with Streamlit secrets.

## 11. Error handling and reliability

Handle: - Missing API key. - 401 / 403 authentication errors. - 429 rate
limit. - Credit exhaustion / billing error. - Timeout / network error. -
4xx / 5xx response. - Non-JSON response. - Unexpected Olostep response
schema. - Scrape success but no price found. - Multiple possible
prices. - Different currencies / variants. - One URL failing while
others succeed.

Use bounded concurrency (e.g. 3 simultaneous scrapes initially), request
timeouts and clear per-URL outcomes. Do not retry payment or
authorization failures repeatedly. Do not silently insert fake values.

## 12. Testing checklist

-   [ ] App starts with `streamlit run app.py`.
-   [ ] Missing API key is clearly reported.
-   [ ] Valid URL can be added.
-   [ ] Duplicate URL is rejected.
-   [ ] Invalid URL is rejected.
-   [ ] Olostep Scrape is called from Python.
-   [ ] Actual response is inspected and normalized.
-   [ ] At least three real product pages are tested.
-   [ ] Missing price is handled without assigning zero.
-   [ ] Currency is preserved.
-   [ ] Each successful refresh is saved with timestamp.
-   [ ] Second refresh calculates change against first.
-   [ ] Different variants are not silently compared.
-   [ ] One failed URL does not stop other URLs.
-   [ ] Chart uses database history.
-   [ ] CSV export works.
-   [ ] API key and `.env` are not committed.
-   [ ] README contains setup and Olostep integration details.

## 13. README for hackathon

Include: 1. Product description and problem. 2. Screenshots / demo
video. 3. Architecture. 4. How Olostep is used. 5. Exact Olostep
endpoints actually integrated. 6. Setup instructions. 7. Environment
variables. 8. Run command. 9. Known limitations. 10. Credit-conscious
usage and data validation rules.

Be honest about which features are implemented. Do not claim scheduled
monitoring if only manual scraping is implemented.

------------------------------------------------------------------------

# 14. Google Antigravity --- Master Build Prompt

Paste this prompt into Antigravity after adding this file as
`PRICEPILOT_BLUEPRINT.md` to the project root.

``` text
You are a senior Python engineer and product-minded hackathon builder.
Read PRICEPILOT_BLUEPRINT.md completely before making changes.

MISSION
Build PricePilot AI, a local competitor price intelligence application using
Streamlit, Python, SQLite, Plotly and the Olostep API.

The goal is a working end-to-end MVP as quickly as possible.

NON-NEGOTIABLE RULES
1. Inspect the existing workspace before changing it. Preserve useful code.
2. Follow the P0 scope in the blueprint. Do not overengineer.
3. Streamlit is both the UI and local application layer. Do not create a
   separate React frontend, FastAPI server or Node backend.
4. Use Olostep Scrape for real product-page retrieval.
5. Verify current official Olostep documentation and exact response fields
   before coding. The basic documented Scrape request uses url_to_scrape
   and formats. Do not guess optional fields.
6. Keep OLOSTEP_API_KEY in .env and load it with python-dotenv. Never expose
   the key in the UI, logs, screenshots or Git.
7. Start with Markdown output from Olostep. Inspect the actual response and
   implement a robust extraction/normalization layer.
8. Use Pydantic to validate extracted product observations.
9. Never invent a product price, currency, discount, availability or variant.
   A missing or ambiguous price must be shown as missing / needs review.
10. Store every successful observation in SQLite with a timestamp.
11. Compare each URL against its own previous successful observation.
12. Do not compare unlike variants, pack sizes or currencies as if equivalent.
13. One URL failure must not crash the entire refresh run.
14. Use a small bounded number of URLs and modest concurrency to conserve
    the user's Olostep free credits.
15. Do not add login, billing, deployment, CRM, email sending, or complex
    scheduled jobs to the first version.
16. No fake live data. If sample data is used for layout testing, label it
    clearly and remove it from the live workflow.
17. Do not make the Monitor API a dependency for the initial MVP. Add it only
    after manual scraping, history and comparison work.
18. Keep the UI polished, compact and intuitive. Every visible button must
    perform its stated action.
19. Run the app and test the complete workflow. Fix errors before reporting
    completion.

EXECUTION
A. Inspect the workspace and report the Python version, files and blockers.
B. Create a concise implementation checklist.
C. Build the Streamlit shell and SQLite schema.
D. Implement one real Olostep Scrape request and inspect its actual response.
E. Implement product extraction and validation.
F. Implement bounded multi-URL refresh with per-URL errors.
G. Save observations and implement price comparison.
H. Build the dashboard, history chart and CSV export.
I. Test the full workflow with real public product pages if URLs are supplied.
   If no URLs are supplied, create the URL input workflow and explain how
   I can add test URLs; do not invent successful results.
J. Write README, .env.example and .gitignore.
K. Run a final smoke test.

START NOW. Do not stop after writing a plan. Implement in small, verifiable
steps. If the Olostep API key is missing, finish the app structure and tell
me exactly where to add it. Do not simulate a successful API call.

At completion report:
- Features actually implemented
- Exact Olostep endpoint(s) integrated
- Files created or changed
- Environment variables required
- Install and run commands
- Test results
- Known limitations
- Best next enhancement
```

------------------------------------------------------------------------

## 15. Local setup commands

Antigravity should create the files, but the expected setup is:

``` bash
# Create and enter project directory
mkdir pricepilot-ai
cd pricepilot-ai

# Create virtual environment
python -m venv .venv

# Windows PowerShell
.venv\Scripts\Activate.ps1

# Install dependencies
pip install streamlit requests python-dotenv pandas plotly pydantic

# Start the application
streamlit run app.py
```

Put your key in `.env`:

``` bash
OLOSTEP_API_KEY=your_actual_key_here
```

## 16. Final product acceptance criteria

The project is ready for the hackathon demo when:

-   A user can add at least three real competitor product URLs.
-   Refresh invokes Olostep Scrape for those URLs.
-   Product names and prices are extracted where actually available.
-   The app stores dated observations in SQLite.
-   A second refresh shows price movement when a price has changed.
-   A chart visualizes stored history.
-   Failed or ambiguous extractions are clearly identified.
-   CSV export works.
-   The README explains the real Olostep integration.

**The winning demo is not a dashboard with lots of buttons. It is a live
demonstration of three competitor product pages being researched,
compared, and tracked with reliable evidence.**
