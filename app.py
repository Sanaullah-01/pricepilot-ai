from __future__ import annotations

import sqlite3
from urllib.parse import urlparse

import streamlit as st

from components.metrics import render_kpis
from components.price_chart import render_price_history
from components.product_table import render_product_table
from components.sidebar import render_sidebar
from database.db import (
    DEFAULT_DB_PATH,
    add_tracked_product,
    delete_tracked_product,
    init_db,
    list_tracked_products,
)
from services.olostep_client import DEFAULT_MAX_CONCURRENCY, has_api_key
from services.price_comparator import build_dashboard_rows, build_market_summary, compute_kpis
from services.refresh_service import MAX_URLS_PER_RUN, RefreshOutcome, refresh_tracked_products

st.set_page_config(
    page_title="PricePilot AI — Competitor Price Intelligence",
    layout="wide",
)

init_db()


def _is_valid_http_url(url: str) -> bool:
    parsed = urlparse(url.strip())
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def _render_add_product_form(key_prefix: str = "main") -> None:
    with st.form(key=f"add_product_form_{key_prefix}", clear_on_submit=True):
        col1, col2 = st.columns(2)
        competitor_name = col1.text_input("Competitor name *", placeholder="e.g., Store A")
        product_label = col2.text_input("Product label *", placeholder="e.g., Sony WH-1000XM5")
        col3, col4 = st.columns([3, 1])
        product_url = col3.text_input("Public product URL *", placeholder="https://...")
        category = col4.text_input("Category (optional)", placeholder="e.g., Headphones")

        submitted = st.form_submit_button("Add product")
        if submitted:
            if not competitor_name.strip() or not product_label.strip() or not product_url.strip():
                st.error("Competitor name, product label, and product URL are required.")
                return
            if not _is_valid_http_url(product_url):
                st.error("Please enter a valid HTTP or HTTPS URL (starting with http:// or https://).")
                return
            try:
                add_tracked_product(
                    competitor_name=competitor_name,
                    product_label=product_label,
                    product_url=product_url,
                    category=category,
                )
                st.success(f"Added **{product_label.strip()}** ({competitor_name.strip()}).")
                st.rerun()
            except sqlite3.IntegrityError:
                st.error("This product URL is already being tracked.")


def _render_refresh_outcomes(outcomes: list[RefreshOutcome], skipped: int) -> None:
    if not outcomes:
        return
    with st.expander("Latest refresh results", expanded=True):
        if skipped > 0:
            st.warning(
                f"Skipped {skipped} URL(s) to stay within the {MAX_URLS_PER_RUN}-URL per-run limit "
                "and conserve Olostep credits."
            )
        for out in outcomes:
            label = f"**{out.product_label}** ({out.competitor_name})"
            if out.status == "success":
                curr = f"{out.currency} " if out.currency else ""
                price_str = f"{curr}{out.price:,.2f}" if out.price is not None else "—"
                st.success(f"{label}: Extracted {price_str}")
            elif out.status == "needs_review":
                st.warning(f"{label}: Needs review — {out.message}")
            else:
                st.error(f"{label}: Failed — {out.message}")


def _trigger_refresh(product_ids: list[int] | None = None) -> None:
    if not has_api_key():
        st.error(
            "Cannot refresh: `OLOSTEP_API_KEY` is missing. "
            "Add `OLOSTEP_API_KEY=your_key` to `.env` in the project root and restart/rerun."
        )
        return
    with st.spinner("Scraping live product pages via Olostep..."):
        outcomes, skipped = refresh_tracked_products(product_ids=product_ids)
    st.session_state["last_refresh_outcomes"] = outcomes
    st.session_state["last_refresh_skipped"] = skipped
    st.rerun()


def render_dashboard_page() -> None:
    h_col1, h_col2 = st.columns([4, 1])
    with h_col1:
        st.title("Competitor Price Intelligence")
        st.caption("Track product prices and discover competitor movements.")
    with h_col2:
        st.write("")
        if st.button("Refresh prices", type="primary", use_container_width=True):
            _trigger_refresh()

    if "last_refresh_outcomes" in st.session_state:
        _render_refresh_outcomes(
            st.session_state["last_refresh_outcomes"],
            st.session_state.get("last_refresh_skipped", 0),
        )

    rows = build_dashboard_rows()
    kpis = compute_kpis(rows)
    render_kpis(kpis)

    st.info(build_market_summary(rows))

    with st.expander("Add Tracked Product", expanded=len(rows) == 0):
        _render_add_product_form(key_prefix="dashboard")

    st.subheader("Current Price Comparison")
    render_product_table(rows)

    st.divider()
    st.subheader("Product Detail & Price History")
    render_price_history(rows)


def render_tracked_products_page() -> None:
    st.title("Tracked Products")
    st.caption("Add, inspect, refresh, or remove tracked competitor product URLs.")

    st.subheader("Add New Product URL")
    _render_add_product_form(key_prefix="tracked_page")

    st.divider()
    products = list_tracked_products()
    if not products:
        st.info("No tracked products yet.")
        return

    st.subheader(f"Tracked URLs ({len(products)})")
    for prod in products:
        c1, c2, c3 = st.columns([5, 1, 1])
        cat = f" · {prod['category']}" if prod.get("category") else ""
        c1.markdown(
            f"**{prod['product_label']}** ({prod['competitor_name']}{cat})  \n"
            f"[{prod['product_url']}]({prod['product_url']})"
        )
        if c2.button("Refresh", key=f"refresh_{prod['id']}", use_container_width=True):
            _trigger_refresh(product_ids=[prod["id"]])
        if c3.button("Remove", key=f"delete_{prod['id']}", use_container_width=True):
            delete_tracked_product(prod["id"])
            st.rerun()


def render_history_page() -> None:
    st.title("Price History")
    st.caption("Inspect stored SQLite price observations and export historical data.")
    rows = build_dashboard_rows()
    render_price_history(rows)


def render_settings_page() -> None:
    st.title("Settings & API Status")
    st.caption("Local configuration and Olostep integration details.")

    if has_api_key():
        st.success("`OLOSTEP_API_KEY` is loaded from `.env` (value hidden for security).")
    else:
        st.error(
            "`OLOSTEP_API_KEY` is not set. Create a `.env` file in the project root "
            "(copy `.env.example` to `.env`) and set `OLOSTEP_API_KEY=your_actual_key_here`."
        )

    st.markdown(
        f"""
        - **Olostep Endpoint:** `POST https://api.olostep.com/v1/scrapes` (`formats: ["markdown"]`)
        - **Max URLs per refresh run:** `{MAX_URLS_PER_RUN}`
        - **Bounded concurrency:** `{DEFAULT_MAX_CONCURRENCY}` simultaneous requests
        - **SQLite database:** `{DEFAULT_DB_PATH}`
        """
    )


def main() -> None:
    page = render_sidebar()
    if page == "Dashboard":
        render_dashboard_page()
    elif page == "Tracked Products":
        render_tracked_products_page()
    elif page == "Price History":
        render_history_page()
    elif page == "Settings / API Status":
        render_settings_page()


if __name__ == "__main__":
    main()
