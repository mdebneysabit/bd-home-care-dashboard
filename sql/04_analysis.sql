-- Bangladesh home-care operations: analysis queries (PostgreSQL 16)
-- Grouped by the CSE 438 Business Intelligence topics. "-- name: <id> | <title>" marks each query;
-- scripts/run_analysis.py runs them in order and saves results/<id>.csv. Data are synthetic, amounts in BDT,
-- and "today" for receivables is 2026-12-10.


-- section: A. Data quality and ETL (Lessons 3, 7)

-- name: a1_raw_quality_profile | Data-quality profile of the raw registration data (before ETL)
SELECT count(*)                                                                       AS raw_rows,
       count(DISTINCT upper(trim(client_id)))                                         AS distinct_clients,
       count(*) - count(DISTINCT upper(trim(client_id)))                              AS duplicate_rows,
       count(DISTINCT city_raw)                                                       AS city_spellings,
       count(*) FILTER (WHERE city_raw IS NULL)                                       AS missing_city,
       count(*) FILTER (WHERE payer_id IS NULL)                                       AS missing_payer,
       count(*) FILTER (WHERE weekly_hours NOT BETWEEN 1 AND 84)                      AS bad_weekly_hours,
       count(*) FILTER (WHERE care_type_raw <> trim(care_type_raw)
                           OR care_type_raw NOT IN ('Elderly attendant care', 'Home nursing', 'Post-hospital care')) AS messy_care_type
FROM raw_client_registrations;

-- name: a2_city_standardisation | How the ETL mapped raw city spellings to standard names
SELECT coalesce('"' || r.city_raw || '"', '(missing)') AS raw_spelling,
       coalesce(c.city, '(rejected)')                 AS standard_city,
       count(*)                           AS raw_rows
FROM raw_client_registrations r
LEFT JOIN clients c ON c.client_id = upper(trim(r.client_id))
GROUP BY r.city_raw, c.city
ORDER BY c.city NULLS LAST, raw_rows DESC;

-- name: a3_etl_outcome | ETL outcome: rows loaded, merged as duplicates and rejected (with reason)
SELECT 'Loaded into clients' AS outcome, count(*) AS rows FROM clients
UNION ALL
SELECT 'Merged (duplicate registration)',
       (SELECT count(*) FROM raw_client_registrations) - (SELECT count(*) FROM clients) - (SELECT count(*) FROM etl_rejects)
UNION ALL
SELECT 'Rejected: ' || reason, count(*) FROM etl_rejects GROUP BY reason
ORDER BY rows DESC;


-- section: B. KPIs and performance measurement (Lesson 9)

-- name: b1_kpis | Headline KPIs for the year
WITH v AS (
    SELECT count(*)                                              AS visits_scheduled,
           count(*) FILTER (WHERE status = 'Completed')          AS visits_completed,
           count(*) FILTER (WHERE status = 'Missed')             AS visits_missed,
           sum(extract(epoch FROM check_out - check_in) / 3600)  AS hours_delivered,
           count(*) FILTER (WHERE check_in > scheduled_start + interval '15 minutes') AS late_check_ins,
           count(DISTINCT client_id)                             AS clients_served,
           count(DISTINCT caregiver_id)                          AS caregivers_active
    FROM visits
), i AS (
    SELECT sum(billed_amount) AS billed, sum(paid_amount) AS collected,
           count(*) FILTER (WHERE status = 'Rejected')::numeric / count(*) AS rejection_rate,
           avg(paid_date - submitted_date) FILTER (WHERE status = 'Paid')  AS avg_days_to_pay
    FROM invoices
)
SELECT v.clients_served, v.caregivers_active, v.visits_scheduled,
       round(100.0 * v.visits_completed / v.visits_scheduled, 1)   AS completion_rate_pct,
       round(100.0 * v.visits_missed / v.visits_scheduled, 2)      AS missed_rate_pct,
       round(v.hours_delivered)                                    AS hours_delivered,
       round(100.0 * v.late_check_ins / v.visits_completed, 1)     AS late_check_in_pct,
       round(i.billed)                                             AS billed_bdt,
       round(i.collected)                                          AS collected_bdt,
       round(100 * i.rejection_rate, 1)                            AS rejection_rate_pct,
       round(i.avg_days_to_pay, 1)                                 AS avg_days_to_pay
