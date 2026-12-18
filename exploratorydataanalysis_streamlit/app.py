"""NYC Citywide Payroll Exploratory Data Analysis (EDA) Dashboard.

Interactive Streamlit application exploring 2.19M+ NYC municipal payroll
records across Fiscal Years 2014-2017 using pre-aggregated Parquet tables.
"""

from __future__ import annotations

import json
from pathlib import Path
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

st.set_page_config(
    page_title="NYC Citywide Payroll EDA",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Subtle custom styling for KPI cards and spacing
st.markdown(
    """
    <style>
    .block-container { padding-top: 1.5rem; padding-bottom: 2rem; }
    div[data-testid="stMetric"] {
        background-color: rgba(28, 131, 225, 0.06);
        border: 1px solid rgba(28, 131, 225, 0.18);
        border-radius: 10px;
        padding: 12px 16px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(show_spinner=False)
def load_data() -> tuple[dict, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Load pre-processed Parquet tables and metadata."""
    metadata = json.loads((DATA_DIR / "metadata.json").read_text())
    agency_df = pd.read_parquet(DATA_DIR / "agency_summary.parquet")
    title_df = pd.read_parquet(DATA_DIR / "title_summary.parquet")
    tenure_df = pd.read_parquet(DATA_DIR / "tenure_summary.parquet")
    top_earners_df = pd.read_parquet(DATA_DIR / "top_earners.parquet")
    sample_df = pd.read_parquet(DATA_DIR / "sample_employees.parquet")
    return metadata, agency_df, title_df, tenure_df, top_earners_df, sample_df


def fmt_currency(val: float) -> str:
    """Format large dollar amounts cleanly (e.g. $24.5B, $120.3M, $74.2K)."""
    abs_val = abs(val)
    if abs_val >= 1e9:
        return f"${val / 1e9:,.2f}B"
    if abs_val >= 1e6:
        return f"${val / 1e6:,.2f}M"
    if abs_val >= 1e3:
        return f"${val / 1e3:,.1f}K"
    return f"${val:,.0f}"


def main() -> None:
    if not (DATA_DIR / "agency_summary.parquet").exists():
        st.error(
            "Preprocessed data files not found in `data/`. "
            "Please run `python preprocess.py` first."
        )
        st.stop()

    metadata, agency_df, title_df, tenure_df, top_earners_df, sample_df = load_data()

    # Header
    st.title("📊 NYC Citywide Payroll — Exploratory Data Analysis")
    st.caption(
        f"Exploring **{metadata['total_rows']:,}** municipal payroll records across "
        f"**Fiscal Years {min(metadata['fiscal_years'])}–{max(metadata['fiscal_years'])}** "
        f"({metadata['unique_agencies']} agencies, {metadata['unique_titles']:,} job titles)."
    )

    # Sidebar Filters
    st.sidebar.header("🔎 Global Filters")

    all_years = sorted(agency_df["Fiscal Year"].unique().tolist())
    selected_years = st.sidebar.multiselect(
        "Fiscal Year", options=all_years, default=all_years
    )

    all_boroughs = sorted(agency_df["Work Location Borough"].unique().tolist())
    selected_boroughs = st.sidebar.multiselect(
        "Work Location Borough", options=all_boroughs, default=all_boroughs
    )

    all_pay_bases = sorted(agency_df["Pay Basis"].unique().tolist())
    selected_pay_bases = st.sidebar.multiselect(
        "Pay Basis", options=all_pay_bases, default=all_pay_bases
    )

    all_statuses = sorted(agency_df["Leave Status as of June 30"].unique().tolist())
    selected_statuses = st.sidebar.multiselect(
        "Leave Status (June 30)", options=all_statuses, default=all_statuses
    )

    all_agencies = sorted(agency_df["Agency Name"].unique().tolist())
    selected_agencies = st.sidebar.multiselect(
        "Filter Specific Agencies (optional)",
        options=all_agencies,
        default=[],
        help="Leave empty to include all agencies.",
    )

    if not selected_years or not selected_boroughs or not selected_pay_bases or not selected_statuses:
        st.warning("Please select at least one option in each filter to display data.")
        st.stop()

    # Apply filters to agency_df
    mask = (
        agency_df["Fiscal Year"].isin(selected_years)
        & agency_df["Work Location Borough"].isin(selected_boroughs)
        & agency_df["Pay Basis"].isin(selected_pay_bases)
        & agency_df["Leave Status as of June 30"].isin(selected_statuses)
    )
    if selected_agencies:
        mask &= agency_df["Agency Name"].isin(selected_agencies)

    filtered_ag = agency_df[mask].copy()

    if filtered_ag.empty:
        st.info("No records match the current filter selection.")
        st.stop()

    # Filter sample_df for distribution plots
    sample_mask = (
        sample_df["Fiscal Year"].isin(selected_years)
        & sample_df["Work Location Borough"].isin(selected_boroughs)
        & sample_df["Pay Basis"].isin(selected_pay_bases)
        & sample_df["Leave Status as of June 30"].isin(selected_statuses)
    )
    if selected_agencies:
        sample_mask &= sample_df["Agency Name"].isin(selected_agencies)
    filtered_sample = sample_df[sample_mask]

    # Top-level KPIs
    total_records = int(filtered_ag["employee_count"].sum())
    total_pay = float(filtered_ag["sum_total_pay"].sum())
    total_ot = float(filtered_ag["sum_ot_paid"].sum())
    total_reg = float(filtered_ag["sum_regular_gross"].sum())
    avg_pay = total_pay / total_records if total_records else 0.0
    ot_share = (total_ot / total_pay * 100) if total_pay else 0.0
    active_agencies = filtered_ag["Agency Name"].nunique()

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Payroll Records", f"{total_records:,}")
    k2.metric("Total Compensation", fmt_currency(total_pay))
    k3.metric("Avg Total Pay", fmt_currency(avg_pay))
    k4.metric("Total Overtime Paid", fmt_currency(total_ot), f"{ot_share:.1f}% of total")
    k5.metric("Active Agencies", f"{active_agencies}")

    st.divider()

    # Navigation Tabs
    tab_overview, tab_agency, tab_titles, tab_dist, tab_quality = st.tabs(
        [
            "📈 Overview & Trends",
            "🏛️ Agency & Boroughs",
            "💼 Job Titles & Top Earners",
            "📐 Distributions & Tenure",
            "🧹 Data Quality & Methodology",
        ]
    )

    # ------------------------------------------------------------------
    # TAB 1: Overview & Trends
    # ------------------------------------------------------------------
    with tab_overview:
        yearly = (
            filtered_ag.groupby("Fiscal Year", as_index=False)
            .agg(
                headcount=("employee_count", "sum"),
                regular_gross=("sum_regular_gross", "sum"),
                overtime=("sum_ot_paid", "sum"),
                other_pay=("sum_other_pay", "sum"),
                total_pay=("sum_total_pay", "sum"),
                ot_hours=("sum_ot_hours", "sum"),
            )
            .sort_values("Fiscal Year")
        )
        yearly["avg_pay"] = yearly["total_pay"] / yearly["headcount"]
        yearly["Fiscal Year Str"] = yearly["Fiscal Year"].astype(str)

        c1, c2 = st.columns(2)
        with c1:
            melted_pay = yearly.melt(
                id_vars="Fiscal Year Str",
                value_vars=["regular_gross", "overtime", "other_pay"],
                var_name="Pay Component",
                value_name="Amount ($)",
            )
            melted_pay["Pay Component"] = melted_pay["Pay Component"].map(
                {
                    "regular_gross": "Regular Gross Paid",
                    "overtime": "Total OT Paid",
                    "other_pay": "Total Other Pay",
                }
            )
            fig_stack = px.bar(
                melted_pay,
                x="Fiscal Year Str",
                y="Amount ($)",
                color="Pay Component",
                title="Annual Payroll Composition by Fiscal Year",
                barmode="stack",
                color_discrete_sequence=["#1f77b4", "#ff7f0e", "#2ca02c"],
            )
            fig_stack.update_layout(xaxis_title="Fiscal Year", legend_title="")
            st.plotly_chart(fig_stack, use_container_width=True)

        with c2:
            fig_hc = go.Figure()
            fig_hc.add_trace(
                go.Bar(
                    x=yearly["Fiscal Year Str"],
                    y=yearly["headcount"],
                    name="Payroll Records",
                    marker_color="#4c78a8",
                    yaxis="y",
                )
            )
            fig_hc.add_trace(
                go.Scatter(
                    x=yearly["Fiscal Year Str"],
                    y=yearly["avg_pay"],
                    name="Avg Total Pay ($)",
                    mode="lines+markers",
                    marker=dict(size=9, color="#e45756"),
                    line=dict(width=3, color="#e45756"),
                    yaxis="y2",
                )
            )
            fig_hc.update_layout(
                title="Headcount vs Average Total Compensation",
                xaxis_title="Fiscal Year",
                yaxis=dict(title="Payroll Records"),
                yaxis2=dict(title="Avg Total Pay ($)", overlaying="y", side="right"),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
            )
            st.plotly_chart(fig_hc, use_container_width=True)

        c3, c4 = st.columns(2)
        with c3:
            pay_basis_df = (
                filtered_ag.groupby("Pay Basis", as_index=False)
                .agg(headcount=("employee_count", "sum"), total_pay=("sum_total_pay", "sum"))
                .sort_values("headcount", ascending=True)
            )
            fig_pb = px.bar(
                pay_basis_df,
                x="headcount",
                y="Pay Basis",
                orientation="h",
                color="total_pay",
                title="Payroll Records by Pay Basis",
                color_continuous_scale="Blues",
                labels={"headcount": "Records", "total_pay": "Total Pay ($)"},
            )
            st.plotly_chart(fig_pb, use_container_width=True)

        with c4:
            status_df = (
                filtered_ag.groupby("Leave Status as of June 30", as_index=False)
                .agg(headcount=("employee_count", "sum"))
                .sort_values("headcount", ascending=False)
            )
            fig_st = px.pie(
                status_df,
                names="Leave Status as of June 30",
                values="headcount",
                hole=0.45,
                title="Workforce Share by Leave Status (June 30)",
            )
            st.plotly_chart(fig_st, use_container_width=True)

    # ------------------------------------------------------------------
    # TAB 2: Agency & Boroughs
    # ------------------------------------------------------------------
    with tab_agency:
        col_ctrl1, col_ctrl2 = st.columns([1, 2])
        with col_ctrl1:
            top_n = st.slider("Top N Agencies to Display", min_value=5, max_value=30, value=15)
        with col_ctrl2:
            rank_metric = st.radio(
                "Rank Agencies By",
                options=["Total Compensation", "Overtime Paid", "Headcount", "Avg Total Pay"],
                horizontal=True,
            )

        ag_agg = (
            filtered_ag.groupby("Agency Name", as_index=False)
            .agg(
                headcount=("employee_count", "sum"),
                total_pay=("sum_total_pay", "sum"),
                ot_paid=("sum_ot_paid", "sum"),
                reg_gross=("sum_regular_gross", "sum"),
                ot_hours=("sum_ot_hours", "sum"),
            )
        )
        ag_agg["avg_pay"] = ag_agg["total_pay"] / ag_agg["headcount"]
        ag_agg["ot_pct"] = (ag_agg["ot_paid"] / ag_agg["total_pay"] * 100).fillna(0)

        metric_col_map = {
            "Total Compensation": "total_pay",
            "Overtime Paid": "ot_paid",
            "Headcount": "headcount",
            "Avg Total Pay": "avg_pay",
        }
        sort_col = metric_col_map[rank_metric]
        top_ag = ag_agg.nlargest(top_n, sort_col).sort_values(sort_col, ascending=True)

        fig_ag = px.bar(
            top_ag,
            x=sort_col,
            y="Agency Name",
            orientation="h",
            color="ot_pct",
            color_continuous_scale="YlOrRd",
            title=f"Top {top_n} Agencies by {rank_metric} (colored by OT %)",
            labels={
                sort_col: rank_metric,
                "ot_pct": "OT Share (%)",
                "Agency Name": "",
            },
            height=max(420, top_n * 24),
        )
        st.plotly_chart(fig_ag, use_container_width=True)

        b1, b2 = st.columns(2)
        with b1:
            boro_df = (
                filtered_ag.groupby("Work Location Borough", as_index=False)
                .agg(
                    headcount=("employee_count", "sum"),
                    total_pay=("sum_total_pay", "sum"),
                    ot_paid=("sum_ot_paid", "sum"),
                )
                .sort_values("total_pay", ascending=False)
                .head(10)
            )
            fig_boro = px.bar(
                boro_df,
                x="Work Location Borough",
                y="total_pay",
                color="headcount",
                title="Top 10 Work Locations by Total Compensation",
                labels={"total_pay": "Total Pay ($)", "headcount": "Records"},
                color_continuous_scale="Teal",
            )
            st.plotly_chart(fig_boro, use_container_width=True)

        with b2:
            scatter_ag = ag_agg[ag_agg["headcount"] >= 50].copy()
            fig_ot_sc = px.scatter(
                scatter_ag,
                x="reg_gross",
                y="ot_paid",
                size="headcount",
                color="ot_pct",
                hover_name="Agency Name",
                title="Agency Regular Gross vs Overtime Paid (Agencies ≥ 50 records)",
                labels={
                    "reg_gross": "Regular Gross Paid ($)",
                    "ot_paid": "Total OT Paid ($)",
                    "ot_pct": "OT %",
                },
                color_continuous_scale="OrRd",
            )
            st.plotly_chart(fig_ot_sc, use_container_width=True)

    # ------------------------------------------------------------------
    # TAB 3: Job Titles & Top Earners
    # ------------------------------------------------------------------
    with tab_titles:
        t_mask = title_df["Fiscal Year"].isin(selected_years) & title_df["Pay Basis"].isin(
            selected_pay_bases
        )
        filtered_titles = title_df[t_mask]

        title_agg = (
            filtered_titles.groupby("Title Description", as_index=False)
            .agg(
                headcount=("employee_count", "sum"),
                total_pay=("sum_total_pay", "sum"),
                ot_paid=("sum_ot_paid", "sum"),
                max_pay=("max_total_pay", "max"),
            )
        )
        title_agg["avg_pay"] = title_agg["total_pay"] / title_agg["headcount"]

        tc1, tc2 = st.columns(2)
        with tc1:
            top_titles_hc = title_agg.nlargest(15, "headcount").sort_values(
                "headcount", ascending=True
            )
            fig_thc = px.bar(
                top_titles_hc,
                x="headcount",
                y="Title Description",
                orientation="h",
                color="avg_pay",
                title="Top 15 Job Titles by Headcount",
                labels={"headcount": "Records", "avg_pay": "Avg Pay ($)", "Title Description": ""},
                color_continuous_scale="Blues",
            )
            st.plotly_chart(fig_thc, use_container_width=True)

        with tc2:
            top_titles_pay = title_agg.nlargest(15, "total_pay").sort_values(
                "total_pay", ascending=True
            )
            fig_tpay = px.bar(
                top_titles_pay,
                x="total_pay",
                y="Title Description",
                orientation="h",
                color="ot_paid",
                title="Top 15 Job Titles by Total Payroll Spend",
                labels={"total_pay": "Total Pay ($)", "ot_paid": "OT Paid ($)", "Title Description": ""},
                color_continuous_scale="Purples",
            )
            st.plotly_chart(fig_tpay, use_container_width=True)

        st.subheader("🏆 Top Earners Explorer (Top 250 per Fiscal Year)")
        earner_mask = (
            top_earners_df["Fiscal Year"].isin(selected_years)
            & top_earners_df["Work Location Borough"].isin(selected_boroughs)
            & top_earners_df["Pay Basis"].isin(selected_pay_bases)
        )
        if selected_agencies:
            earner_mask &= top_earners_df["Agency Name"].isin(selected_agencies)

        earners_view = top_earners_df[earner_mask].copy()
        search_q = st.text_input(
            "Search by Employee Name, Agency, or Title",
            placeholder="e.g. POLICE, FIRE, CHANCELLOR, DOE...",
        ).strip().upper()
        if search_q:
            earners_view = earners_view[
                earners_view["Full Name"].str.upper().str.contains(search_q, na=False)
                | earners_view["Agency Name"].str.contains(search_q, na=False)
                | earners_view["Title Description"].str.contains(search_q, na=False)
            ]

        earners_view = earners_view.sort_values("Total Pay", ascending=False).head(200)
        st.dataframe(
            earners_view[
                [
                    "Fiscal Year",
                    "Full Name",
                    "Agency Name",
                    "Title Description",
                    "Work Location Borough",
                    "Base Salary",
                    "Regular Gross Paid",
                    "Total OT Paid",
                    "Total Other Pay",
                    "Total Pay",
                ]
            ],
            use_container_width=True,
            hide_index=True,
        )
        st.download_button(
            label="⬇️ Download Filtered Top Earners (CSV)",
            data=earners_view.to_csv(index=False).encode("utf-8"),
            file_name="nyc_payroll_top_earners.csv",
            mime="text/csv",
        )

    # ------------------------------------------------------------------
    # TAB 4: Distributions & Tenure
    # ------------------------------------------------------------------
    with tab_dist:
        st.caption(
            f"Distribution charts use a stratified sample of **{len(filtered_sample):,}** "
            "records matching your active filters; Tenure uses exact full-dataset aggregates."
        )

        clip_outliers = st.checkbox(
            "Clip top 1% pay outliers for cleaner distribution view", value=True
        )

        if not filtered_sample.empty:
            plot_samp = filtered_sample.copy()
            if clip_outliers:
                p99 = plot_samp["Total Pay"].quantile(0.99)
                plot_samp = plot_samp[plot_samp["Total Pay"].between(0, p99)]

            d1, d2 = st.columns(2)
            with d1:
                fig_hist = px.histogram(
                    plot_samp,
                    x="Total Pay",
                    nbins=50,
                    color="Fiscal Year",
                    barmode="overlay",
                    opacity=0.65,
                    title="Total Compensation Distribution",
                    labels={"Total Pay": "Total Pay ($)"},
                )
                st.plotly_chart(fig_hist, use_container_width=True)

            with d2:
                fig_box = px.box(
                    plot_samp,
                    x="Pay Basis",
                    y="Total Pay",
                    color="Pay Basis",
                    title="Total Pay Distribution by Pay Basis",
                    labels={"Total Pay": "Total Pay ($)"},
                )
                fig_box.update_layout(showlegend=False)
                st.plotly_chart(fig_box, use_container_width=True)

            # OT Hours vs OT Paid scatter
            ot_samp = plot_samp[plot_samp["OT Hours"] > 0].head(5000)
            if not ot_samp.empty:
                fig_ot_hrs = px.scatter(
                    ot_samp,
                    x="OT Hours",
                    y="Total OT Paid",
                    color="Pay Basis",
                    opacity=0.55,
                    title="Overtime Hours vs Total Overtime Paid (Sample)",
                    labels={"OT Hours": "Overtime Hours", "Total OT Paid": "Total OT Paid ($)"},
                )
                st.plotly_chart(fig_ot_hrs, use_container_width=True)

        # Tenure Summary (exact)
        ten_filtered = tenure_df[tenure_df["Fiscal Year"].isin(selected_years)]
        ten_agg = (
            ten_filtered.groupby("Tenure Bucket", as_index=False)
            .agg(
                headcount=("employee_count", "sum"),
                total_pay=("sum_total_pay", "sum"),
                ot_paid=("sum_ot_paid", "sum"),
            )
        )
        ten_agg["avg_pay"] = ten_agg["total_pay"] / ten_agg["headcount"]
        bucket_order = ["0-1 yrs", "2-5 yrs", "6-10 yrs", "11-20 yrs", "21-30 yrs", "30+ yrs", "Unknown"]
        ten_agg["Tenure Bucket"] = pd.Categorical(
            ten_agg["Tenure Bucket"], categories=bucket_order, ordered=True
        )
        ten_agg = ten_agg.sort_values("Tenure Bucket")

        t1, t2 = st.columns(2)
        with t1:
            fig_ten_hc = px.bar(
                ten_agg,
                x="Tenure Bucket",
                y="headcount",
                color="avg_pay",
                title="Workforce Headcount by Tenure Bucket",
                labels={"headcount": "Records", "avg_pay": "Avg Pay ($)"},
                color_continuous_scale="Viridis",
            )
            st.plotly_chart(fig_ten_hc, use_container_width=True)

        with t2:
            fig_ten_pay = px.line(
                ten_agg[ten_agg["Tenure Bucket"] != "Unknown"],
                x="Tenure Bucket",
                y="avg_pay",
                markers=True,
                title="Average Total Compensation by Employee Tenure",
                labels={"avg_pay": "Avg Total Pay ($)"},
            )
            st.plotly_chart(fig_ten_pay, use_container_width=True)

    # ------------------------------------------------------------------
    # TAB 5: Data Quality & Methodology
    # ------------------------------------------------------------------
    with tab_quality:
        st.subheader("Raw Dataset Audit & Cleaning Pipeline")
        st.markdown(
            """
            - **Source**: NYC Citywide Payroll Data (`Citywide_Payroll_Data__Fiscal_Year_.csv`, ~414 MB uncompressed).
            - **Scale**: **2,194,488** rows across **16** columns (Fiscal Years 2014–2017).
            - **Cleaning Applied**:
              - Stripped `$` and `,` from currency columns (`Base Salary`, `Regular Gross Paid`, `Total OT Paid`, `Total Other Pay`) and cast to numeric.
              - Normalized inconsistent whitespace & casing in `Work Location Borough` (e.g., `'BRONX        '`, `'Bronx'` → `'BRONX'`) and `Pay Basis` (e.g., `' per Annum'` → `'per Annum'`).
              - Imputed missing `Work Location Borough` (`506,214` nulls) and `Title Description` (`21` nulls) as `'UNKNOWN'`.
              - Derived `Total Pay = Regular Gross Paid + Total OT Paid + Total Other Pay` and `Tenure Bucket` from `Agency Start Date`.
            - **Cloud Optimization**: Pre-aggregated and stratified-sampled into **< 2 MB** of Parquet files under `data/` so the app runs within Streamlit Community Cloud's 1 GB RAM limit.
            """
        )

        null_df = pd.DataFrame(
            [
                {"Column": col, "Missing Values": cnt}
                for col, cnt in metadata["raw_null_counts"].items()
                if cnt > 0
            ]
        ).sort_values("Missing Values", ascending=True)

        if not null_df.empty:
            fig_nulls = px.bar(
                null_df,
                x="Missing Values",
                y="Column",
                orientation="h",
                title="Missing Values in Raw Dataset (Before Cleaning)",
                color="Missing Values",
                color_continuous_scale="Reds",
            )
            st.plotly_chart(fig_nulls, use_container_width=True)


if __name__ == "__main__":
    main()
