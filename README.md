# Bangladesh Home-Care BI Dashboard: SQL, data warehouse and dashboard

**Live dashboard:** https://mdebneysabit.github.io/bd-home-care-dashboard/

A business-intelligence project for a **fictional** home-care agency in Dhaka, Chattogram, Sylhet and Khulna
(December 2025 to November 2026, amounts in Bangladeshi taka). It was built for the CSE 438 Business Intelligence
course at Daffodil International University, and its queries follow the course topics: data quality and ETL,
KPIs, statistical modelling, data warehousing and OLAP, dashboards, data mining, text analytics, predictive and
prescriptive analytics, and privacy.

> **All data is synthetic.** `data/generate.py` creates it with a fixed random seed, with patterns planted on
> purpose (Eid absences, Dhaka traffic, failed GPS check-ins in Sylhet and Khulna, and so on). The SQL finds and
> measures them. Eid dates are approximate. No real agency, client or caregiver appears anywhere.

## Pipeline

```
raw_client_registrations.csv (messy) --02_etl.sql--> clients
caregivers, payers, holidays, visits, invoices, feedback  ---> PostgreSQL 16 (operational tables)
                                                   --03_warehouse.sql--> dw star schema
                                      04_analysis.sql (31 queries) --> results/*.csv  --> PDF report
                                      05_dashboard.sql (5 queries) --> dashboard-data.js --> index.html
```

| Path | What it is |
|---|---|
| `data/generate.py` | Generates the CSVs (deterministic; seed 20261214) |
| `sql/01_schema.sql` | Operational schema with keys and checks, plus the sentiment word list |
| `sql/02_etl.sql` | ETL: validates, standardises (17 city spellings into 4 cities), de-duplicates, rejects bad rows |
| `sql/03_warehouse.sql` | Star schema: `fact_visit`, `fact_invoice`; dimensions date, city, payer, client, caregiver |
| `sql/04_analysis.sql` | 31 analysis queries in 10 sections (A to J) |
| `sql/05_dashboard.sql` | Pre-aggregated data for the dashboard |
| `scripts/run_analysis.py` | Runs everything in order and writes `results/` and `dashboard-data.js` |
| `report/` | The PDF report and the script that builds it |

The date dimension carries Bangladesh calendar attributes: the Friday-Saturday weekend, the July-June fiscal
year, the six Bangla seasons (ritu), a monsoon flag, Eid windows and national holidays.

## Queries by course topic

| Section | Queries | SQL techniques |
|---|---|---|
| A. Data quality and ETL | raw profile, city standardisation, ETL outcome | `FILTER`, `CASE` mapping, `ROW_NUMBER` de-duplication |
| B. KPIs | headline KPIs, KPI scorecard vs targets, monthly trend | CTEs, `LAG`, rolling `AVG ... ROWS BETWEEN` |
| C. Operations | holiday effect, missed visits by city, late check-ins, turnover, caregiver ranking, under-served clients | joins to the holiday calendar, `RANK() OVER (PARTITION BY)` |
| D. Revenue cycle | outcomes by payer, rejection reasons, check-ins vs rejection, receivables aging | conditional aggregates, `sum(count(*)) OVER ()` |
| E. Statistics | mean, median, mode, SD, CV, quartiles, IQR, skewness; Tukey outliers; regression; correlation | `percentile_cont`, `mode()`, `stddev_samp`, `corr`, `regr_slope`, `regr_r2` |
| F. Data warehouse and OLAP | roll-up by fiscal year > quarter > month, cube city x payer, slice and dice, pivot by Bangla season | `ROLLUP`, `CUBE`, `GROUPING()`, `FILTER` pivot |
| G. Data mining | RFM client segmentation | `NTILE` |
| H. Text analytics | top terms, lexicon sentiment by city, complaint themes | `regexp_split_to_table`, `LATERAL`, regex matching |
| I. Predictive and prescriptive | 3-month linear-trend forecast, what-if sensitivity table | least squares with `regr_*`, `generate_series`, `VALUES` scenarios |
| J. Responsible BI | k-anonymity check before publishing | `HAVING count(*) < k` |

## Run it yourself

```bash
pip install psycopg[binary] pgserver   # pgserver = embedded PostgreSQL 16; or set DATABASE_URL
python data/generate.py                # optional: the CSVs are already committed
python scripts/run_analysis.py         # ETL, warehouse, all queries, results/ and dashboard-data.js
python -m http.server 8000             # then open http://localhost:8000
```

## How it was built

Md Ebney Sabit designed the project and built it with help from Claude (Anthropic's AI assistant), then checked
it: the dashboard's KPI tiles match query `b1_kpis`, filtered views match the OLAP cube query (for example Sylhet
and health insurance: Tk 21.8 lakh billed, 14.3% rejected), and every chart was reviewed in light and dark mode.
