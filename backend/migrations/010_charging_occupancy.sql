CREATE TABLE charge_bays (
    code text PRIMARY KEY,
    site text NOT NULL,
    connector text NOT NULL CHECK (connector IN ('type2','gbt_ac')),
    max_kw numeric(5,2) NOT NULL CHECK (max_kw > 0),
    idle_rate_cents integer NOT NULL CHECK (idle_rate_cents BETWEEN 1 AND 500)
);

CREATE TABLE plug_sessions (
    code text PRIMARY KEY,
    bay_code text NOT NULL REFERENCES charge_bays(code),
    receipt_ref text NOT NULL UNIQUE,
    connected_at timestamptz NOT NULL,
    unplugged_at timestamptz NOT NULL,
    evidence_revision integer NOT NULL DEFAULT 0 CHECK (evidence_revision >= 0),
    current_job bigint REFERENCES jobs(id),
    CHECK (unplugged_at > connected_at),
    CHECK (unplugged_at <= connected_at + interval '12 hours')
);
CREATE INDEX plug_sessions_bay_time ON plug_sessions(bay_code, connected_at);
