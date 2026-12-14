"""Build the PDF report: report/Bangladesh_Home_Care_BI_Report.pdf

    python report/build_report.py      (after scripts/run_analysis.py)
"""
from __future__ import annotations

import json
import sys
import re
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image as PILImage
from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, Preformatted, SimpleDocTemplate, Spacer,
                                Table, TableStyle)

ROOT = Path(__file__).resolve().parents[1]
PAGE_OFFSET = 0  # 1 when a cover page is put in front
OUT = ROOT / "report" / "Bangladesh_Home_Care_BI_Report.pdf"
LIVE = "https://mdebneysabit.github.io/bd-home-care-dashboard/"
REPO = "https://github.com/mdebneysabit/bd-home-care-dashboard"
NAVY, BLUE, GREY, LINE, SOFT = (colors.HexColor(c) for c in ("#1F3864", "#1757AC", "#666666", "#D9DDE3", "#F3F6FA"))
W = A4[0] - 36 * mm

ss = getSampleStyleSheet()
S = {
    "title": ParagraphStyle("t", parent=ss["Title"], fontName="Helvetica-Bold", fontSize=20, leading=24, textColor=NAVY, spaceAfter=4),
    "subtitle": ParagraphStyle("st", fontName="Helvetica", fontSize=10.5, leading=14, textColor=GREY, alignment=TA_CENTER, spaceAfter=10),
    "h1": ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=14, leading=18, textColor=NAVY, spaceBefore=12, spaceAfter=6),
    "sec": ParagraphStyle("sec", fontName="Helvetica-Bold", fontSize=12.2, leading=16, textColor=colors.white, backColor=NAVY,
                          borderPadding=(4, 6, 4, 6), spaceBefore=14, spaceAfter=8),
    "h2": ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=10.8, leading=14, textColor=NAVY, spaceBefore=9, spaceAfter=3),
    "body": ParagraphStyle("b", fontName="Helvetica", fontSize=9.5, leading=13.4, spaceAfter=5),
    "small": ParagraphStyle("s", fontName="Helvetica", fontSize=8.4, leading=11.5, textColor=GREY, spaceAfter=4),
    "bullet": ParagraphStyle("bl", fontName="Helvetica", fontSize=9.5, leading=13.4, leftIndent=14, bulletIndent=3, spaceAfter=3),
    "cell": ParagraphStyle("c", fontName="Helvetica", fontSize=8.4, leading=10.8),
    "code": ParagraphStyle("code", fontName="Courier", fontSize=6.9, leading=8.6, textColor=colors.HexColor("#1b1b1b")),
    "link": ParagraphStyle("lk", fontName="Helvetica-Bold", fontSize=12.5, leading=17, alignment=TA_CENTER, textColor=BLUE),
}


def P(text, style="body"):
    return Paragraph(text, S[style])


def link(url, label=None):
    return f'<link href="{url}" color="#1757AC"><u>{escape(label or url)}</u></link>'


def code(t):
    return f"<font face='Courier'>{t}</font>"


def bullets(items):
    return [Paragraph(t, S["bullet"], bulletText="•") for t in items]


def grid(rows, widths, header=True, font=8.2, zebra=True):
    t = Table(rows, colWidths=widths, repeatRows=1 if header else 0, hAlign="LEFT")
    st = [("FONT", (0, 0), (-1, -1), "Helvetica", font), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
          ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
          ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
          ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE)]
    if header:
        st += [("FONT", (0, 0), (-1, 0), "Helvetica-Bold", font), ("TEXTCOLOR", (0, 0), (-1, 0), NAVY),
               ("LINEBELOW", (0, 0), (-1, 0), 0.9, NAVY)]
    if zebra:
        st += [("BACKGROUND", (0, r), (-1, r), SOFT) for r in range(2 if header else 1, len(rows), 2)]
    t.setStyle(TableStyle(st))
    return t


