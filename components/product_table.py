from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st


def _format_price(value: Any, currency: Any) -> str:
    if value is None:
        return "—"
    curr = f"{currency} " if currency else ""
    return f"{curr}{float(value):,.2f}"


def _format_change(amount: Any, percent: Any, currency: Any) -> str:
    if amount is None:
        return "—"
    curr = f"{currency} " if currency else ""
    pct_str = f" ({percent:+.2f}%)" if percent is not None else ""
    return f"{curr}{float(amount):+,.2f}{pct_str}"


def render_product_table(rows: list[dict[str, Any]]) -> None:
    if not rows:
        st.info(
            "No tracked products yet. Add 3–5 public competitor product URLs in the "
            "**Add Tracked Product** form or under **Tracked Products**."
        )
        return

    display_rows = []
    for r in rows:
        display_rows.append(
            {
                "Product": r["product_label"],
                "Competitor": r["competitor_name"],
                "Current price": _format_price(r["current_price"], r["currency"]),
                "Currency": r["currency"] or "—",
                "Availability": r["availability"] or "—",
                "Previous price": _format_price(r["previous_price"], r["currency"]),
                "Change": _format_change(r["change_amount"], r["change_percent"], r["currency"]),
                "Price status": r["price_status"],
                "Last checked (UTC)": r["last_checked"] or "Never",
                "Extraction status": r["extraction_status"],
            }
        )

    df_display = pd.DataFrame(display_rows)
    st.dataframe(df_display, use_container_width=True, hide_index=True)

    df_export = pd.DataFrame(rows)
    csv_bytes = df_export.to_csv(index=False).encode("utf-8")
    st.download_button(
        label="Export current comparison (CSV)",
        data=csv_bytes,
        file_name="pricepilot_current_comparison.csv",
        mime="text/csv",
    )
