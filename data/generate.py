"""Generate a SYNTHETIC dataset for a fictional home-care agency in Bangladesh (Dec 2025 - Nov 2026).

Every row is made up. Patterns were planted on purpose so the SQL has something real to find:
  * caregivers travel home for Eid, so visits are missed far more often in the Eid holiday windows;
  * Chattogram misses more visits than the other cities;
  * Dhaka traffic makes caregivers late, worse on working days and in the monsoon (June-September);
  * app check-ins fail more often where mobile data is patchy (Sylhet, Khulna), and unverified
    check-ins get invoices rejected;
  * Sylhet and Khulna lose more caregivers, and clients miss visits while a replacement is found.
Eid dates are approximate (they depend on the moon sighting). Amounts are in Bangladeshi taka (BDT).

    python data/generate.py            # writes data/*.csv
"""
from __future__ import annotations

import csv
import random
from datetime import date, datetime, timedelta
from pathlib import Path

random.seed(20261214)
OUT = Path(__file__).parent
START, END = date(2025, 12, 1), date(2026, 11, 30)
AS_OF = date(2026, 12, 10)          # invoice status is as of this day

CITIES = {"Dhaka": 0.45, "Chattogram": 0.25, "Sylhet": 0.15, "Khulna": 0.15}
CITY_RATE = {"Dhaka": 230, "Chattogram": 210, "Sylhet": 190, "Khulna": 180}        # BDT per hour, attendant care
CITY_LEAVE = {"Dhaka": 0.22, "Chattogram": 0.24, "Sylhet": 0.36, "Khulna": 0.34}  # chance a caregiver leaves in the year
CITY_UNVERIFIED = {"Dhaka": 0.025, "Chattogram": 0.03, "Sylhet": 0.065, "Khulna": 0.06}
PAYERS = [  # payer_id, name, type, share of clients, rate multiplier, payment lag (days), base rejection
    (1, "Family (self-pay)", "Self-pay", 0.48, 1.00, (2, 14), 0.015),
    (2, "Family abroad (remittance-paid)", "Self-pay", 0.15, 1.05, (4, 20), 0.015),
    (3, "Corporate employee health plan", "Corporate plan", 0.22, 0.95, (20, 45), 0.04),
    (4, "Private health insurance", "Health insurance", 0.15, 0.90, (30, 70), 0.07),
]
CARE_TYPES = [("Elderly attendant care", 0.55, 1.00), ("Home nursing", 0.30, 1.60), ("Post-hospital care", 0.15, 1.35)]
HOLIDAYS = [  # date, name, kind. Eid windows are approximate.
    (date(2025, 12, 16), "Victory Day", "National"),
    (date(2025, 12, 25), "Christmas Day", "National"),
    (date(2026, 2, 21), "Shaheed Day", "National"),
    (date(2026, 3, 26), "Independence Day", "National"),
    (date(2026, 4, 14), "Pohela Boishakh", "National"),
    (date(2026, 5, 1), "May Day", "National"),
] + [(date(2026, 3, 18) + timedelta(days=i), "Eid ul-Fitr holidays", "Eid") for i in range(7)] \
  + [(date(2026, 5, 25) + timedelta(days=i), "Eid ul-Adha holidays", "Eid") for i in range(7)]
HOLIDAY_KIND = {d: k for d, _, k in HOLIDAYS}
INSURER_REASONS = ["Missing doctor's referral", "Policy limit exceeded", "Duplicate invoice", "Coverage lapsed"]
FAMILY_REASONS = ["Family disputed hours", "Duplicate invoice"]


def pick(weighted):
    r, acc = random.random(), 0.0
    for value, w in weighted:
        acc += w
        if r <= acc:
            return value
    return weighted[-1][0]


def rand_date(a: date, b: date) -> date:
    return a + timedelta(days=random.randint(0, (b - a).days))


def month_end(d: date) -> date:
    return date(d.year + (d.month == 12), d.month % 12 + 1, 1) - timedelta(days=1)


