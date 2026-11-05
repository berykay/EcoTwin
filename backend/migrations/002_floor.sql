-- Sensor readings (IF-01) and device states (IF-02) of every Room per step,
-- as published by the full-floor simulator (docs/contracts/simulator-v1.md).
-- One row per (run, room, step); telemetry and device messages fill their own columns.
CREATE TABLE IF NOT EXISTS floor_room_steps (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id VARCHAR(64) NOT NULL,
    room_id VARCHAR(32) NOT NULL,
    step BIGINT NOT NULL CHECK (step >= 0),
    simulated_at TIMESTAMPTZ NOT NULL,
    received_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    temperature_c DOUBLE PRECISION,
    relative_humidity_pct DOUBLE PRECISION,
    co2_ppm DOUBLE PRECISION,
    pm25_ugm3 DOUBLE PRECISION,
    window_state VARCHAR(8),
    ac_state VARCHAR(8),
    ac_setpoint_c DOUBLE PRECISION,
    vent_state VARCHAR(8),
    purifier_state VARCHAR(8),
    energy_wh INTEGER,
    CONSTRAINT floor_room_steps_run_room_step_unique UNIQUE (run_id, room_id, step)
);
