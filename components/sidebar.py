from __future__ import annotations

import streamlit as st

from services.olostep_client import has_api_key

NAV_PAGES = [
    "Dashboard",
    "Tracked Products",
    "Price History",
    "Settings / API Status",
]


def render_sidebar() -> str:
    with st.sidebar:
        st.markdown("## PricePilot AI")
        st.caption("Track competitors. Detect price changes. Make smarter pricing decisions.")
        st.divider()

        page = st.radio(
            "Navigation",
            options=NAV_PAGES,
            label_visibility="collapsed",
        )

        st.divider()
        if has_api_key():
            st.success("Olostep API key: Configured")
        else:
            st.error("Olostep API key: Missing (.env)")

        st.caption("Powered by **Olostep Scrape API** (`POST /v1/scrapes`)")

    return page