FROM v, i;

-- name: b2_kpi_scorecard | KPI scorecard by city against targets
WITH k AS (
    SELECT c.city,
           100.0 * avg(fv.is_missed)                                                    AS missed_pct,
           100.0 * sum(fv.is_late) / nullif(sum(fv.is_completed), 0)                     AS late_pct,
           100.0 * count(*) FILTER (WHERE fv.checkin_verified = false) / nullif(sum(fv.is_completed), 0) AS unverified_pct
    FROM dw.fact_visit fv JOIN dw.dim_city c USING (city_key)
    GROUP BY c.city
), r AS (
    SELECT c.city, 100.0 * avg(fi.is_rejected) AS rejected_pct
    FROM dw.fact_invoice fi JOIN dw.dim_city c USING (city_key)
    GROUP BY c.city
)
SELECT k.city,
       round(missed_pct, 2)  AS missed_pct,     CASE WHEN missed_pct     <= 3  THEN 'On target' WHEN missed_pct     <= 4  THEN 'Watch' ELSE 'Off target' END AS missed_status,
       round(late_pct, 1)    AS late_pct,       CASE WHEN late_pct       <= 10 THEN 'On target' WHEN late_pct       <= 15 THEN 'Watch' ELSE 'Off target' END AS late_status,
       round(unverified_pct, 1) AS unverified_pct, CASE WHEN unverified_pct <= 3 THEN 'On target' WHEN unverified_pct <= 5 THEN 'Watch' ELSE 'Off target' END AS checkin_status,
       round(rejected_pct, 1) AS rejected_pct,  CASE WHEN rejected_pct   <= 5  THEN 'On target' WHEN rejected_pct   <= 8  THEN 'Watch' ELSE 'Off target' END AS rejection_status
FROM k JOIN r USING (city)
ORDER BY k.city;

-- name: b3_monthly_trend | Monthly hours with month-over-month change and 3-month rolling average
WITH m AS (
    SELECT date_trunc('month', visit_date)::date                     AS month,
           count(*)                                                  AS scheduled,
           count(*) FILTER (WHERE status = 'Missed')                 AS missed,
           round(sum(extract(epoch FROM check_out - check_in) / 3600)) AS hours
    FROM visits
    GROUP BY 1
)
SELECT to_char(month, 'YYYY-MM')                                     AS month,
       scheduled,
       round(100.0 * missed / scheduled, 2)                          AS missed_rate_pct,
       hours,
       round(100.0 * (hours - lag(hours) OVER w) / lag(hours) OVER w, 1) AS hours_mom_pct,
       round(avg(hours) OVER (w ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)) AS hours_3m_avg
FROM m
WINDOW w AS (ORDER BY month)
ORDER BY month;


-- section: C. Operations analysis (descriptive analytics)

-- name: c1_holiday_effect | Missed-visit rate by type of day (Bangladesh calendar)
SELECT CASE WHEN h.holiday_kind = 'Eid'      THEN '1 Eid holidays'
            WHEN h.holiday_kind = 'National' THEN '2 Other public holidays'
            WHEN extract(isodow FROM v.visit_date) IN (5, 6) THEN '3 Weekend (Fri-Sat)'
            ELSE '4 Working day' END                                              AS day_type,
       count(*)                                                                   AS visits,
       count(*) FILTER (WHERE v.status = 'Missed')                                AS missed,
       round(100.0 * count(*) FILTER (WHERE v.status = 'Missed') / count(*), 2)   AS missed_rate_pct
FROM visits v
LEFT JOIN holidays h ON h.holiday_date = v.visit_date
GROUP BY 1
ORDER BY 1;

-- name: c2_missed_by_city | Missed-visit rate by city: Eid holidays vs other days
SELECT c.city,
       count(*)                                                                                   AS visits,
       round(100.0 * count(*) FILTER (WHERE v.status = 'Missed') / count(*), 2)                   AS missed_rate_pct,
       round(100.0 * count(*) FILTER (WHERE v.status = 'Missed' AND h.holiday_kind IS DISTINCT FROM 'Eid')
                   / count(*) FILTER (WHERE h.holiday_kind IS DISTINCT FROM 'Eid'), 2)           AS other_days_pct,
       round(100.0 * count(*) FILTER (WHERE v.status = 'Missed' AND h.holiday_kind = 'Eid')
                   / nullif(count(*) FILTER (WHERE h.holiday_kind = 'Eid'), 0), 2)               AS eid_days_pct
