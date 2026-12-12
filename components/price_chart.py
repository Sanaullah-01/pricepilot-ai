from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st

from database.db import DEFAULT_DB_PATH, get_all_observations, get_observations_for_product


def render_price_history(
    rows: list[dict[str, Any]],
    db_path: Path | str = DEFAULT_DB_PATH,
) -> None:
    if not rows:
        st.info("Add and refresh tracked products to view historical price charts.")
        return

    options = {
        f"{r['product_label']} — {r['competitor_name']} (ID {r['tracked_product_id']})": r
        for r in rows
    }
    selected_label = st.selectbox("Select product to inspect", options=list(options.keys()))
    selected = options[selected_label]
    pid = selected["tracked_product_id"]

    st.markdown(f"**Source URL:** [{selected['product_url']}]({selected['product_url']})")

    d1, d2, d3, d4 = st.columns(4)
    d1.write(f"**Extracted name:** {selected['extracted_name'] or '—'}")
    d2.write(f"**Variant:** {selected['variant'] or '—'}")
    d3.write(f"**Discount:** {selected['discount_text'] or '—'}")
    d4.write(f"**Availability:** {selected['availability'] or '—'}")

    if selected["extraction_note"]:
        st.caption(f"Latest note: {selected['extraction_note']}")

    observations = get_observations_for_product(pid, db_path=db_path)
    if not observations:
        st.info("No observations recorded yet for this product. Click **Refresh prices** to scrape.")
        return

    df_obs = pd.DataFrame(observations)
    df_valid = df_obs[(df_obs["extraction_status"] == "success") & (df_obs["price"].notna())].copy()

    if not df_valid.empty:
        currencies = df_valid["currency"].dropna().unique().tolist()
        if len(currencies) > 1:
            st.warning(
                f"Multiple currencies observed ({', '.join(currencies)}). "
                "Chart separates series by currency and does not convert values."
            )
            fig = px.line(
                df_valid,
                x="observed_at",
                y="price",
                color="currency",
                markers=True,
                title=f"Price History — {selected['product_label']} ({selected['competitor_name']})",
                labels={"observed_at": "Observed at (UTC)", "price": "Price"},
            )
        else:
            curr_label = currencies[0] if currencies else "Price"
            fig = px.line(
                df_valid,
                x="observed_at",
                y="price",
                markers=True,
                title=f"Price History — {selected['product_label']} ({selected['competitor_name']})",
                labels={"observed_at": "Observed at (UTC)", "price": f"Price ({curr_label})"},
            )
        fig.update_layout(height=360, margin=dict(l=20, r=20, t=45, b=20))
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.warning("No valid numeric price observations recorded yet for this product.")

    with st.expander("Observation log & extraction notes", expanded=False):
        log_cols = [
            "observed_at",
            "extraction_status",
            "price",
            "currency",
            "availability",
            "discount_text",
            "variant",
            "extraction_note",
        ]
        st.dataframe(df_obs[log_cols].iloc[::-1], use_container_width=True, hide_index=True)

    all_obs = get_all_observations(db_path=db_path)
    if all_obs:
        all_csv = pd.DataFrame(all_obs).to_csv(index=False).encode("utf-8")
        st.download_button(
            label="Export all historical observations (CSV)",
            data=all_csv,
            file_name="pricepilot_historical_observations.csv",
            mime="text/csv",
        )