def fmt(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return f"{int(v):,}" if v.is_integer() and abs(v) >= 1000 else f"{v:,}"
    if isinstance(v, int):
        return f"{v:,}"
    return str(v)


def result_table(res):
    cols, rows = res["columns"], res["rows"]
    body = [[fmt(v) for v in r] for r in rows]
    lens = [max(6, min(14, len(c)), min(26, max((len(r[i]) for r in body), default=0))) for i, c in enumerate(cols)]
    widths = [W * L / sum(lens) for L in lens]
    font = 7.5 if len(cols) <= 6 else 6.6 if len(cols) <= 9 else 6.0
    hs = ParagraphStyle("rh", fontName="Helvetica-Bold", fontSize=font, leading=font + 1.6, textColor=NAVY)
    hs_r = ParagraphStyle("rhr", parent=hs, alignment=2)
    head = [Paragraph(escape(c.replace("_", " ")), hs if i == 0 else hs_r) for i, c in enumerate(cols)]
    t = grid([head] + body, widths, font=font)
    t.setStyle(TableStyle([("ALIGN", (1, 0), (-1, -1), "RIGHT")]))
    return t


def code_box(text, max_line=112):
    b = Table([[Preformatted(text, S["code"], maxLineLength=max_line, newLineChars="      ")]], colWidths=[W])
    b.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F6F7F9")), ("BOX", (0, 0), (-1, -1), 0.5, LINE),
                           ("LEFTPADDING", (0, 0), (-1, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 5),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    return b


def sql_blocks():
    text = (ROOT / "sql" / "04_analysis.sql").read_text()
    out = {}
    for block in re.split(r"(?=^-- (?:name|section): )", text, flags=re.M):
        m = re.match(r"-- name: (\S+) \| .*\n", block)
        if m:
            out[m.group(1)] = block[m.end():].strip()
    return out


def star_schema():
    d = Drawing(W, 200)
    box = {"fact_visit": (120, 82, True), "fact_invoice": (270, 82, True), "dim_date": (195, 160, False),
           "dim_caregiver": (0, 82, False), "dim_client": (195, 4, False), "dim_city": (385, 150, False),
           "dim_payer": (385, 14, False)}
    cols = {"fact_visit": "is_missed, is_late, hours_delivered,\nminutes_late, checkin_verified",
            "fact_invoice": "billed_amount, paid_amount,\nis_rejected, days_to_pay",
            "dim_date": "fiscal_year, bangla_season,\nis_weekend (Fri-Sat), holiday_kind",
            "dim_caregiver": "role, hire_date,\ntermination_date", "dim_client": "care_type, weekly_hours",
            "dim_city": "city, division,\nlatitude, longitude", "dim_payer": "payer_name, payer_type"}
    bw, bh = 108, 40
    centre = {k: (x + bw / 2, y + bh / 2) for k, (x, y, _) in box.items()}
    for f, dims in {"fact_visit": ["dim_date", "dim_caregiver", "dim_client", "dim_city", "dim_payer"],
                    "fact_invoice": ["dim_date", "dim_client", "dim_city", "dim_payer"]}.items():
        for dm in dims:
            (x1, y1), (x2, y2) = centre[f], centre[dm]
            d.add(Line(x1, y1, x2, y2, strokeColor=colors.HexColor("#9AA5B8"), strokeWidth=0.8))
    for k, (x, y, fact) in box.items():
        d.add(Rect(x, y, bw, bh, rx=4, ry=4, fillColor=colors.HexColor("#DCE8F8") if fact else colors.white,
                   strokeColor=NAVY, strokeWidth=1.1 if fact else 0.7))
        d.add(String(x + 6, y + bh - 11, ("dw." + k), fontName="Helvetica-Bold", fontSize=8, fillColor=NAVY))
        for i, line in enumerate(cols[k].split("\n")):
            d.add(String(x + 6, y + bh - 21 - 8.5 * i, line, fontName="Helvetica", fontSize=6.4, fillColor=colors.HexColor("#333333")))
    return d


Q = {  # question, reading
    "a1_raw_quality_profile": ("How clean is the registration data the agency's form collected?",
        "763 raw rows describe only 736 distinct client IDs: 27 duplicate registrations. Four cities are written 17 different ways; "
        "4 rows miss the city, 4 miss the payer, 4 have impossible weekly hours and 69 have untidy care-type text."),
    "a2_city_standardisation": ("Did the ETL map every spelling to the right city?",
        "Yes: 17 spellings collapse into 4 cities, with \"Chittagong\" and \"CTG\" becoming Chattogram (the official spelling). "
        "Cumilla and Rajshahi are outside the service area, so those rows are rejected, as are \"Dhaka\" rows that failed other checks."),
    "a3_etl_outcome": ("What did the ETL load, merge and reject?",
        "720 clean clients loaded, 27 duplicates merged (keeping the latest registration) and 16 rows rejected with a reason, so nothing is lost silently."),
    "b1_kpis": ("The one-row summary that heads the dashboard.",
        "Shown one metric per row. The dashboard's KPI tiles reproduce these numbers exactly. Amounts are in taka: Tk 15.82 crore billed, Tk 13.31 crore collected."),
    "b2_kpi_scorecard": ("Which city is missing which target? (missed <= 3%, late <= 10%, unverified <= 3%, rejected <= 5%)",
        "Each city has a different problem: Chattogram misses visits, Dhaka is late, Sylhet and Khulna fail GPS check-ins. All four are on Watch for rejections."),
    "b3_monthly_trend": ("Is the service growing, and when does reliability drop?",
        "Hours are steady at 47k-53k a month. The missed-visit rate jumps to 4.99% in March and 5.2% in May, the two Eid months; February dips because it is short."),
    "c1_holiday_effect": ("How do Bangladesh's holidays and weekend affect attendance?",
        "During the Eid holiday windows 13.5% of visits are missed, 5.4 times the working-day rate (2.5%). Other public holidays (4.2%) and the Friday-Saturday weekend (3.0%) are only a little worse."),
    "c2_missed_by_city": ("Is the Eid problem the same everywhere?",
        "Eid raises missed visits in every city (11.5-15.9%). Chattogram is worst on Eid and on ordinary days (4.37% against about 2%)."),
    "c3_late_by_city": ("Where and when do caregivers arrive late?",
        "Dhaka is late on 16.9% of visits, about double the other cities. The monsoon makes every city worse, and working days are worse than the weekend, which points to office-hour traffic."),
    "c4_caregiver_turnover": ("Where does the agency lose its caregivers? (leavers / average headcount)",
        "Sylhet (52.3%) and Khulna (51.1%) lose about half their caregivers a year, twice the rate of Dhaka and Chattogram."),
    "c5_caregiver_reliability": ("Which caregivers need coaching? Ranked overall and within their city.",
        "Nine of the ten least reliable caregivers work in Chattogram, matching C2. RANK gives tied caregivers the same rank."),
    "c6_under_served_clients": ("Are clients getting the hours they pay for?",
        "Dhaka (14.4%) and Chattogram (12.4%) have the most clients below 85% of their agreed hours. In Dhaka, late arrivals shorten visits."),
    "d1_invoices_by_payer": ("How do the three kinds of payer behave?",
        "Families paying themselves are 63% of billing, are rejected least (3.9%) and pay in 8.8 days. Insurers reject 11.6% and take 49.6 days."),
    "d2_rejection_reasons": ("Where should the billing team look first?",
        "\"Check-in not verified\" causes 51% of rejections (Tk 53.2 lakh), more than all other reasons together."),
    "d3_checkin_vs_rejection": ("Tests the idea behind D2: do months with unverified check-ins get rejected more?",
        "Strongly: 2.9% with every check-in verified, 10.6% with one unverified and 19.0% with two or more."),
    "d4_receivables_aging": ("How old is the money still owed?",
        "Tk 1.40 crore is pending; Tk 1.13 crore of it is under 30 days old and nothing is over 90 days."),
    "e1_descriptive_stats": ("What does a typical monthly invoice look like in each city?",
        "Means (Tk 18.9k-24.7k) sit well above medians and Pearson skewness is positive (0.54-1.17): the distribution is right-skewed by "
        "clients with long daily shifts. CV of 67-72% means invoices vary a lot, so the median is the better 'typical' value. The mode is taken on amounts rounded to Tk 1,000."),
    "e2_iqr_outliers": ("Are there unusual invoices that need checking?",
        "The lower fences are negative, so low outliers are impossible; only 3 invoices (post-hospital care) are above the upper fence. Amounts are skewed but not extreme."),
    "e3_price_regression": ("Is billing consistent with hours worked? (invoice amount = intercept + slope x hours)",
        "Hours explain 96-97% of the variation in invoice amounts (R squared). The slope is the effective hourly rate: Tk 336 for nursing, Tk 271 for post-hospital care, "
        "Tk 211 for attendant care. Intercepts near zero confirm there is no fixed monthly fee; the rest of the variation is city and payer pricing."),
    "e4_continuity_correlation": ("Do clients who see more different caregivers in a month miss more visits?",
        "A weak positive correlation (r = 0.12): months with 4 or more caregivers average 0.53 missed visits against 0.36 with 1-2. Correlation, not proof of cause."),
    "f1_rollup_fiscal": ("Drill-down through the Bangladesh fiscal year (July-June) with subtotals at every level.",
        "FY2025-26 (December to June in this data) holds both Eids and has a 3.37% missed rate; FY2026-27 so far is 2.72%. GROUPING() labels the subtotal rows."),
    "f2_cube_city_payer": ("Every combination of city and payer type, with all subtotals, in one query.",
        "Dhaka bills Tk 769.8 lakh, 49% of the total Tk 1,582 lakh. The worst cell is Khulna health insurance, with 16.1% of invoices rejected."),
    "f3_slice_dice": ("Slice: Dhaka only. Dice: by care type and season.",
        "The monsoon raises late check-ins by about 5 points for every type of care (to 19-20%), and a late caregiver is about 53 minutes late on average."),
    "f4_pivot_seasons": ("Pivot the late rate into one column per Bangla season.",
        "Barsha (monsoon) and Sarat are the worst seasons in every city. Dhaka is above 15% in every season, so traffic, not just rain, is the cause."),
    "g1_rfm_segments": ("Segment clients by Recency, Frequency and Monetary value (quintiles with NTILE).",
        "122 Champions (17% of clients) bring 34.7% of revenue. The 87 At-risk clients were heavy users who stopped recently: the first list for a follow-up call."),
    "h1_top_terms": ("What do families write about most?",
        "Apart from caregiver, attendant and nurse, \"late\" is the most frequent word (398 comments). \"Changes\", \"new\" and \"routine\" point to continuity complaints."),
    "h2_sentiment_by_city": ("How do families feel, and does the word-list score agree with their star rating?",
        "59.2% of comments are positive and 24.5% negative; Dhaka is the most negative (28.8%). Sentiment and rating correlate at r = 0.62-0.67, so the simple lexicon is a usable signal."),
    "h3_complaint_themes": ("Which problems do comments mention, by city?",
        "Punctuality is the top theme (615 comments, 387 in Dhaka), then caregiver changes (509) and absence (228)."),
    "i1_trend_forecast": ("Predictive: if the current trend continues, how many hours next quarter?",
        "About 52.9k-53.3k hours a month, rising by 210 hours a month. R squared is only 0.215 because Eid and February dips are not modelled, so treat this as a rough guide."),
    "i2_what_if_checkins": ("Prescriptive: how much revenue would better GPS check-ins save? (sensitivity table)",
        "If every affected month were fixed, rejections in those months would fall from 12.5% to 2.9% and recover about Tk 61.5 lakh a year; half the effort recovers Tk 30.7 lakh. "
        "Assumes fixed months are rejected at the same rate as fully verified ones."),
    "j1_k_anonymity": ("Could a published table identify a client? Groups smaller than k = 5 are risky.",
        "Five city x care type x payer groups have fewer than 5 clients, so they must be merged or hidden before publishing. The public dashboard therefore shows only city and payer-type totals."),
}

TOPICS = [
    ("Data quality and preprocessing (profiling, standardisation, de-duplication)", "A1-A3, sql/02_etl.sql"),
    ("Statistical analysis (mean, median, mode, SD, CV, IQR, outliers, skewness, correlation, regression)", "E1-E4"),
    ("Data warehouse, ETL, star schema, OLAP operations (roll-up, cube, slice and dice, pivot)", "sql/03_warehouse.sql, F1-F4"),
    ("Performance measurement, KPIs and business reporting", "B1-B3, D1-D4"),
    ("Visualisation and dashboard design", "The public dashboard (section 5)"),
    ("Data mining: segmentation and outlier analysis", "G1, E2"),
    ("Text mining and sentiment analysis", "H1-H3"),
    ("Predictive and prescriptive analytics: forecast, what-if and sensitivity analysis", "I1, I2"),
    ("Privacy and responsible use of data", "J1, synthetic data, pseudonymous IDs"),
]


def on_page(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7.8)
    canvas.setFillColor(GREY)
    canvas.drawString(18 * mm, 10 * mm, "Bangladesh Home-Care BI  |  synthetic data")
    canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page + PAGE_OFFSET}")
    canvas.restoreState()


def img(path, max_h):
    w, h = PILImage.open(path).size
    width = W
    height = W * h / w
    if height > max_h:
        width, height = width * max_h / height, max_h
    return Image(str(path), width=width, height=height)


def main():
    global PAGE_OFFSET
    cover = Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else None
    PAGE_OFFSET = 1 if cover else 0
    res = json.loads((ROOT / "results" / "results.json").read_text())
    sql = sql_blocks()
    story = []

    story += [P("Business Intelligence for a Bangladeshi Home-Care Agency", "title"),
              P("SQL analysis, data warehouse and interactive dashboard", "subtitle")]
    box = Table([[P("<b>Public dashboard (opens in any browser, no login):</b>")],
                 [Paragraph(link(LIVE), S["link"])],
                 [P(f"SQL files, data and code: {link(REPO)}")]], colWidths=[W])
    box.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 1.2, BLUE), ("BACKGROUND", (0, 0), (-1, -1), SOFT),
                             ("ALIGN", (0, 0), (-1, -1), "CENTER"), ("TOPPADDING", (0, 0), (-1, -1), 5),
                             ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    story += [box, Spacer(1, 6)]
    story += [grid([[P("<b>Tools</b>", "cell"), P("PostgreSQL 16, Python, HTML/SVG/JavaScript, GitHub Pages", "cell"),
                     P("<b>Data period</b>", "cell"), P("1 Dec 2025 to 30 Nov 2026", "cell")]],
                   [24 * mm, 78 * mm, 24 * mm, W - 126 * mm], header=False, zebra=False)]

    story += [P("1. Summary", "h1"),
              P("This project builds a complete business-intelligence pipeline for a fictional home-care agency operating in Dhaka, "
                "Chattogram, Sylhet and Khulna. Families, corporate health plans and private insurers pay the agency (in taka) for care attendants "
                "and nurses who visit elderly and recovering patients at home and check in with a GPS phone app. Messy registration data is cleaned "
                "by a SQL ETL step, loaded into PostgreSQL, reshaped into a star-schema data warehouse with a Bangladesh calendar, analysed with 31 "
                "queries covering the main business-intelligence techniques, and presented on an interactive dashboard at the public link above."),
              P("<b>Important:</b> every row is synthetic, generated by " + code("data/generate.py") + " with a fixed seed and patterns planted on "
                "purpose (for example caregivers going home for Eid). The SQL and the dashboard find and measure those patterns; the numbers say "
                "nothing about any real organisation. Eid dates are approximate.")]

    story += [P("2. Techniques covered", "h1"),
              grid([["Business-intelligence technique", "Where it is applied"]] + [[P(a, "cell"), P(b, "cell")] for a, b in TOPICS],
                   [W * 0.68, W * 0.32], font=8.2)]

    story += [P("3. Data and pipeline", "h1")]
    tbl = [["Table", "Rows", "What one row is"],
           ["raw_client_registrations", "763", "A registration as typed into the form (messy: the ETL input)"],
           ["clients", "720", "A clean client record (ETL output): city, payer, care type, agreed weekly hours"],
           ["caregivers", "460", "A care attendant or nurse: city, hire and leave dates"],
           ["visits", "95,756", "A scheduled visit: status, app check-in and check-out, GPS verified or not"],
           ["invoices", "6,915", "A monthly invoice per client: amount (BDT), status, rejection reason, payment"],
           ["feedback", "2,407", "A family's free-text comment with a 1-5 star rating"],
           ["payers / holidays", "4 / 20", "Payer and payer type; Bangladesh public holidays and Eid windows"]]
    story += [grid([[P(f"<b>{c}</b>" if i == 0 else (code(c) if j == 0 else c), "cell") for j, c in enumerate(r)] for i, r in enumerate(tbl)],
                   [42 * mm, 16 * mm, W - 58 * mm])]
    story += [Spacer(1, 4), P("Pipeline: raw CSVs &rarr; " + code("02_etl.sql") + " (clean and load) &rarr; operational tables &rarr; "
                              + code("03_warehouse.sql") + " (star schema in schema " + code("dw") + ") &rarr; " + code("04_analysis.sql")
                              + " (31 queries) and " + code("05_dashboard.sql") + " (dashboard data). One script, "
                              + code("scripts/run_analysis.py") + ", runs it all in about two seconds.", "small")]

    story += [P("4. Key findings and recommendations", "h1")]
    story += bullets([
        "<b>Eid empties the schedule:</b> 13.5% of visits are missed in the Eid windows against 2.5% on working days (C1). "
        "<i>Action:</i> plan Eid cover rosters a month ahead and pay an Eid duty bonus to caregivers who stay.",
        "<b>Dhaka traffic makes caregivers late:</b> 16.9% of check-ins are late against 8.6-9.1% elsewhere, worse in the monsoon and on "
        "working days (C3, F4). <i>Action:</i> assign Dhaka caregivers to clients in their own area and shift start times away from rush hour.",
        "<b>Unverified check-ins cost money:</b> rejection rises from 2.9% to 19.0% with unverified check-ins (D3); fixing them would recover "
        "about Tk 61.5 lakh a year (I2). <i>Action:</i> offline check-in in the app for Sylhet and Khulna, where data is patchy (B2).",
        "<b>Insurers pay slowly and reject most</b> (49.6 days, 11.6%) (D1). <i>Action:</i> pre-check referrals and policy limits before invoicing.",
        "<b>Sylhet and Khulna lose half their caregivers a year</b> (C4). <i>Action:</i> review pay and travel support there.",
        "<b>Families notice:</b> 24.5% of comments are negative and punctuality is the top theme (H2, H3); 87 At-risk clients deserve a call (G1).",
    ])

    story += [P("5. The dashboard", "h1"),
              P(f"Public link: {link(LIVE)}. It is a single static page on GitHub Pages, so anyone can open it without signing in.")]
    story += bullets([
        "<b>Filters</b> for city, payer type and month range; every KPI tile and chart updates (turnover follows the city filter only, as its card says).",
        "<b>10 KPI tiles</b>, a findings panel, <b>10 charts</b> in three groups (operations, billing, family feedback) and year-end tables: a KPI "
        "scorecard with status icons, RFM segments, receivables aging and under-served clients.",
        "<b>Analytics on the page:</b> a dashed 3-month trend forecast, Eid labels on the missed-visit line, and a city by Bangla-season heatmap.",
        "<b>Hover tooltips</b> on every mark and a <b>Table</b> button on each chart showing the same numbers as a table; light and dark mode; "
        "colour-blind-checked colours; status shown with an icon and a word, never colour alone.",
    ])
    story += [Spacer(1, 4), img(ROOT / "report/img/dash-1.png", 150 * mm),
              P("Figure 1. Header, KPI tiles, findings and the monthly trend charts (all cities, all payers, 12 months).", "small"),
              PageBreak(), img(ROOT / "report/img/dash-2.png", 120 * mm),
              P("Figure 2. Eid and season analysis, and billing.", "small"),
              img(ROOT / "report/img/dash-3.png", 118 * mm),
              P("Figure 3. Rejection reasons, turnover, family feedback and the year-end tables.", "small")]

    story += [PageBreak(), P("6. SQL analysis", "h1"),
              P("All queries are in " + code("sql/04_analysis.sql") + " and ran on PostgreSQL 16. The result tables below are the saved outputs in "
                + code("results/") + ", unedited. Every query ran in under 100 ms.")]
    section = None
    for n, (qid, text) in enumerate(sql.items(), 1):
        r = res[qid]
        if r["section"] != section:
            section = r["section"]
            story.append(P(escape(re.sub(r"\s*\(Lessons? [^)]*\)", "", section)), "sec"))
            if section.startswith("A."):
                story += [P("<b>The ETL step</b> (" + code("sql/02_etl.sql") + "): validate, standardise, de-duplicate, load.", "h2"),
                          code_box((ROOT / "sql" / "02_etl.sql").read_text().strip())]
            if section.startswith("F."):
                sec_head = story.pop()
                story += [KeepTogether([sec_head, P("<b>The star schema</b> (" + code("sql/03_warehouse.sql") + "): two fact tables share five dimensions.", "h2"),
                          star_schema(),
                          P("The date dimension adds Bangladesh-specific attributes: Friday-Saturday weekend, July-June fiscal year and quarter, the six "
                            "Bangla seasons, a monsoon flag and the holiday calendar. OLTP tables stay normalised for daily work; the warehouse is "
                            "shaped for analysis (OLAP).", "small")])]
        why, reading = Q[qid]
        qid_short = qid.split("_")[0].upper()
        head = [P(f"{qid_short}. {escape(r['title'])}", "h2"), P(f"<b>Question:</b> {escape(why)}", "small")]
        if qid == "b1_kpis":
            tbl = grid([["Metric", "Value"]] + [[c, fmt(v)] for c, v in zip(r["columns"], r["rows"][0])], [60 * mm, 40 * mm], font=8)
            tbl.setStyle(TableStyle([("ALIGN", (1, 0), (1, -1), "RIGHT")]))
        elif qid == "a1_raw_quality_profile":
            tbl = grid([["Check", "Count"]] + [[c, fmt(v)] for c, v in zip(r["columns"], r["rows"][0])], [60 * mm, 30 * mm], font=8)
            tbl.setStyle(TableStyle([("ALIGN", (1, 0), (1, -1), "RIGHT")]))
        else:
            tbl = result_table(r)
        story += [KeepTogether(head + [code_box(text)]), Spacer(1, 4),
                  KeepTogether([P(f"Result ({len(r['rows'])} row{'s' if len(r['rows']) != 1 else ''}):", "small"), tbl, Spacer(1, 3),
                                P(f"<b>Reading:</b> {escape(reading)}")])]

    story += [P("7. Definitions, limitations and responsible use", "h1")]
    story += bullets([
        "<b>Missed visit:</b> the caregiver did not attend (family cancellations are counted separately). <b>Late check-in:</b> app check-in more than "
        "15 minutes after the scheduled start. <b>Hours delivered:</b> check-out minus check-in on completed visits.",
        "<b>Rejection rate:</b> rejected invoices / all invoices. <b>Days to pay:</b> paid date minus submitted date, paid invoices only. Receivables are "
        "measured on 10 December 2026, so November invoices are mostly pending.",
        "<b>Turnover:</b> leavers in the year / average of start and end headcount. <b>Under-served:</b> average delivered hours over full weeks below 85% "
        "of agreed weekly hours.",
        "<b>Limitations:</b> the data is synthetic and the patterns were planted, so findings describe the simulation, not a real agency. Eid dates and "
        "season boundaries are approximate. The sentiment word list is small and English-only; real feedback in Bangla or mixed Bangla-English would "
        "need a proper Bangla lexicon or model. The trend forecast ignores seasonality.",
        "<b>Privacy:</b> clients and caregivers are pseudonymous IDs with no names, phone numbers or addresses; the public dashboard shows only "
        "aggregates; J1 checks group sizes before anything is published.",
        "<b>Reproducibility:</b> " + code("python data/generate.py") + " then " + code("python scripts/run_analysis.py") + " rebuilds every number in this report "
        "and on the dashboard.",
        "<b>AI use:</b> I built this project with help from Claude (Anthropic's AI assistant) and checked the results myself: the dashboard's KPI tiles match "
        "B1 exactly, and filtered views match the OLAP cube (F2), for example Sylhet health insurance: Tk 21.8 lakh billed, 14.3% rejected.",
    ])

    doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=15 * mm, bottomMargin=17 * mm,
                            title="Business Intelligence for a Bangladeshi Home-Care Agency", author="Md Ebney Sabit",
                            subject="SQL, data warehouse and dashboard (synthetic data)")
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    print("wrote", OUT)
    if cover:  # full-page cover image as page 1, then the report
        from pypdf import PdfReader, PdfWriter
        from reportlab.pdfgen import canvas as rl_canvas
        cover_pdf = OUT.with_name("cover.pdf")
        c = rl_canvas.Canvas(str(cover_pdf), pagesize=A4)
        c.drawImage(str(cover), 0, 0, width=A4[0], height=A4[1])
        c.showPage(); c.save()
        out = PdfWriter()
        for f in (cover_pdf, OUT):
            for page in PdfReader(str(f)).pages:
                out.add_page(page)
        out.add_metadata({"/Title": "Business Intelligence for a Bangladeshi Home-Care Agency", "/Author": "Md Ebney Sabit"})
        final = OUT.with_name(OUT.stem + "_with_cover.pdf")
        with open(final, "wb") as fh:
            out.write(fh)
        cover_pdf.unlink()
        print("wrote", final)


if __name__ == "__main__":
    main()
