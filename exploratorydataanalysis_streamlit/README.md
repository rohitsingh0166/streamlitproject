# NYC Citywide Payroll — Exploratory Data Analysis (EDA)

An interactive **Streamlit** + **Plotly** dashboard exploring **2,194,488** New York City municipal payroll records across Fiscal Years **2014–2017**.

## Features
- **Overview & Trends**: Annual payroll composition (Regular Gross, Overtime, Other Pay), headcount vs. average pay trends, pay basis, and leave status breakdown.
- **Agency & Boroughs**: Top-N agency rankings by total spend, overtime, headcount, or average pay; borough comparison; and agency overtime intensity scatter plot.
- **Job Titles & Top Earners**: Top job titles by headcount and spend, plus a searchable Top 250 Earners/year explorer with CSV export.
- **Distributions & Tenure**: Compensation histograms, pay-basis boxplots, overtime hours vs. pay scatter, and exact tenure-bucket analysis.
- **Data Quality & Methodology**: Missing-value audit and preprocessing summary.

## Architecture (Streamlit Cloud Friendly)
The raw CSV inside `archive.zip` is **414 MB** (2.19M rows), which exceeds GitHub's 100 MB file limit and Streamlit Community Cloud's 1 GB RAM limit if loaded directly.  
`preprocess.py` reads `archive.zip` in chunks, cleans currency/string/date fields, and writes compact pre-aggregated & stratified-sampled Parquet files under `data/` (**~1.85 MB total**).

## Run Locally
```bash
pip install -r requirements.txt
# Optional (only needed if regenerating data/ from archive.zip):
python preprocess.py
streamlit run app.py
```

## Deploy on Streamlit Community Cloud
1. Push this repository to GitHub.
2. Go to [share.streamlit.io](https://share.streamlit.io) and click **New app**.
3. Select repository `rohitsingh0166/streamlitproject`, branch `main`, and main file path:
   `exploratorydataanalysis_streamlit/app.py`
4. Click **Deploy**!