FROM visits v
JOIN clients c USING (client_id)
LEFT JOIN holidays h ON h.holiday_date = v.visit_date
GROUP BY c.city
ORDER BY missed_rate_pct DESC;

-- name: c3_late_by_city | Late check-ins (more than 15 minutes) by city: monsoon vs rest of year, working days vs weekend
SELECT c.city,
       round(100.0 * count(*) FILTER (WHERE v.check_in > v.scheduled_start + interval '15 minutes') / count(*), 1) AS late_pct,
       round(100.0 * count(*) FILTER (WHERE v.check_in > v.scheduled_start + interval '15 minutes' AND extract(month FROM v.visit_date) BETWEEN 6 AND 9)
                   / count(*) FILTER (WHERE extract(month FROM v.visit_date) BETWEEN 6 AND 9), 1)                   AS monsoon_pct,
       round(100.0 * count(*) FILTER (WHERE v.check_in > v.scheduled_start + interval '15 minutes' AND extract(month FROM v.visit_date) NOT BETWEEN 6 AND 9)
                   / count(*) FILTER (WHERE extract(month FROM v.visit_date) NOT BETWEEN 6 AND 9), 1)               AS rest_of_year_pct,
       round(100.0 * count(*) FILTER (WHERE v.check_in > v.scheduled_start + interval '15 minutes' AND extract(isodow FROM v.visit_date) NOT IN (5, 6))
                   / count(*) FILTER (WHERE extract(isodow FROM v.visit_date) NOT IN (5, 6)), 1)                   AS working_day_pct,
       round(100.0 * count(*) FILTER (WHERE v.check_in > v.scheduled_start + interval '15 minutes' AND extract(isodow FROM v.visit_date) IN (5, 6))
                   / count(*) FILTER (WHERE extract(isodow FROM v.visit_date) IN (5, 6)), 1)                       AS weekend_pct
FROM visits v
JOIN clients c USING (client_id)
WHERE v.status = 'Completed'
GROUP BY c.city
ORDER BY late_pct DESC;

-- name: c4_caregiver_turnover | Caregiver turnover by city over the year
WITH base AS (
    SELECT city,
           count(*) FILTER (WHERE hire_date <= date '2025-12-01'
                              AND (termination_date IS NULL OR termination_date >= date '2025-12-01')) AS headcount_start,
           count(*) FILTER (WHERE hire_date <= date '2026-11-30'
                              AND (termination_date IS NULL OR termination_date > date '2026-11-30'))  AS headcount_end,
           count(*) FILTER (WHERE termination_date BETWEEN date '2025-12-01' AND date '2026-11-30')     AS leavers,
           count(*) FILTER (WHERE hire_date BETWEEN date '2025-12-01' AND date '2026-11-30')            AS hires
    FROM caregivers
    GROUP BY city
)
SELECT city, headcount_start, hires, leavers, headcount_end,
       round(100.0 * leavers / ((headcount_start + headcount_end) / 2.0), 1) AS annual_turnover_pct
FROM base
ORDER BY annual_turnover_pct DESC;

-- name: c5_caregiver_reliability | Caregivers with the most missed visits (at least 100 visits), ranked
WITH per AS (
    SELECT v.caregiver_id, g.city,
           count(*)                                         AS visits,
           count(*) FILTER (WHERE v.status = 'Missed')      AS missed
    FROM visits v
    JOIN caregivers g USING (caregiver_id)
    GROUP BY v.caregiver_id, g.city
    HAVING count(*) >= 100
)
SELECT caregiver_id, city, visits, missed,
       round(100.0 * missed / visits, 1)                                   AS missed_rate_pct,
       rank() OVER (ORDER BY missed::numeric / visits DESC)                AS rank_overall,
       rank() OVER (PARTITION BY city ORDER BY missed::numeric / visits DESC) AS rank_in_city
FROM per
ORDER BY rank_overall
LIMIT 10;

