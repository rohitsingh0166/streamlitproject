"""Preprocess NYC Citywide Payroll Data (archive.zip) into compact Parquet files.

Reads the 2.19M-row CSV in chunks from archive.zip, cleans currency, string,
and date fields, and writes pre-aggregated and sampled Parquet tables under
data/ so the Streamlit dashboard loads in < 1 second within Streamlit Cloud's
1 GB RAM limit.
"""

from __future__ import annotations

import json
from pathlib import Path
import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
ARCHIVE_PATH = BASE_DIR / "archive.zip"
DATA_DIR = BASE_DIR / "data"

CURRENCY_COLS = [
    "Base Salary",
    "Regular Gross Paid",
    "Total OT Paid",
    "Total Other Pay",
]

TENURE_BINS = [-1, 1, 5, 10, 20, 30, 100]
TENURE_LABELS = ["0-1 yrs", "2-5 yrs", "6-10 yrs", "11-20 yrs", "21-30 yrs", "30+ yrs"]


def clean_currency(series: pd.Series) -> pd.Series:
    """Convert '$12,345.67' strings to float64."""
    return (
        series.astype(str)
        .str.replace("$", "", regex=False)
        .str.replace(",", "", regex=False)
        .str.strip()
        .pipe(pd.to_numeric, errors="coerce")
        .fillna(0.0)
    )


def clean_chunk(chunk: pd.DataFrame) -> pd.DataFrame:
    """Standardize text, currency, and derived fields on a dataframe chunk."""
    df = chunk.copy()

    for col in CURRENCY_COLS:
        df[col] = clean_currency(df[col])

    df["Regular Hours"] = pd.to_numeric(df["Regular Hours"], errors="coerce").fillna(0.0)
    df["OT Hours"] = pd.to_numeric(df["OT Hours"], errors="coerce").fillna(0.0)

    df["Total Pay"] = (
        df["Regular Gross Paid"] + df["Total OT Paid"] + df["Total Other Pay"]
    )

    df["Agency Name"] = df["Agency Name"].fillna("UNKNOWN").str.strip().str.upper()
    df["Work Location Borough"] = (
        df["Work Location Borough"].fillna("UNKNOWN").str.strip().str.upper()
    )
    df.loc[df["Work Location Borough"] == "", "Work Location Borough"] = "UNKNOWN"

    df["Title Description"] = (
        df["Title Description"].fillna("UNKNOWN").str.strip().str.upper()
    )
    df.loc[df["Title Description"] == "", "Title Description"] = "UNKNOWN"

    df["Leave Status as of June 30"] = (
        df["Leave Status as of June 30"].fillna("UNKNOWN").str.strip().str.upper()
    )
    df["Pay Basis"] = df["Pay Basis"].fillna("UNKNOWN").str.strip()

    # Parse start year for tenure calculation
    start_year = pd.to_datetime(
        df["Agency Start Date"], format="%m/%d/%Y", errors="coerce"
    ).dt.year
    tenure = (df["Fiscal Year"] - start_year).clip(lower=0, upper=80)
    df["Tenure Bucket"] = pd.cut(
        tenure, bins=TENURE_BINS, labels=TENURE_LABELS
    ).astype(str)
    df.loc[tenure.isna(), "Tenure Bucket"] = "Unknown"

    df["Full Name"] = (
        df["First Name"].fillna("").str.strip()
        + " "
        + df["Last Name"].fillna("").str.strip()
    ).str.strip()
    df.loc[df["Full Name"] == "", "Full Name"] = "REDACTED"

    return df