# --- caregivers -----------------------------------------------------------------------------------
caregivers = []
for n in range(1, 461):
    city = pick(list(CITIES.items()))
    hired = rand_date(date(2022, 1, 1), date(2025, 11, 30)) if n <= 380 else rand_date(START, date(2026, 10, 31))
    left = None
    if random.random() < CITY_LEAVE[city] and hired + timedelta(days=30) <= END:
        left = rand_date(max(hired + timedelta(days=30), START), END)
    caregivers.append(dict(caregiver_id=f"CG{n:04d}", city=city, hire_date=hired, termination_date=left,
                           role=pick([("Care attendant", 0.65), ("Nurse", 0.35)])))


def active_caregivers(city, d):
    return [c for c in caregivers if c["city"] == city and c["hire_date"] <= d
            and (c["termination_date"] is None or c["termination_date"] >= d)]


# --- clients --------------------------------------------------------------------------------------
clients = []
for n in range(1, 721):
    city = pick(list(CITIES.items()))
    started = rand_date(date(2023, 1, 1), date(2025, 11, 30)) if n <= 540 else rand_date(START, date(2026, 11, 15))
    ended = None
    if random.random() < 0.22 and started + timedelta(days=21) <= END:
        ended = rand_date(max(started + timedelta(days=21), START), END)
    clients.append(dict(client_id=f"CL{n:04d}", city=city, payer_id=pick([(p[0], p[3]) for p in PAYERS]),
                        care_type=pick([(c[0], c[1]) for c in CARE_TYPES]),
                        weekly_hours=random.choice([8, 12, 16, 24, 36, 48]), start_date=started, end_date=ended))

# --- visits ---------------------------------------------------------------------------------------
visits, vid = [], 0
for cl in clients:
    first, last = max(cl["start_date"], START), min(cl["end_date"] or END, END)
    if first > last:
        continue
    hours_per_visit = 4 if cl["weekly_hours"] <= 16 else random.choice([8, 12])
    per_week = max(1, round(cl["weekly_hours"] / hours_per_visit))
    days = sorted(random.sample(range(7), min(per_week, 7)))
    start_hour = random.choice([7, 8, 9, 10, 14, 20])
    pool = active_caregivers(cl["city"], first) or [c for c in caregivers if c["city"] == cl["city"]]
    primary = random.choice(pool)
    replaced_on = None
    d = first - timedelta(days=first.weekday())
    while d <= last:
        for wd in days:
            day = d + timedelta(days=wd)
            if day < first or day > last:
                continue
            vid += 1
            weekend = day.weekday() in (4, 5)                      # Friday and Saturday
            monsoon = 6 <= day.month <= 9
            cg = primary
            if primary["termination_date"] and primary["termination_date"] < day:
                cover = active_caregivers(cl["city"], day)
                if cover:
                    primary = cg = random.choice(cover)
                    replaced_on = day
            elif random.random() < 0.15:
                cover = active_caregivers(cl["city"], day)
                cg = random.choice(cover) if cover else primary
            kind = HOLIDAY_KIND.get(day)
            p_missed = (0.018 + (0.022 if cl["city"] == "Chattogram" else 0) + (0.006 if weekend else 0)
                        + (0.12 if kind == "Eid" else 0.01 if kind == "National" else 0)
                        + (0.08 if replaced_on and (day - replaced_on).days < 14 else 0))
            r = random.random()
            status = "Missed" if r < p_missed else "Cancelled by family" if r < p_missed + 0.025 else "Completed"
            sched = datetime.combine(day, datetime.min.time()) + timedelta(hours=start_hour)
            check_in = check_out = verified = None
            if status == "Completed":
                p_late = (0.05 + (0.08 if cl["city"] == "Dhaka" else 0) + (0.03 if not weekend else 0)
                          + (0.05 if monsoon else 0))
                delay = random.randint(16, 90) if random.random() < p_late else random.randint(-10, 14)
                check_in = sched + timedelta(minutes=delay)
                worked = hours_per_visit * 60 - max(0, delay) + random.randint(-10, 10)
                check_out = check_in + timedelta(minutes=max(60, worked))
                verified = random.random() > CITY_UNVERIFIED[cl["city"]]
            visits.append(dict(visit_id=vid, client_id=cl["client_id"], caregiver_id=cg["caregiver_id"],
                               visit_date=day, scheduled_start=sched, scheduled_hours=hours_per_visit, status=status,
                               check_in=check_in, check_out=check_out, checkin_verified=verified))
        d += timedelta(days=7)