-- name: c6_under_served_clients | Clients receiving less than 85% of their agreed weekly hours
-- Full weeks only: each client's first and last week are partial, so they are left out.
WITH weekly AS (
    SELECT v.client_id,
           date_trunc('week', v.visit_date)                                      AS week,
           sum(extract(epoch FROM v.check_out - v.check_in) / 3600)              AS hours,
           min(date_trunc('week', v.visit_date)) OVER (PARTITION BY v.client_id) AS first_week,
           max(date_trunc('week', v.visit_date)) OVER (PARTITION BY v.client_id) AS last_week
    FROM visits v
    WHERE v.status = 'Completed'
    GROUP BY v.client_id, date_trunc('week', v.visit_date)
), per_client AS (
    SELECT c.client_id, c.city, c.weekly_hours, avg(w.hours) AS delivered
    FROM clients c
    JOIN weekly w USING (client_id)
    WHERE w.week > w.first_week AND w.week < w.last_week
    GROUP BY c.client_id, c.city, c.weekly_hours
)
SELECT city,
       count(*)                                                                    AS clients,
       count(*) FILTER (WHERE delivered < 0.85 * weekly_hours)                     AS under_served,
       round(100.0 * count(*) FILTER (WHERE delivered < 0.85 * weekly_hours) / count(*), 1) AS under_served_pct
FROM per_client
GROUP BY city
ORDER BY under_served_pct DESC;


-- section: D. Revenue cycle (billing and collection)

-- name: d1_invoices_by_payer | Invoice outcomes and collection by payer type
SELECT p.payer_type,
       count(*)                                                                    AS invoices,
       round(sum(i.billed_amount))                                                 AS billed_bdt,
       round(sum(i.paid_amount))                                                   AS collected_bdt,
       round(100.0 * count(*) FILTER (WHERE i.status = 'Rejected') / count(*), 1)  AS rejection_rate_pct,
       round(avg(i.paid_date - i.submitted_date) FILTER (WHERE i.status = 'Paid'), 1) AS avg_days_to_pay,
       round(sum(i.billed_amount) FILTER (WHERE i.status = 'Pending'))             AS pending_bdt
FROM invoices i
JOIN payers p USING (payer_id)
GROUP BY p.payer_type
ORDER BY billed_bdt DESC;

-- name: d2_rejection_reasons | Why invoices are rejected
SELECT rejection_reason,
       count(*)                                              AS rejected_invoices,
       round(sum(billed_amount))                             AS rejected_bdt,
       round(100.0 * count(*) / sum(count(*)) OVER (), 1)    AS share_pct
FROM invoices
WHERE status = 'Rejected'
GROUP BY rejection_reason
ORDER BY rejected_invoices DESC;

-- name: d3_checkin_vs_rejection | Do unverified app check-ins lead to rejected invoices?
WITH month_checkins AS (
    SELECT client_id, date_trunc('month', visit_date)::date AS service_month,
           count(*) FILTER (WHERE checkin_verified = false) AS unverified
    FROM visits WHERE status = 'Completed'
    GROUP BY 1, 2
)
SELECT CASE WHEN m.unverified = 0 THEN 'All check-ins verified'
            WHEN m.unverified = 1 THEN '1 unverified check-in'
            ELSE '2 or more unverified' END                    AS checkin_group,
       count(*)                                               AS invoices,
       round(100.0 * count(*) FILTER (WHERE i.status = 'Rejected') / count(*), 1) AS rejection_rate_pct
FROM invoices i
JOIN month_checkins m USING (client_id, service_month)
GROUP BY 1
ORDER BY min(m.unverified);

-- name: d4_receivables_aging | Receivables aging (pending invoices, as of 2026-12-10)
SELECT CASE WHEN age <= 30 THEN '0-30 days' WHEN age <= 60 THEN '31-60 days'
            WHEN age <= 90 THEN '61-90 days' ELSE 'Over 90 days' END AS age_bucket,
       count(*)                                                      AS pending_invoices,
       round(sum(billed_amount))                                     AS pending_bdt
FROM (SELECT billed_amount, date '2026-12-10' - submitted_date AS age FROM invoices WHERE status = 'Pending') p
GROUP BY 1
ORDER BY min(age);


-- section: E. Statistical modelling (Lessons 5-6)

