CREATE TABLE idle_disputes (
    reference text PRIMARY KEY,
    session_code text NOT NULL UNIQUE REFERENCES plug_sessions(code),
    billed_idle_minutes integer NOT NULL CHECK (billed_idle_minutes BETWEEN 1 AND 720),
    opened_by text NOT NULL,
    reason text NOT NULL,
    opened_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE fee_decisions (
    dispute_ref text PRIMARY KEY REFERENCES idle_disputes(reference),
    analysis_job bigint NOT NULL REFERENCES jobs(id),
    excluded_minutes integer NOT NULL CHECK (excluded_minutes >= 0),
    supported_idle_minutes integer NOT NULL CHECK (supported_idle_minutes >= 0),
    credit_cents integer NOT NULL CHECK (credit_cents >= 0),
    signed_by text NOT NULL,
    rationale text NOT NULL,
    signed_at timestamptz NOT NULL DEFAULT now()
);
