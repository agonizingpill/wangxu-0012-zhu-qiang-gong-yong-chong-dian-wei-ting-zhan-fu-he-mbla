CREATE TABLE fee_corrections (
    reference text PRIMARY KEY,
    dispute_ref text NOT NULL REFERENCES idle_disputes(reference),
    service_ref text NOT NULL,
    service_started_at timestamptz NOT NULL,
    service_ended_at timestamptz NOT NULL,
    service_category text NOT NULL CHECK (service_category IN ('load_test','meter_maintenance')),
    status text NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending','ready','held','signed')),
    analysis_job bigint REFERENCES jobs(id),
    basis jsonb,
    held_reason text,
    excluded_minutes integer CHECK (excluded_minutes IS NULL OR excluded_minutes >= 0),
    supported_idle_minutes integer CHECK (supported_idle_minutes IS NULL OR supported_idle_minutes >= 0),
    assessed_cents integer CHECK (assessed_cents IS NULL OR assessed_cents >= 0),
    cumulative_refunded_cents integer CHECK (cumulative_refunded_cents IS NULL OR cumulative_refunded_cents >= 0),
    supplementary_cents integer CHECK (supplementary_cents IS NULL OR supplementary_cents >= 0),
    total_refund_cents integer CHECK (total_refund_cents IS NULL OR total_refund_cents >= 0),
    created_by text NOT NULL,
    reason text NOT NULL,
    signed_by text,
    rationale text,
    signed_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (service_ended_at > service_started_at),
    CHECK (status <> 'signed' OR (
        signed_by IS NOT NULL AND signed_at IS NOT NULL AND rationale IS NOT NULL
        AND basis IS NOT NULL AND assessed_cents IS NOT NULL
        AND cumulative_refunded_cents IS NOT NULL
        AND supplementary_cents IS NOT NULL AND total_refund_cents IS NOT NULL
    )),
    UNIQUE (dispute_ref, service_ref)
);
CREATE INDEX fee_corrections_dispute ON fee_corrections(dispute_ref);