-- name: e1_descriptive_stats | Descriptive statistics of the monthly invoice amount (BDT) by city
SELECT c.city,
       count(*)                                                                   AS n,
       round(avg(i.billed_amount))                                                AS mean,
       round(percentile_cont(0.5) WITHIN GROUP (ORDER BY i.billed_amount)::numeric) AS median,
       round(mode() WITHIN GROUP (ORDER BY round(i.billed_amount, -3)))           AS mode_nearest_1000,
       round(stddev_samp(i.billed_amount))                                        AS sd,
       round(100 * stddev_samp(i.billed_amount) / avg(i.billed_amount), 1)        AS cv_pct,
       round(percentile_cont(0.25) WITHIN GROUP (ORDER BY i.billed_amount)::numeric) AS q1,
       round(percentile_cont(0.75) WITHIN GROUP (ORDER BY i.billed_amount)::numeric) AS q3,
       round((percentile_cont(0.75) WITHIN GROUP (ORDER BY i.billed_amount)
            - percentile_cont(0.25) WITHIN GROUP (ORDER BY i.billed_amount))::numeric) AS iqr,
       round((3 * (avg(i.billed_amount) - percentile_cont(0.5) WITHIN GROUP (ORDER BY i.billed_amount))
              / stddev_samp(i.billed_amount))::numeric, 2)                       AS pearson_skew
FROM invoices i
JOIN clients c USING (client_id)
GROUP BY c.city
ORDER BY mean DESC;

-- name: e2_iqr_outliers | Outlier invoices by care type (Tukey fences: below Q1 - 1.5 IQR or above Q3 + 1.5 IQR)
WITH q AS (
    SELECT c.care_type,
           percentile_cont(0.25) WITHIN GROUP (ORDER BY i.billed_amount) AS q1,
           percentile_cont(0.75) WITHIN GROUP (ORDER BY i.billed_amount) AS q3
    FROM invoices i JOIN clients c USING (client_id)
    GROUP BY c.care_type
)
SELECT q.care_type,
       round((q.q1 - 1.5 * (q.q3 - q.q1))::numeric)                              AS lower_fence,
       round((q.q3 + 1.5 * (q.q3 - q.q1))::numeric)                              AS upper_fence,
       count(*)                                                                  AS invoices,
       count(*) FILTER (WHERE i.billed_amount > q.q3 + 1.5 * (q.q3 - q.q1))      AS high_outliers,
       count(*) FILTER (WHERE i.billed_amount < q.q1 - 1.5 * (q.q3 - q.q1))      AS low_outliers,
       round(max(i.billed_amount))                                               AS max_invoice
FROM invoices i
JOIN clients c USING (client_id)
JOIN q USING (care_type)
GROUP BY q.care_type, q.q1, q.q3
ORDER BY q.care_type;

-- name: e3_price_regression | Simple linear regression: invoice amount on billed hours, by care type
SELECT c.care_type,
       count(*)                                                    AS n,
       round(corr(i.billed_amount, i.billed_hours)::numeric, 3)    AS correlation_r,
       round(regr_slope(i.billed_amount, i.billed_hours)::numeric, 1)     AS slope_bdt_per_hour,
       round(regr_intercept(i.billed_amount, i.billed_hours)::numeric, 0) AS intercept_bdt,
       round(regr_r2(i.billed_amount, i.billed_hours)::numeric, 3)        AS r_squared
FROM invoices i
JOIN clients c USING (client_id)
GROUP BY c.care_type
ORDER BY slope_bdt_per_hour DESC;

-- name: e4_continuity_correlation | Continuity of care: caregivers per client-month vs missed visits
WITH cm AS (
    SELECT client_id, date_trunc('month', visit_date) AS month,
           count(DISTINCT caregiver_id)                 AS caregivers,
           count(*) FILTER (WHERE status = 'Missed')    AS missed,
           count(*)                                     AS visits
    FROM visits
    GROUP BY 1, 2
    HAVING count(*) >= 4
)
SELECT 'All client-months'                                    AS scope,
       count(*)                                               AS client_months,
       round(corr(caregivers, missed)::numeric, 3)            AS r_caregivers_vs_missed,
       round(regr_slope(missed, caregivers)::numeric, 3)      AS extra_missed_per_extra_caregiver,
       round(avg(missed) FILTER (WHERE caregivers <= 2), 2)   AS avg_missed_1_2_caregivers,
       round(avg(missed) FILTER (WHERE caregivers >= 4), 2)   AS avg_missed_4plus_caregivers
FROM cm;


