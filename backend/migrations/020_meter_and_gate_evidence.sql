CREATE TABLE meter_ticks (
    session_code text NOT NULL REFERENCES plug_sessions(code),
    tick_at timestamptz NOT NULL,
    watt_hours integer NOT NULL CHECK (watt_hours BETWEEN 0 AND 15000),
    active_seconds integer NOT NULL CHECK (active_seconds BETWEEN 0 AND 300),
    export_ref text NOT NULL,
    PRIMARY KEY (session_code, tick_at)
);

CREATE TABLE gate_witnesses (
    session_code text PRIMARY KEY REFERENCES plug_sessions(code),
    arrival_ticket text NOT NULL UNIQUE,
    departure_ticket text NOT NULL UNIQUE,
    entered_at timestamptz NOT NULL,
    exited_at timestamptz NOT NULL,
    recorded_by text NOT NULL,
    CHECK (entered_at < exited_at),
    CHECK (arrival_ticket <> departure_ticket)
);

CREATE TABLE service_blocks (
    reference text PRIMARY KEY,
    bay_code text NOT NULL REFERENCES charge_bays(code),
    started_at timestamptz NOT NULL,
    ended_at timestamptz NOT NULL,
    category text NOT NULL CHECK (category IN ('load_test','meter_maintenance')),
    CHECK (ended_at > started_at)
);
CREATE INDEX service_blocks_bay_time ON service_blocks(bay_code, started_at);
