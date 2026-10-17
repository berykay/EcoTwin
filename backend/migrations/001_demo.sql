CREATE TABLE IF NOT EXISTS demo_telemetry (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    schema_version SMALLINT NOT NULL,
    scenario_id VARCHAR(32) NOT NULL,
    run_id VARCHAR(128) NOT NULL,
    room_id VARCHAR(32) NOT NULL,
    sequence BIGINT NOT NULL CHECK (sequence >= 0),
    simulated_at TIMESTAMPTZ NOT NULL,
    received_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    temperature_c DOUBLE PRECISION NOT NULL,
    co2_ppm DOUBLE PRECISION NOT NULL,
    ventilation_on BOOLEAN NOT NULL,
    last_command_id VARCHAR(64),
    CONSTRAINT demo_telemetry_run_sequence_unique UNIQUE (run_id, sequence)
);

CREATE INDEX IF NOT EXISTS demo_telemetry_room_id_order_idx
    ON demo_telemetry (room_id, id DESC);
CREATE INDEX IF NOT EXISTS demo_telemetry_run_id_order_idx
    ON demo_telemetry (run_id, id DESC);
