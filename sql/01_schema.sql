-- Bangladesh home-care operations: schema (PostgreSQL 16)
-- Synthetic data, Dec 2025 - Nov 2026, amounts in Bangladeshi taka (BDT). See data/generate.py.

DROP SCHEMA IF EXISTS dw CASCADE;
DROP TABLE IF EXISTS feedback, sentiment_lexicon, etl_rejects, raw_client_registrations,
    invoices, visits, clients, caregivers, holidays, payers CASCADE;

CREATE TABLE payers (
    payer_id     integer PRIMARY KEY,
    payer_name   text NOT NULL,
    payer_type   text NOT NULL CHECK (payer_type IN ('Self-pay', 'Corporate plan', 'Health insurance'))
);

CREATE TABLE holidays (                 -- Bangladesh public holidays in the period; Eid windows are approximate
    holiday_date  date PRIMARY KEY,
    holiday_name  text NOT NULL,
    holiday_kind  text NOT NULL CHECK (holiday_kind IN ('Eid', 'National'))
);

CREATE TABLE caregivers (
    caregiver_id     text PRIMARY KEY,
    city             text NOT NULL,
    hire_date        date NOT NULL,
    termination_date date,
    role             text NOT NULL,
    CHECK (termination_date IS NULL OR termination_date >= hire_date)
);

-- Source data exactly as the registration form captured it: inconsistent spellings, duplicates, bad rows.
-- 02_etl.sql cleans it into `clients`.
CREATE TABLE raw_client_registrations (
    reg_no         integer PRIMARY KEY,
    client_id      text,
    city_raw       text,
    payer_id       integer,
    care_type_raw  text,
    weekly_hours   integer,
    start_date     date,
    end_date       date,
    registered_at  timestamp
);

CREATE TABLE etl_rejects (
    reg_no     integer,
    client_id  text,
    reason     text
);

CREATE TABLE clients (
    client_id     text PRIMARY KEY,
    city          text    NOT NULL,
    payer_id      integer NOT NULL REFERENCES payers,
    care_type     text    NOT NULL,
    weekly_hours  integer NOT NULL CHECK (weekly_hours > 0),   -- hours of care agreed per week
    start_date    date    NOT NULL,
    end_date      date
);

CREATE TABLE visits (
    visit_id          integer PRIMARY KEY,
    client_id         text      NOT NULL REFERENCES clients,
    caregiver_id      text      NOT NULL REFERENCES caregivers,
    visit_date        date      NOT NULL,
    scheduled_start   timestamp NOT NULL,
    scheduled_hours   numeric(4,1) NOT NULL,
    status            text      NOT NULL CHECK (status IN ('Completed', 'Missed', 'Cancelled by family')),
    check_in          timestamp,          -- caregiver app check-in; only for completed visits
    check_out         timestamp,
    checkin_verified  boolean,            -- false = GPS check failed, entered by the coordinator
    CHECK (status <> 'Completed' OR (check_in IS NOT NULL AND check_out > check_in))
);

CREATE TABLE invoices (
    invoice_id        text PRIMARY KEY,
    client_id         text    NOT NULL REFERENCES clients,
    payer_id          integer NOT NULL REFERENCES payers,
    service_month     date    NOT NULL,   -- first day of the month invoiced
    billed_hours      numeric(8,2)  NOT NULL,
    billed_amount     numeric(12,2) NOT NULL,   -- BDT
    submitted_date    date    NOT NULL,
    status            text    NOT NULL CHECK (status IN ('Paid', 'Rejected', 'Pending')),
    rejection_reason  text,
    paid_amount       numeric(12,2),
    paid_date         date,
    UNIQUE (client_id, service_month)
);

CREATE INDEX visits_client_date ON visits (client_id, visit_date);
CREATE INDEX visits_caregiver   ON visits (caregiver_id);
CREATE INDEX invoices_payer     ON invoices (payer_id, service_month);

CREATE TABLE feedback (                 -- free-text feedback from families
    feedback_id     integer PRIMARY KEY,
    client_id       text    NOT NULL REFERENCES clients,
    submitted_date  date    NOT NULL,
    rating          integer NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment         text    NOT NULL
);

CREATE TABLE sentiment_lexicon (        -- small hand-made word list for lexicon-based sentiment
    word   text PRIMARY KEY,
    score  integer NOT NULL
);
INSERT INTO sentiment_lexicon VALUES
    ('caring', 2), ('kind', 2), ('professional', 2), ('happy', 2), ('thank', 1), ('good', 1), ('helpful', 2),
    ('excellent', 3), ('skilled', 2), ('polite', 2), ('recommend', 2),
    ('late', -2), ('absent', -2), ('nobody', -2), ('wrong', -2), ('confusing', -1), ('changes', -1),
    ('traffic', -1), ('replacement', -1), ('rude', -3), ('problem', -2), ('worse', -2);
