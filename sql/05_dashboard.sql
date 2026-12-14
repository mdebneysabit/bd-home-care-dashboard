-- Dashboard data: small aggregates from the warehouse (dw) so the page can filter in the browser.

-- name: cube_visits
SELECT d.year_month AS month, c.city, p.payer_type,
       CASE WHEN d.holiday_kind = 'Eid' THEN 'Eid' ELSE 'Other' END AS period,
       split_part(d.bangla_season, ' ', 1)                         AS season,
       count(*)                       AS scheduled,
       sum(fv.is_completed)           AS completed,
       sum(fv.is_missed)              AS missed,
       sum(fv.is_late)                AS late,
       count(*) FILTER (WHERE fv.checkin_verified = false) AS unverified,
       round(sum(fv.hours_delivered), 3) AS hours
FROM dw.fact_visit fv
JOIN dw.dim_date d USING (date_key)
JOIN dw.dim_city c USING (city_key)
JOIN dw.dim_payer p USING (payer_key)
GROUP BY 1, 2, 3, 4, 5
ORDER BY 1, 2, 3, 4, 5;

-- name: cube_invoices
SELECT d.year_month AS month, c.city, p.payer_type,
       count(*)                                                 AS invoices,
       sum(fi.is_rejected)                                      AS rejected,
       count(*) - sum(fi.is_rejected) - sum(fi.is_pending)      AS paid,
       round(sum(fi.billed_amount), 2)                          AS billed,
       round(sum(fi.paid_amount), 2)                            AS collected,
       coalesce(sum(fi.days_to_pay), 0)                         AS days_to_pay_sum,
       round(sum(fi.billed_amount) FILTER (WHERE fi.is_pending = 1), 2)  AS pending,
       round(sum(fi.billed_amount) FILTER (WHERE fi.is_rejected = 1), 2) AS rejected_bdt
FROM dw.fact_invoice fi
JOIN dw.dim_date d ON d.date_key = fi.month_date_key
JOIN dw.dim_city c USING (city_key)
JOIN dw.dim_payer p USING (payer_key)
GROUP BY 1, 2, 3
ORDER BY 1, 2, 3;

-- name: cube_rejections
SELECT to_char(i.service_month, 'YYYY-MM') AS month, c.city, p.payer_type, i.rejection_reason AS reason,
       count(*) AS rejected, round(sum(i.billed_amount), 2) AS rejected_bdt
FROM invoices i JOIN clients c USING (client_id) JOIN payers p ON p.payer_id = i.payer_id
WHERE i.status = 'Rejected'
GROUP BY 1, 2, 3, 4
ORDER BY 1, 2, 3, 4;

-- name: cube_checkins
WITH m AS (
    SELECT client_id, date_trunc('month', visit_date)::date AS service_month,
           count(*) FILTER (WHERE checkin_verified = false) AS unverified
    FROM visits WHERE status = 'Completed' GROUP BY 1, 2
)
SELECT to_char(i.service_month, 'YYYY-MM') AS month, c.city, p.payer_type,
       CASE WHEN m.unverified = 0 THEN '0' WHEN m.unverified = 1 THEN '1' ELSE '2+' END AS unverified,
       count(*) AS invoices, count(*) FILTER (WHERE i.status = 'Rejected') AS rejected
FROM invoices i
JOIN m USING (client_id, service_month)
JOIN clients c ON c.client_id = i.client_id
JOIN payers p ON p.payer_id = i.payer_id
GROUP BY 1, 2, 3, 4
ORDER BY 1, 2, 3, 4;

-- name: cube_feedback
WITH scored AS (
    SELECT f.feedback_id, f.client_id, f.submitted_date, f.rating, f.comment, coalesce(sum(l.score), 0) AS sentiment
    FROM feedback f
    LEFT JOIN LATERAL regexp_split_to_table(lower(f.comment), '[^a-z]+') AS t(word) ON true
    LEFT JOIN sentiment_lexicon l ON l.word = t.word
    GROUP BY f.feedback_id, f.client_id, f.submitted_date, f.rating, f.comment
)
SELECT to_char(date_trunc('month', s.submitted_date - 8), 'YYYY-MM') AS month,   -- the service month it reviews
       c.city, p.payer_type,
       count(*)                                         AS comments,
       count(*) FILTER (WHERE sentiment > 0)            AS positive,
       count(*) FILTER (WHERE sentiment = 0)            AS neutral,
       count(*) FILTER (WHERE sentiment < 0)            AS negative,
       sum(rating)                                      AS rating_sum,
       count(*) FILTER (WHERE comment ~* 'late|traffic|on time')                      AS t_punctuality,
       count(*) FILTER (WHERE comment ~* 'nobody|absent|did not come|no replacement') AS t_absence,
       count(*) FILTER (WHERE comment ~* 'changes of caregiver|new attendant')        AS t_continuity,
       count(*) FILTER (WHERE comment ~* 'invoice|billing')                           AS t_billing,
       count(*) FILTER (WHERE comment ~* 'caring|kind|professional|excellent|skilled|helpful|polite') AS t_praise
FROM scored s
JOIN clients c USING (client_id)
JOIN payers p USING (payer_id)
GROUP BY 1, 2, 3
ORDER BY 1, 2, 3;
