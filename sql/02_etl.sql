-- ETL: Extract the raw registrations, Transform (standardise spellings, validate, de-duplicate), Load `clients`.

-- 1. Rows that fail validation go to etl_rejects with a reason.
INSERT INTO etl_rejects (reg_no, client_id, reason)
SELECT reg_no, client_id,
       CASE WHEN city_raw IS NULL OR trim(city_raw) = ''                       THEN 'Missing city'
            WHEN lower(trim(city_raw)) NOT IN ('dhaka', 'dhaka city', 'chattogram', 'chittagong', 'ctg', 'sylhet', 'khulna')
                                                                                THEN 'City outside service area'
            WHEN payer_id IS NULL                                               THEN 'Missing payer'
            WHEN weekly_hours IS NULL OR weekly_hours NOT BETWEEN 1 AND 84      THEN 'Weekly hours out of range'
       END
FROM raw_client_registrations
WHERE city_raw IS NULL OR trim(city_raw) = ''
   OR lower(trim(city_raw)) NOT IN ('dhaka', 'dhaka city', 'chattogram', 'chittagong', 'ctg', 'sylhet', 'khulna')
   OR payer_id IS NULL
   OR weekly_hours IS NULL OR weekly_hours NOT BETWEEN 1 AND 84;

-- 2. Standardise, keep the latest registration per client, load.
INSERT INTO clients (client_id, city, payer_id, care_type, weekly_hours, start_date, end_date)
WITH care_types(care_type) AS (VALUES ('Elderly attendant care'), ('Home nursing'), ('Post-hospital care')),
clean AS (
    SELECT r.reg_no, upper(trim(r.client_id)) AS client_id,
           CASE lower(trim(r.city_raw))
                WHEN 'dhaka' THEN 'Dhaka' WHEN 'dhaka city' THEN 'Dhaka'
                WHEN 'chattogram' THEN 'Chattogram' WHEN 'chittagong' THEN 'Chattogram' WHEN 'ctg' THEN 'Chattogram'
                WHEN 'sylhet' THEN 'Sylhet' WHEN 'khulna' THEN 'Khulna' END          AS city,
           r.payer_id, ct.care_type, r.weekly_hours, r.start_date, r.end_date,
           row_number() OVER (PARTITION BY upper(trim(r.client_id)) ORDER BY r.registered_at DESC) AS rn
    FROM raw_client_registrations r
    JOIN care_types ct ON lower(ct.care_type) = lower(trim(r.care_type_raw))
    WHERE r.reg_no NOT IN (SELECT reg_no FROM etl_rejects)
)
SELECT client_id, city, payer_id, care_type, weekly_hours, start_date, end_date
FROM clean
WHERE rn = 1;