# --- invoices (one per client per service month) --------------------------------------------------
agg = {}
for v in visits:
    if v["status"] == "Completed":
        a = agg.setdefault((v["client_id"], v["visit_date"].replace(day=1)), [0.0, 0])
        a[0] += (v["check_out"] - v["check_in"]).total_seconds() / 3600
        a[1] += 0 if v["checkin_verified"] else 1
client_by_id = {c["client_id"]: c for c in clients}
payer_by_id = {p[0]: p for p in PAYERS}
care_mult = {c[0]: c[2] for c in CARE_TYPES}
invoices = []
for n, ((client_id, month), (hours, unverified)) in enumerate(sorted(agg.items()), 1):
    cl = client_by_id[client_id]
    payer = payer_by_id[cl["payer_id"]]
    hours = round(hours, 2)
    billed = round(hours * CITY_RATE[cl["city"]] * care_mult[cl["care_type"]] * payer[4], 2)
    submitted = month_end(month) + timedelta(days=random.randint(2, 10))
    self_pay = payer[2] == "Self-pay"
    p_reject = payer[6] + min(0.30, (0.05 if self_pay else 0.12) * unverified)
    status, reason, paid, paid_date = "Paid", None, None, None
    if random.random() < p_reject:
        status = "Rejected"
        if unverified and random.random() < 0.7:
            reason = "Check-in not verified"
        else:
            reason = random.choice(FAMILY_REASONS if self_pay else INSURER_REASONS)
    else:
        paid_date = submitted + timedelta(days=random.randint(*payer[5]))
        if paid_date > AS_OF:
            status, paid_date = "Pending", None
        else:
            paid = billed if random.random() > 0.08 else round(billed * random.uniform(0.85, 0.98), 2)
    invoices.append(dict(invoice_id=f"INV{n:06d}", client_id=client_id, payer_id=cl["payer_id"], service_month=month,
                         billed_hours=hours, billed_amount=billed, submitted_date=submitted, status=status,
                         rejection_reason=reason, paid_amount=paid, paid_date=paid_date))


# --- raw client registrations: the messy source that the SQL ETL step cleans into `clients` ----------
CITY_SPELLINGS = {"Dhaka": ["Dhaka", "dhaka", " Dhaka ", "DHAKA", "Dhaka City"],
                  "Chattogram": ["Chattogram", "Chittagong", "CTG", "chattogram "],
                  "Sylhet": ["Sylhet", "sylhet", "SYLHET "], "Khulna": ["Khulna", "khulna", " KHULNA"]}
raw = []
for c in clients:
    care = c["care_type"]
    if random.random() < 0.10:
        care = random.choice([care.lower(), " " + care, care.upper() + " "])
    reg = datetime.combine(c["start_date"], datetime.min.time()) - timedelta(days=random.randint(1, 10), hours=random.randint(0, 20))
    row = dict(client_id=c["client_id"], city_raw=random.choice(CITY_SPELLINGS[c["city"]]), payer_id=c["payer_id"],
               care_type_raw=care, weekly_hours=c["weekly_hours"], start_date=c["start_date"], end_date=c["end_date"],
               registered_at=reg)
    raw.append(row)
    if random.random() < 0.05:                                     # the same client registered twice
        dup = dict(row, city_raw=random.choice(CITY_SPELLINGS[c["city"]]),
                   registered_at=reg + timedelta(hours=random.randint(1, 72)))
        raw.append(dup)
for k in range(1, 17):                                             # rows the ETL must reject
    problem = k % 4
    raw.append(dict(client_id=f"CL9{k:03d}",
                    city_raw=None if problem == 0 else random.choice(["Cumilla", "Rajshahi"]) if problem == 1 else "Dhaka",
                    payer_id=None if problem == 2 else 1, care_type_raw="Elderly attendant care",
                    weekly_hours=0 if problem == 3 else 12, start_date=rand_date(START, END), end_date=None,
                    registered_at=datetime.combine(rand_date(START, END), datetime.min.time()) + timedelta(hours=11)))
raw.sort(key=lambda r: r["registered_at"])
for i, r in enumerate(raw, 1):
    r["reg_no"] = i