-- section: F. Data warehouse and OLAP (Lessons 7-8)

-- name: f1_rollup_fiscal | Roll-up: hours and billing by Bangladesh fiscal year > fiscal quarter > month (with subtotals)
SELECT CASE WHEN GROUPING(d.fiscal_year) = 1 THEN 'All years' ELSE d.fiscal_year END          AS fiscal_year,
       CASE WHEN GROUPING(d.fiscal_quarter) = 1 THEN '(all)' ELSE d.fiscal_quarter END   AS fiscal_quarter,
       CASE WHEN GROUPING(d.year_month) = 1 THEN '(subtotal)' ELSE d.year_month END                     AS month,
       round(sum(fv.hours_delivered))                                                         AS hours,
       round(100.0 * avg(fv.is_missed), 2)                                                    AS missed_pct
FROM dw.fact_visit fv
JOIN dw.dim_date d USING (date_key)
GROUP BY ROLLUP (d.fiscal_year, d.fiscal_quarter, d.year_month)
ORDER BY GROUPING(d.fiscal_year), d.fiscal_year, GROUPING(d.fiscal_quarter), d.fiscal_quarter,
         GROUPING(d.year_month), d.year_month;

-- name: f2_cube_city_payer | Cube: billed amount (BDT lakh) by city x payer type with every subtotal
SELECT coalesce(c.city, 'All cities')                 AS city,
       coalesce(p.payer_type, 'All payers')           AS payer_type,
       round(sum(fi.billed_amount) / 100000, 1)        AS billed_lakh,
       round(100.0 * avg(fi.is_rejected), 1)           AS rejected_pct
FROM dw.fact_invoice fi
JOIN dw.dim_city c USING (city_key)
JOIN dw.dim_payer p USING (payer_key)
GROUP BY CUBE (c.city, p.payer_type)
ORDER BY GROUPING(c.city), c.city, GROUPING(p.payer_type), p.payer_type;

-- name: f3_slice_dice | Slice (Dhaka) and dice (monsoon vs dry season, by care type): late check-ins
SELECT cl.care_type,
       CASE WHEN d.is_monsoon THEN 'Monsoon (Jun-Sep)' ELSE 'Dry season' END     AS season,
       sum(fv.is_completed)                                                     AS completed_visits,
       round(100.0 * sum(fv.is_late) / sum(fv.is_completed), 1)                 AS late_pct,
       round(avg(fv.minutes_late) FILTER (WHERE fv.is_late = 1))                AS avg_minutes_late
FROM dw.fact_visit fv
JOIN dw.dim_date d      USING (date_key)
JOIN dw.dim_city c      USING (city_key)
JOIN dw.dim_client cl   USING (client_key)
WHERE c.city = 'Dhaka' AND fv.is_completed = 1
GROUP BY cl.care_type, d.is_monsoon
ORDER BY cl.care_type, season;

-- name: f4_pivot_seasons | Pivot: late check-in % by city (rows) and the six Bangla seasons (columns)
SELECT c.city,
       round(100.0 * sum(fv.is_late) FILTER (WHERE d.bangla_season LIKE 'Sheet%')   / sum(fv.is_completed) FILTER (WHERE d.bangla_season LIKE 'Sheet%'), 1)   AS sheet_winter,
       round(100.0 * sum(fv.is_late) FILTER (WHERE d.bangla_season LIKE 'Basanta%') / sum(fv.is_completed) FILTER (WHERE d.bangla_season LIKE 'Basanta%'), 1) AS basanta_spring,
       round(100.0 * sum(fv.is_late) FILTER (WHERE d.bangla_season LIKE 'Grisma%')  / sum(fv.is_completed) FILTER (WHERE d.bangla_season LIKE 'Grisma%'), 1)  AS grisma_summer,
       round(100.0 * sum(fv.is_late) FILTER (WHERE d.bangla_season LIKE 'Barsha%')  / sum(fv.is_completed) FILTER (WHERE d.bangla_season LIKE 'Barsha%'), 1)  AS barsha_monsoon,
       round(100.0 * sum(fv.is_late) FILTER (WHERE d.bangla_season LIKE 'Sarat%')   / sum(fv.is_completed) FILTER (WHERE d.bangla_season LIKE 'Sarat%'), 1)   AS sarat_autumn,
       round(100.0 * sum(fv.is_late) FILTER (WHERE d.bangla_season LIKE 'Hemanta%') / sum(fv.is_completed) FILTER (WHERE d.bangla_season LIKE 'Hemanta%'), 1) AS hemanta_late_autumn
