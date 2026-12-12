from __future__ import annotations

import streamlit as st


def render_kpis(kpis: dict[str, int]) -> None:
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Products tracked", kpis["products_tracked"])
    c2.metric("Successful checks", kpis["successful_checks"])
    c3.metric("Price decreases", kpis["price_decreases"])
    c4.metric("Price increases", kpis["price_increases"])
    c5.metric("Needs review / failed", kpis["issues_count"])