# --- family feedback (free text) for the text-analytics queries ------------------------------------
stats = {}
for v in visits:
    s = stats.setdefault((v["client_id"], v["visit_date"].replace(day=1)), {"late": 0, "missed": 0, "eid": 0, "cgs": set()})
    s["cgs"].add(v["caregiver_id"])
    if v["status"] == "Missed":
        s["missed"] += 1
        s["eid"] += HOLIDAY_KIND.get(v["visit_date"]) == "Eid"
    elif v["status"] == "Completed" and v["check_in"] > v["scheduled_start"] + timedelta(minutes=15):
        s["late"] += 1
inv_status = {(i["client_id"], i["service_month"]): i["status"] for i in invoices}
POS = ["The caregiver is very caring and kind with my mother.", "Always on time and very professional.",
       "My father is happy with the nurse. Thank you.", "Good service, the attendant is helpful.",
       "Excellent care after the operation.", "The nurse is skilled and polite. We recommend this service."]
NEUTRAL = ["Service is okay.", "Average experience this month.", "No comments."]
LATE = ["The caregiver comes late almost every day because of traffic.", "The attendant arrived one hour late again.",
        "Please make sure the nurse comes on time, she is often late."]
ABSENT = ["Nobody came on two days and no one informed us.", "The attendant was absent without notice.",
          "The caregiver did not come and we had to stay home from work."]
EID = ["The caregiver went home for Eid and no replacement came.", "During Eid nobody came for three days."]
CHANGES = ["Too many changes of caregiver this month.", "The new attendant does not know my mother's routine."]
BILLING = ["The invoice had wrong hours.", "Billing is confusing and the amount was wrong."]
feedback = []
for (cid, month), s in sorted(stats.items()):
    if random.random() > 0.35:
        continue
    parts, neg = [], 0
    if s["eid"] and random.random() < 0.8:
        parts.append(random.choice(EID)); neg += 1
    elif s["missed"] >= 2 and random.random() < 0.7:
        parts.append(random.choice(ABSENT)); neg += 1
    if s["late"] >= 3 and random.random() < 0.7:
        parts.append(random.choice(LATE)); neg += 1
    if len(s["cgs"]) >= 4 and random.random() < 0.6:
        parts.append(random.choice(CHANGES)); neg += 1
    if inv_status.get((cid, month)) == "Rejected" and random.random() < 0.6:
        parts.append(random.choice(BILLING)); neg += 1
    neutral = False
    if not parts:
        neutral = random.random() < 0.15
        parts.append(random.choice(NEUTRAL if neutral else POS))
    elif random.random() < 0.3:
        parts.insert(0, random.choice(POS))
    rating = 3 if neutral else max(1, min(5, round(4.7 - 1.3 * neg + random.gauss(0, 0.5))))
    feedback.append(dict(client_id=cid, submitted_date=month_end(month) + timedelta(days=random.randint(1, 7)),
                         rating=rating, comment=" ".join(parts)))
for i, f in enumerate(feedback, 1):
    f["feedback_id"] = i


def write(name, rows, cols):
    with open(OUT / f"{name}.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in rows:
            w.writerow(["" if r[c] is None else r[c].isoformat(sep=" ") if isinstance(r[c], datetime)
                        else r[c].isoformat() if isinstance(r[c], date) else r[c] for c in cols])
    print(f"{name:11s} {len(rows):7,d} rows")


write("payers", [dict(payer_id=p[0], payer_name=p[1], payer_type=p[2]) for p in PAYERS], ["payer_id", "payer_name", "payer_type"])
write("holidays", [dict(holiday_date=d, holiday_name=n, holiday_kind=k) for d, n, k in HOLIDAYS],
      ["holiday_date", "holiday_name", "holiday_kind"])
write("caregivers", caregivers, ["caregiver_id", "city", "hire_date", "termination_date", "role"])
write("visits", visits, ["visit_id", "client_id", "caregiver_id", "visit_date", "scheduled_start", "scheduled_hours",
                         "status", "check_in", "check_out", "checkin_verified"])
write("invoices", invoices, ["invoice_id", "client_id", "payer_id", "service_month", "billed_hours", "billed_amount",
                             "submitted_date", "status", "rejection_reason", "paid_amount", "paid_date"])
write("raw_client_registrations", raw, ["reg_no", "client_id", "city_raw", "payer_id", "care_type_raw", "weekly_hours",
                                        "start_date", "end_date", "registered_at"])
write("feedback", feedback, ["feedback_id", "client_id", "submitted_date", "rating", "comment"])
