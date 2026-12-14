"""Build the PDF report: report/Home_Care_Operations_SQL_Dashboard_Report.pdf

    python report/build_report.py      (after scripts/run_analysis.py)
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, Preformatted, SimpleDocTemplate, Spacer,
                                Table, TableStyle)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "report" / "Home_Care_Operations_SQL_Dashboard_Report.pdf"
LIVE = "https://mdebneysabit.github.io/home-care-ops-dashboard/"
REPO = "https://github.com/mdebneysabit/home-care-ops-dashboard"
NAVY, BLUE, GREY, LINE, SOFT = (colors.HexColor(c) for c in ("#1F3864", "#1757AC", "#666666", "#D9DDE3", "#F3F6FA"))

ss = getSampleStyleSheet()
S = {
    "title": ParagraphStyle("t", parent=ss["Title"], fontName="Helvetica-Bold", fontSize=21, leading=25, textColor=NAVY, spaceAfter=4),
    "subtitle": ParagraphStyle("st", fontName="Helvetica", fontSize=11, leading=15, textColor=GREY, alignment=TA_CENTER, spaceAfter=10),
    "h1": ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=14, leading=18, textColor=NAVY, spaceBefore=12, spaceAfter=6),
    "h2": ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=NAVY, spaceBefore=10, spaceAfter=3),
    "body": ParagraphStyle("b", fontName="Helvetica", fontSize=9.6, leading=13.6, spaceAfter=5),
    "small": ParagraphStyle("s", fontName="Helvetica", fontSize=8.4, leading=11.5, textColor=GREY, spaceAfter=4),
    "bullet": ParagraphStyle("bl", fontName="Helvetica", fontSize=9.6, leading=13.6, leftIndent=14, bulletIndent=3, spaceAfter=3),
    "cell": ParagraphStyle("c", fontName="Helvetica", fontSize=8.6, leading=11),
    "cellb": ParagraphStyle("cb", fontName="Helvetica-Bold", fontSize=8.6, leading=11),
    "code": ParagraphStyle("code", fontName="Courier", fontSize=7.1, leading=8.9, textColor=colors.HexColor("#1b1b1b")),
    "link": ParagraphStyle("lk", fontName="Helvetica-Bold", fontSize=12.5, leading=17, alignment=TA_CENTER, textColor=BLUE),
}


def P(text, style="body"):
    return Paragraph(text, S[style])


def link(url, label=None):
    return f'<link href="{url}" color="#1757AC"><u>{escape(label or url)}</u></link>'


def bullets(items):
    return [Paragraph(t, S["bullet"], bulletText="•") for t in items]


def grid(rows, widths, header=True, font=8.4, zebra=True):
    t = Table(rows, colWidths=widths, repeatRows=1 if header else 0, hAlign="LEFT")
    st = [("FONT", (0, 0), (-1, -1), "Helvetica", font), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
          ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
          ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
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


def result_table(res, width):
    cols, rows = res["columns"], res["rows"]
    data = [cols] + [[fmt(v) for v in r] for r in rows]
    # widths: proportional to the longest text in each column, with a floor
    lens = [max(len(str(data[r][c])) for r in range(len(data))) for c in range(len(cols))]
    lens = [max(6, min(L, 26)) for L in lens]
    total = sum(lens)
    widths = [width * L / total for L in lens]
    font = 7.6 if len(cols) <= 6 else 6.9
    t = grid(data, widths, font=font)
    t.setStyle(TableStyle([("ALIGN", (1, 0), (-1, -1), "RIGHT")]))
    return t


def sql_blocks():
    text = (ROOT / "sql" / "02_analysis.sql").read_text()
    parts = re.split(r"^-- name: (\S+) \| (.*)$", text, flags=re.M)
    return {parts[i]: parts[i + 2].strip() for i in range(1, len(parts), 3)}


NOTES = {
    "q01_kpis": ("The one-row summary that heads the dashboard: volume, reliability, punctuality and money for the whole year.",
                 "Shown transposed (one metric per row) so it fits the page. The dashboard's KPI tiles reproduce these numbers exactly."),
    "q02_monthly_trend": ("Is the agency growing, and is reliability improving month by month?",
                          "Hours grow from 44.8k in December 2025 to between 47.6k and 49.4k a month from July; the missed-visit rate falls "
                          "from 4.28% in December (holiday season) to 2.6-3.0%. November dips partly because it has one day fewer than October."),
    "q03_missed_by_state": ("Which state has a reliability problem, and is it worse at weekends?",
                            "Pennsylvania misses 5.05% of visits, about twice the other states. Weekends are worse everywhere."),
    "q04_punctuality": ("EVV (Electronic Visit Verification) records when a caregiver clocks in. Late arrivals are a care-quality and compliance risk.",
                        "Weekend late rates (13.8-18.2%) are roughly double weekday rates (6.9-10.5%); New Jersey is the worst on both. "
                        "When caregivers are late, they are late by about 45 minutes on average."),
    "q05_claims_by_payer": ("How much each payer type is billed, collects, denies and still owes, and how fast it pays.",
                            "Private pay is denied least (6.7%) and pays in 11.5 days; LTC insurance takes 46.6 days. "
                            "paid_claims_collected_pct shows that paid claims are paid almost in full (99.2-99.4%)."),
    "q06_denial_reasons": ("Where should the billing team look first?",
                           "EVV mismatch alone is 55% of denials and $1.03M of billed value: more than the other four reasons together."),
    "q07_evv_vs_denials": ("Tests the hypothesis behind q06: do months with hand-entered (unverified) visits get denied more?",
                           "Yes, strongly: 4.0% with all visits verified, 16.2% with one manual entry, 29.7% with two or more. "
                           "Fixing EVV capture in the field is the biggest lever on denials."),
    "q08_ar_aging": ("Accounts-receivable aging of claims still pending on 10 December 2026.",
                     "All $1.82M pending is under 90 days old; most is under 30 days, which is normal for November service."),
    "q09_caregiver_turnover": ("Annual turnover = leavers during the year / average of start and end headcount.",
                               "Florida (39.2%) and Pennsylvania (36.2%) lose the most caregivers, and both ended the year with fewer caregivers than they started with."),
    "q10_caregiver_reliability": ("Who needs coaching? Caregivers with at least 100 visits, ranked by missed-visit rate, overall and within their state.",
                                  "All ten are in Pennsylvania, consistent with q03. RANK gives ties the same rank (two caregivers share 3rd place)."),
    "q11_authorised_vs_delivered": ("Are clients getting the hours they are authorised for? Average delivered hours per full week vs authorised weekly hours.",
                                    "Florida (19.8%) and Pennsylvania (18.8%) have the most under-served clients: the same states with the highest turnover (q09)."),
}


def on_page(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7.8)
    canvas.setFillColor(GREY)
    canvas.drawString(18 * mm, 10 * mm, "Home-Care Operations: SQL Analysis and Dashboard  |  synthetic data")
    canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
    canvas.linkURL(LIVE, (18 * mm, 8 * mm, 120 * mm, 13 * mm), relative=0)
    canvas.restoreState()


def main():
    res = json.loads((ROOT / "results" / "results.json").read_text())
    sql = sql_blocks()
    W = A4[0] - 36 * mm
    story = []

    # ---- cover / summary
    story += [P("Home-Care Operations: SQL Analysis and Dashboard", "title"),
              P("Visits, EVV punctuality, claims, denials and caregiver turnover for a fictional US home-care agency", "subtitle")]
    box = Table([[P("<b>Public dashboard (open in any browser, no login):</b>", "body")],
                 [Paragraph(link(LIVE), S["link"])],
                 [P(f"Code, SQL files and data: {link(REPO)}", "body")]],
                colWidths=[W])
    box.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 1.2, BLUE), ("BACKGROUND", (0, 0), (-1, -1), SOFT),
                             ("ALIGN", (0, 0), (-1, -1), "CENTER"), ("TOPPADDING", (0, 0), (-1, -1), 5),
                             ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    story += [box, Spacer(1, 6)]
    story += [grid([[P("<b>Prepared by</b>", "cell"), P("Md Ebney Sabit", "cell"), P("<b>Date</b>", "cell"), P("14 December 2026", "cell")],
                    [P("<b>Tools</b>", "cell"), P("PostgreSQL 16, Python, HTML/SVG/JavaScript, GitHub Pages", "cell"),
                     P("<b>Data period</b>", "cell"), P("1 Dec 2025 to 30 Nov 2026", "cell")]],
                   [24 * mm, 76 * mm, 24 * mm, W - 124 * mm], header=False, zebra=False)]

    story += [P("1. Summary", "h1"),
              P("No dataset was provided with this assignment, so I built a realistic one for the kind of back-office work a US "
                "home-care agency does every day: scheduling visits, checking EVV clock-ins, billing Medicaid and insurers, "
                "following up denied claims and keeping caregivers. The data was loaded into PostgreSQL, analysed with 11 SQL "
                "queries, and turned into an interactive dashboard that is published at the public link above."),
              P("<b>Important:</b> every row is synthetic. It was generated by <font face='Courier'>data/generate.py</font> with a "
                "fixed seed and some patterns planted on purpose (for example more missed visits in Pennsylvania). The value of "
                "the work is in the SQL and the dashboard, which find and measure those patterns; the numbers say nothing "
                "about any real agency.")]

    story += [P("2. Data model", "h1")]
    dm = [["payers", "4", "A payer: Medicaid managed care, Medicaid fee-for-service, private pay or LTC insurance", "payer_type"],
          ["caregivers", "460", "A caregiver", "state, hire_date, termination_date"],
          ["clients", "720", "A client receiving care", "state, payer_id, care_type, weekly_hours (authorised)"],
          ["visits", "119,606", "A scheduled visit", "status, scheduled_start, clock_in, clock_out, evv_verified"],
          ["claims", "6,982", "A monthly claim for one client", "billed_amount, status, denial_reason, paid_amount, paid_date"]]
    story += [grid([[P(f"<b>{h}</b>", "cell") for h in ("Table", "Rows", "What one row is", "Key columns")]]
                   + [[P(f"<font face='Courier'>{a}</font>", "cell"), P(b, "cell"), P(c, "cell"), P(f"<font face='Courier' size='7.6'>{d}</font>", "cell")]
                      for a, b, c, d in dm],
                   [22 * mm, 16 * mm, 62 * mm, W - 100 * mm], font=8.2)]
    story += [Spacer(1, 4), P("Relationships: clients and claims belong to a payer; visits link a client to a caregiver; there is "
                              "one claim per client per service month. The schema (<font face='Courier'>sql/01_schema.sql</font>) "
                              "adds primary and foreign keys, CHECK constraints (for example a completed visit must have "
                              "clock_out after clock_in) and indexes for the joins.", "small")]

    story += [P("3. Key findings", "h1")]
    story += bullets([
        "<b>Pennsylvania misses about twice as many visits</b> as the other states: 5.05% of scheduled visits against 2.4-2.7% (q03).",
        "<b>Weekend clock-ins are late about twice as often</b> as weekday ones: 13.8-18.2% against 6.9-10.5%; New Jersey is worst on both (q04).",
        "<b>Manual (unverified) EVV entries drive claim denials:</b> 4.0% denial rate when every visit is verified, 16.2% with one manual entry and "
        "29.7% with two or more. EVV mismatch is 55% of all denials, $1.03M of billed value (q06, q07).",
        "<b>Long-term care insurers pay slowest:</b> 46.6 days against 11.5 for private pay; $1.82M is pending, all under 90 days old (q05, q08).",
        "<b>Florida and Pennsylvania lose the most caregivers</b> (39.2% and 36.2% annual turnover) and also have the most clients receiving "
        "under 85% of their authorised hours (19.8% and 18.8%) (q09, q11).",
    ])
    story += [P("<b>Recommended actions</b> (if this were real data): coach the Pennsylvania caregivers flagged in q10 and add weekend "
                "back-up staff; make EVV capture mandatory in the mobile app before a visit can be closed; start LTC-insurance "
                "follow-up calls at day 30; and look at pay and scheduling in Florida and Pennsylvania, where turnover and "
                "under-served clients go together.")]

    # ---- dashboard
    story += [P("4. The dashboard", "h1"),
              P(f"Public link: {link(LIVE)}. It is a single static page hosted on GitHub Pages, so anyone can open it without "
                "signing in. What it offers:")]
    story += bullets([
        "<b>Filters</b> for state, payer type and month range. Every KPI and chart updates, except caregiver turnover, which only "
        "follows the state filter, as its card says.",
        "<b>9 KPI tiles</b>, a findings panel, <b>8 charts</b> (monthly trends, state comparisons, money by payer, EVV vs denials, denial "
        "reasons, turnover) and two year-end tables.",
        "<b>Hover tooltips</b> on every bar and a crosshair on the line charts; a <b>Table</b> button on each chart shows the same numbers as a table.",
        "Light and dark mode; colours checked for colour-blind separation; no chart library (hand-written SVG).",
        "<b>How the data gets there:</b> <font face='Courier'>sql/03_dashboard.sql</font> pre-aggregates visits, claims, denials and EVV "
        "groups by month, state and payer type (1,178 rows in total); the page adds those rows up in the browser when a filter changes.",
    ])
    img_w = W
    story += [Spacer(1, 4), Image(str(ROOT / "report/img/dashboard-top.png"), width=img_w, height=img_w * 1975 / 2560),
              P("Figure 1. Top of the dashboard: filters, KPI tiles, findings and monthly trends (all states, all payers, 12 months).", "small"),
              PageBreak(),
              Image(str(ROOT / "report/img/dashboard-charts.png"), width=img_w * 0.93, height=img_w * 0.93 * 2455 / 2560),
              P("Figure 2. The comparison charts and the year-end snapshot tables.", "small")]

    # ---- SQL
    story += [PageBreak(), P("5. SQL analysis", "h1"),
              P("The 11 queries below are in <font face='Courier'>sql/02_analysis.sql</font>. "
                "<font face='Courier'>scripts/run_analysis.py</font> runs them against PostgreSQL 16 and saves every result to "
                "<font face='Courier'>results/</font>; the tables below are those saved results, unedited. Each query ran in under "
                "100 ms. Techniques used: CTEs, joins, FILTER aggregates, CASE buckets, date and interval arithmetic, and window "
                "functions (LAG, rolling AVG, RANK with PARTITION BY, windowed MIN/MAX and SUM OVER ()).")]
    for n, (qid, code) in enumerate(sql.items(), 1):
        r = res[qid]
        why, reading = NOTES[qid]
        head = [P(f"Q{n}. {escape(r['title'])}", "h2"), P(f"<b>Question:</b> {why}", "small")]
        code_box = Table([[Preformatted(code, S["code"], maxLineLength=108, newLineChars="      ")]], colWidths=[W])
        code_box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F6F7F9")),
                                      ("BOX", (0, 0), (-1, -1), 0.5, LINE), ("LEFTPADDING", (0, 0), (-1, -1), 6),
                                      ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
        if qid == "q01_kpis":
            tbl = grid([["Metric", "Value"]] + [[c, fmt(v)] for c, v in zip(r["columns"], r["rows"][0])],
                       [60 * mm, 40 * mm], font=8)
            tbl.setStyle(TableStyle([("ALIGN", (1, 0), (1, -1), "RIGHT")]))
        else:
            tbl = result_table(r, W)
        story += [KeepTogether(head + [code_box]), Spacer(1, 4),
                  KeepTogether([P(f"Result ({len(r['rows'])} row{'s' if len(r['rows']) != 1 else ''}):", "small"), tbl,
                                Spacer(1, 3), P(f"<b>Reading:</b> {reading}", "body")])]

    # ---- method
    story += [P("6. Definitions, method and limitations", "h1")]
    story += bullets([
        "<b>Missed visit:</b> status 'Missed' (caregiver did not attend). Client cancellations are counted separately and not as missed.",
        "<b>Late clock-in:</b> EVV clock_in more than 15 minutes after scheduled_start, on completed visits.",
        "<b>Hours delivered:</b> clock_out minus clock_in on completed visits.",
        "<b>Denial rate:</b> denied claims / all claims. <b>Days to pay:</b> paid_date minus submitted_date, paid claims only. "
        "Receivables are measured as of 10 December 2026, so November 2026 claims are mostly still pending.",
        "<b>Turnover:</b> leavers in the year / average of start and end headcount. <b>Under-served:</b> average delivered hours over "
        "full weeks below 85% of authorised weekly hours (each client's first and last, partial, weeks are excluded).",
        "<b>Limitations:</b> the data is synthetic, so findings describe the planted patterns, not any real agency. There is no payroll, "
        "travel time or client-satisfaction data, which a real analysis would add.",
        "<b>Reproducibility:</b> the generator uses a fixed seed; running <font face='Courier'>data/generate.py</font> then "
        "<font face='Courier'>scripts/run_analysis.py</font> rebuilds every number in this report and on the dashboard.",
        "<b>AI use:</b> I built this project with help from Claude (Anthropic's AI assistant) and checked the results myself: the "
        "dashboard's KPI tiles match q01 exactly, and the charts' table views match the query outputs.",
    ])

    doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=17 * mm,
                            title="Home-Care Operations: SQL Analysis and Dashboard", author="Md Ebney Sabit",
                            subject="SQL analysis and interactive dashboard (synthetic data)")
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