FROM dw.fact_visit fv
JOIN dw.dim_date d USING (date_key)
JOIN dw.dim_city c USING (city_key)
WHERE fv.is_completed = 1
GROUP BY c.city
ORDER BY c.city;


-- section: G. Data mining: segmentation (Lessons 13-14)

-- name: g1_rfm_segments | RFM client segmentation (Recency, Frequency, Monetary) with NTILE quintiles
WITH base AS (
    SELECT c.client_id,
           date '2026-11-30' - max(v.visit_date) FILTER (WHERE v.status = 'Completed') AS recency_days,
           count(*) FILTER (WHERE v.status = 'Completed')                             AS frequency,
           coalesce((SELECT sum(paid_amount) FROM invoices i WHERE i.client_id = c.client_id), 0) AS monetary
    FROM clients c
    JOIN visits v USING (client_id)
    GROUP BY c.client_id
), scored AS (
    SELECT *, ntile(5) OVER (ORDER BY recency_days DESC) AS r,
              ntile(5) OVER (ORDER BY frequency)         AS f,
              ntile(5) OVER (ORDER BY monetary)          AS m
    FROM base WHERE recency_days IS NOT NULL
)
SELECT CASE WHEN r >= 4 AND f >= 4 AND m >= 4 THEN '1 Champions'
            WHEN r >= 3 AND f >= 3              THEN '2 Loyal'
            WHEN r >= 4 AND f <= 2              THEN '3 New or light users'
            WHEN r <= 2 AND f >= 3              THEN '4 At risk (were active)'
            ELSE '5 Lost or inactive' END                 AS segment,
       count(*)                                          AS clients,
       round(avg(recency_days))                          AS avg_recency_days,
       round(avg(frequency))                             AS avg_visits,
       round(avg(monetary))                              AS avg_paid_bdt,
       round(100.0 * sum(monetary) / sum(sum(monetary)) OVER (), 1) AS share_of_revenue_pct
FROM scored
GROUP BY 1
ORDER BY 1;


-- section: H. Text analytics on family feedback (Lessons 15-16)

-- name: h1_top_terms | Most frequent words in feedback (tokenised, stop words removed)
WITH tokens AS (
    SELECT feedback_id, regexp_split_to_table(lower(comment), '[^a-z]+') AS word FROM feedback
)
SELECT word, count(*) AS frequency, count(DISTINCT feedback_id) AS comments
FROM tokens
WHERE length(word) > 2
  AND word NOT IN ('the', 'and', 'with', 'for', 'this', 'was', 'had', 'are', 'our', 'has', 'very', 'every',
                   'almost', 'make', 'sure', 'she', 'his', 'her', 'came', 'come', 'comes', 'does', 'not', 'one',
                   'two', 'three', 'day', 'days', 'because', 'again', 'after', 'month', 'too', 'many', 'during',
                   'went', 'home', 'from', 'stay', 'work', 'please', 'without', 'notice', 'often', 'all', 'know')
GROUP BY word
ORDER BY frequency DESC
LIMIT 15;

-- name: h2_sentiment_by_city | Lexicon-based sentiment by city, checked against the star rating
WITH scored AS (
    SELECT f.feedback_id, f.client_id, f.rating, coalesce(sum(l.score), 0) AS sentiment
    FROM feedback f
    LEFT JOIN LATERAL regexp_split_to_table(lower(f.comment), '[^a-z]+') AS t(word) ON true
    LEFT JOIN sentiment_lexicon l ON l.word = t.word
    GROUP BY f.feedback_id, f.client_id, f.rating
)
SELECT coalesce(c.city, 'All cities')                                  AS city,
       count(*)                                                            AS comments,
       round(100.0 * count(*) FILTER (WHERE sentiment > 0) / count(*), 1)  AS positive_pct,
       round(100.0 * count(*) FILTER (WHERE sentiment = 0) / count(*), 1)  AS neutral_pct,
       round(100.0 * count(*) FILTER (WHERE sentiment < 0) / count(*), 1)  AS negative_pct,
       round(avg(rating), 2)                                               AS avg_rating,
       round(corr(sentiment, rating)::numeric, 2)                          AS r_sentiment_vs_rating
