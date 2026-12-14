-- Data warehouse: a star schema in schema `dw`, loaded from the operational (OLTP) tables.
-- Facts: one row per visit, one row per invoice. Dimensions: date, city, payer, client, caregiver.

CREATE SCHEMA dw;

-- Date dimension with Bangladesh calendar attributes: Fri-Sat weekend, July-June fiscal year,
-- the six Bangla seasons (ritu, approximate Gregorian dates), monsoon flag and public holidays.
CREATE TABLE dw.dim_date AS
SELECT to_char(d, 'YYYYMMDD')::int                                         AS date_key,
       d::date                                                             AS full_date,
       to_char(d, 'Dy')                                                    AS day_name,
       extract(isodow FROM d) IN (5, 6)                                    AS is_weekend,
       extract(month FROM d)::int                                          AS month_num,
       to_char(d, 'YYYY-MM')                                               AS year_month,
       'Q' || extract(quarter FROM d)                                      AS calendar_quarter,
       CASE WHEN extract(month FROM d) >= 7
            THEN 'FY' || extract(year FROM d) || '-' || right((extract(year FROM d) + 1)::text, 2)
            ELSE 'FY' || (extract(year FROM d) - 1) || '-' || right(extract(year FROM d)::text, 2) END AS fiscal_year,
       'FQ' || ((extract(month FROM d)::int + 5) % 12 / 3 + 1)            AS fiscal_quarter,
       CASE WHEN to_char(d, 'MM-DD') BETWEEN '04-14' AND '06-14' THEN 'Grisma (summer)'
            WHEN to_char(d, 'MM-DD') BETWEEN '06-15' AND '08-15' THEN 'Barsha (monsoon)'
            WHEN to_char(d, 'MM-DD') BETWEEN '08-16' AND '10-15' THEN 'Sarat (autumn)'
            WHEN to_char(d, 'MM-DD') BETWEEN '10-16' AND '12-15' THEN 'Hemanta (late autumn)'
            WHEN to_char(d, 'MM-DD') BETWEEN '02-13' AND '04-13' THEN 'Basanta (spring)'
            ELSE 'Sheet (winter)' END                                      AS bangla_season,
       extract(month FROM d) BETWEEN 6 AND 9                               AS is_monsoon,
       h.holiday_name, coalesce(h.holiday_kind, 'None')                    AS holiday_kind
FROM generate_series(date '2025-12-01', date '2026-12-31', interval '1 day') d
LEFT JOIN holidays h ON h.holiday_date = d::date;
ALTER TABLE dw.dim_date ADD PRIMARY KEY (date_key);

CREATE TABLE dw.dim_city (city_key int PRIMARY KEY, city text, division text, latitude numeric(8,4), longitude numeric(8,4));
INSERT INTO dw.dim_city VALUES (1, 'Dhaka', 'Dhaka', 23.8103, 90.4125), (2, 'Chattogram', 'Chattogram', 22.3569, 91.7832),
                               (3, 'Sylhet', 'Sylhet', 24.8949, 91.8687), (4, 'Khulna', 'Khulna', 22.8456, 89.5403);

CREATE TABLE dw.dim_payer AS SELECT payer_id AS payer_key, payer_name, payer_type FROM payers;

CREATE TABLE dw.dim_client AS
SELECT row_number() OVER (ORDER BY c.client_id)::int AS client_key, c.client_id, c.care_type, c.weekly_hours,
       ci.city_key, c.payer_id AS payer_key, c.start_date, c.end_date
FROM clients c JOIN dw.dim_city ci USING (city);

CREATE TABLE dw.dim_caregiver AS
SELECT row_number() OVER (ORDER BY g.caregiver_id)::int AS caregiver_key, g.caregiver_id, g.role, ci.city_key,
       g.hire_date, g.termination_date
FROM caregivers g JOIN dw.dim_city ci USING (city);

CREATE TABLE dw.fact_visit AS
SELECT v.visit_id,
       to_char(v.visit_date, 'YYYYMMDD')::int                                     AS date_key,
       dc.client_key, dg.caregiver_key, dc.city_key, dc.payer_key,
       v.scheduled_hours,
       (v.status = 'Completed')::int                                              AS is_completed,
       (v.status = 'Missed')::int                                                 AS is_missed,
       (v.status = 'Cancelled by family')::int                                    AS is_cancelled,
       (v.check_in > v.scheduled_start + interval '15 minutes')::int              AS is_late,
       round(extract(epoch FROM v.check_in - v.scheduled_start) / 60)             AS minutes_late,
       round(coalesce(extract(epoch FROM v.check_out - v.check_in) / 3600, 0)::numeric, 3) AS hours_delivered,
       v.checkin_verified
FROM visits v
JOIN dw.dim_client dc USING (client_id)
JOIN dw.dim_caregiver dg USING (caregiver_id);

CREATE TABLE dw.fact_invoice AS
SELECT i.invoice_id,
       to_char(i.service_month, 'YYYYMMDD')::int                                  AS month_date_key,
       dc.client_key, dc.city_key, i.payer_id                                     AS payer_key,
       i.billed_hours, i.billed_amount, coalesce(i.paid_amount, 0)                AS paid_amount,
       (i.status = 'Rejected')::int AS is_rejected, (i.status = 'Pending')::int   AS is_pending,
       i.paid_date - i.submitted_date                                             AS days_to_pay
FROM invoices i JOIN dw.dim_client dc USING (client_id);

CREATE INDEX ON dw.fact_visit (date_key);
CREATE INDEX ON dw.fact_visit (city_key, payer_key);