def main() -> None:
    if not ARCHIVE_PATH.exists():
        raise FileNotFoundError(f"Dataset archive not found at {ARCHIVE_PATH}")

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    agency_parts: list[pd.DataFrame] = []
    title_parts: list[pd.DataFrame] = []
    tenure_parts: list[pd.DataFrame] = []
    top_earners_parts: list[pd.DataFrame] = []
    sample_parts: list[pd.DataFrame] = []

    raw_nulls: pd.Series | None = None
    total_rows = 0
    unique_agencies: set[str] = set()
    unique_titles: set[str] = set()
    fiscal_years: set[int] = set()

    sample_cols = [
        "Fiscal Year",
        "Agency Name",
        "Work Location Borough",
        "Pay Basis",
        "Leave Status as of June 30",
        "Base Salary",
        "Regular Gross Paid",
        "OT Hours",
        "Total OT Paid",
        "Total Other Pay",
        "Total Pay",
        "Tenure Bucket",
    ]

    earner_cols = [
        "Fiscal Year",
        "Full Name",
        "Agency Name",
        "Title Description",
        "Work Location Borough",
        "Pay Basis",
        "Leave Status as of June 30",
        "Base Salary",
        "Regular Hours",
        "Regular Gross Paid",
        "OT Hours",
        "Total OT Paid",
        "Total Other Pay",
        "Total Pay",
    ]

    print("Processing archive.zip in chunks...")
    for idx, raw_chunk in enumerate(
        pd.read_csv(ARCHIVE_PATH, chunksize=250_000, low_memory=False)
    ):
        total_rows += len(raw_chunk)
        chunk_nulls = raw_chunk.isnull().sum()
        raw_nulls = chunk_nulls if raw_nulls is None else raw_nulls + chunk_nulls

        df = clean_chunk(raw_chunk)

        fiscal_years.update(df["Fiscal Year"].unique().tolist())
        unique_agencies.update(df["Agency Name"].unique().tolist())
        unique_titles.update(df["Title Description"].unique().tolist())

        # 1. Agency-level multi-dimensional summary
        ag = (
            df.groupby(
                [
                    "Fiscal Year",
                    "Agency Name",
                    "Work Location Borough",
                    "Pay Basis",
                    "Leave Status as of June 30",
                ],
                observed=True,
                as_index=False,
            )
            .agg(
                employee_count=("Total Pay", "count"),
                sum_base_salary=("Base Salary", "sum"),
                sum_regular_gross=("Regular Gross Paid", "sum"),
                sum_ot_paid=("Total OT Paid", "sum"),
                sum_other_pay=("Total Other Pay", "sum"),
                sum_total_pay=("Total Pay", "sum"),
                sum_regular_hours=("Regular Hours", "sum"),
                sum_ot_hours=("OT Hours", "sum"),
                max_total_pay=("Total Pay", "max"),
            )
        )
        agency_parts.append(ag)

        # 2. Title-level summary
        tg = (
            df.groupby(
                ["Fiscal Year", "Title Description", "Pay Basis"],
                observed=True,
                as_index=False,
            )
            .agg(
                employee_count=("Total Pay", "count"),
                sum_base_salary=("Base Salary", "sum"),
                sum_regular_gross=("Regular Gross Paid", "sum"),
                sum_ot_paid=("Total OT Paid", "sum"),
                sum_total_pay=("Total Pay", "sum"),
                sum_ot_hours=("OT Hours", "sum"),
                max_total_pay=("Total Pay", "max"),
            )
        )
        title_parts.append(tg)

        # 3. Tenure summary
        ten = (
            df.groupby(["Fiscal Year", "Tenure Bucket"], observed=True, as_index=False)
            .agg(
                employee_count=("Total Pay", "count"),
                sum_total_pay=("Total Pay", "sum"),
                sum_base_salary=("Base Salary", "sum"),
                sum_ot_paid=("Total OT Paid", "sum"),
            )
        )
        tenure_parts.append(ten)

        # 4. Top earners candidate pool per year
        top_c = df.nlargest(400, "Total Pay")[earner_cols]
        top_earners_parts.append(top_c)

        # 5. Stratified random sample (~2.3% -> ~50k rows total)
        samp = df[sample_cols].sample(frac=0.023, random_state=42 + idx)
        sample_parts.append(samp)

        print(f"  Processed chunk {idx + 1} ({total_rows:,} rows so far)")

    # Combine chunked aggregations
    agency_summary = (
        pd.concat(agency_parts, ignore_index=True)
        .groupby(
            [
                "Fiscal Year",
                "Agency Name",
                "Work Location Borough",
                "Pay Basis",
                "Leave Status as of June 30",
            ],
            as_index=False,
        )
        .agg(
            employee_count=("employee_count", "sum"),
            sum_base_salary=("sum_base_salary", "sum"),
            sum_regular_gross=("sum_regular_gross", "sum"),
            sum_ot_paid=("sum_ot_paid", "sum"),
            sum_other_pay=("sum_other_pay", "sum"),
            sum_total_pay=("sum_total_pay", "sum"),
            sum_regular_hours=("sum_regular_hours", "sum"),
            sum_ot_hours=("sum_ot_hours", "sum"),
            max_total_pay=("max_total_pay", "max"),
        )
    )

    title_summary = (
        pd.concat(title_parts, ignore_index=True)
        .groupby(["Fiscal Year", "Title Description", "Pay Basis"], as_index=False)
        .agg(
            employee_count=("employee_count", "sum"),
            sum_base_salary=("sum_base_salary", "sum"),
            sum_regular_gross=("sum_regular_gross", "sum"),
            sum_ot_paid=("sum_ot_paid", "sum"),
            sum_total_pay=("sum_total_pay", "sum"),
            sum_ot_hours=("sum_ot_hours", "sum"),
            max_total_pay=("max_total_pay", "max"),
        )
    )

    tenure_summary = (
        pd.concat(tenure_parts, ignore_index=True)
        .groupby(["Fiscal Year", "Tenure Bucket"], as_index=False)
        .agg(
            employee_count=("employee_count", "sum"),
            sum_total_pay=("sum_total_pay", "sum"),
            sum_base_salary=("sum_base_salary", "sum"),
            sum_ot_paid=("sum_ot_paid", "sum"),
        )
    )

    top_earners = (
        pd.concat(top_earners_parts, ignore_index=True)
        .sort_values(["Fiscal Year", "Total Pay"], ascending=[True, False])
        .groupby("Fiscal Year", as_index=False)
        .head(250)
        .reset_index(drop=True)
    )

    sample_df = pd.concat(sample_parts, ignore_index=True)

    # Save Parquet files
    agency_summary.to_parquet(DATA_DIR / "agency_summary.parquet", index=False)
    title_summary.to_parquet(DATA_DIR / "title_summary.parquet", index=False)
    tenure_summary.to_parquet(DATA_DIR / "tenure_summary.parquet", index=False)
    top_earners.to_parquet(DATA_DIR / "top_earners.parquet", index=False)
    sample_df.to_parquet(DATA_DIR / "sample_employees.parquet", index=False)

    metadata = {
        "total_rows": int(total_rows),
        "fiscal_years": sorted(int(y) for y in fiscal_years),
        "unique_agencies": len(unique_agencies),
        "unique_titles": len(unique_titles),
        "raw_null_counts": {k: int(v) for k, v in raw_nulls.items()},
    }
    (DATA_DIR / "metadata.json").write_text(json.dumps(metadata, indent=2))

    print("Done! Generated files in data/:")
    for p in sorted(DATA_DIR.iterdir()):
        print(f"  {p.name}: {p.stat().st_size / (1024 * 1024):.2f} MB")


if __name__ == "__main__":
    main()