FROM scored s
JOIN clients c USING (client_id)
GROUP BY ROLLUP (c.city)
ORDER BY GROUPING(c.city), c.city;

-- name: h3_complaint_themes | Complaint themes found with keyword rules, by city
SELECT coalesce(c.city, 'All cities')                                                          AS city,
       count(*)                                                                                AS comments,
       count(*) FILTER (WHERE f.comment ~* 'late|traffic|on time')                             AS punctuality,
       count(*) FILTER (WHERE f.comment ~* 'nobody|absent|did not come|no replacement')        AS absence,
       count(*) FILTER (WHERE f.comment ~* 'eid')                                              AS eid_related,
       count(*) FILTER (WHERE f.comment ~* 'changes of caregiver|new attendant')               AS continuity,
       count(*) FILTER (WHERE f.comment ~* 'invoice|billing')                                  AS billing
FROM feedback f
JOIN clients c USING (client_id)
GROUP BY ROLLUP (c.city)
ORDER BY GROUPING(c.city), punctuality DESC;


-- section: I. Predictive and prescriptive analytics (Lessons 2, 17-19)

-- name: i1_trend_forecast | Linear-trend forecast of care hours for the next 3 months (least squares on month index)
WITH m AS (
    SELECT row_number() OVER (ORDER BY date_trunc('month', visit_date)) AS t,
           date_trunc('month', visit_date)::date                        AS month,
           sum(extract(epoch FROM check_out - check_in) / 3600)          AS hours
    FROM visits GROUP BY date_trunc('month', visit_date)
), fit AS (
    SELECT regr_slope(hours, t) AS b, regr_intercept(hours, t) AS a, regr_r2(hours, t) AS r2, max(t) AS last_t,
           max(month) AS last_month
    FROM m
)
SELECT to_char(fit.last_month + make_interval(months => k), 'YYYY-MM')  AS forecast_month,
       round(fit.a + fit.b * (fit.last_t + k))                          AS forecast_hours,
       round(fit.b)                                                     AS trend_hours_per_month,
       round(fit.r2::numeric, 3)                                        AS r_squared
FROM fit, generate_series(1, 3) AS k
ORDER BY k;

-- name: i2_what_if_checkins | What-if: revenue recovered if unverified check-ins were cut (sensitivity table)
WITH month_checkins AS (
    SELECT client_id, date_trunc('month', visit_date)::date AS service_month,
           count(*) FILTER (WHERE checkin_verified = false) AS unverified
    FROM visits WHERE status = 'Completed' GROUP BY 1, 2
), base AS (
    SELECT avg((i.status = 'Rejected')::int) FILTER (WHERE m.unverified = 0)  AS clean_rate,
           sum(i.billed_amount) FILTER (WHERE m.unverified > 0)               AS exposed_bdt,
           avg((i.status = 'Rejected')::int) FILTER (WHERE m.unverified > 0)  AS exposed_rate
    FROM invoices i JOIN month_checkins m USING (client_id, service_month)
)
SELECT s.fixed_pct || '% of affected months fixed'                                       AS scenario,
       round(100 * (exposed_rate - (exposed_rate - clean_rate) * s.fixed_pct / 100.0), 1) AS rejection_rate_in_affected_pct,
       round(exposed_bdt * (exposed_rate - clean_rate) * s.fixed_pct / 100.0)            AS revenue_recovered_bdt,
       round(exposed_bdt * (exposed_rate - clean_rate) * s.fixed_pct / 100.0 / 100000, 2) AS recovered_lakh
FROM base, (VALUES (0), (25), (50), (75), (100)) AS s(fixed_pct)
ORDER BY s.fixed_pct;


-- section: J. Privacy and responsible BI (Lesson 23)

-- name: j1_k_anonymity | k-anonymity check before publishing: groups of fewer than 5 clients could identify someone
SELECT c.city, c.care_type, p.payer_type, count(*) AS clients,
       CASE WHEN count(*) < 5 THEN 'Suppress or merge before publishing' ELSE 'Safe to publish' END AS action
FROM clients c
JOIN payers p USING (payer_id)
GROUP BY c.city, c.care_type, p.payer_type
HAVING count(*) < 10
ORDER BY clients, c.city;
