# Reference: services, pages, API and database

Details for people who work on the code. For what EcoTwin is and how to start it, see the [README](../README.md).

Codes such as `UR-CT-01` are the numbers of the requirements in the course project's User Requirements Document (URD), `SDD` is its System Design Document.

## Services

| Service | Address | What it does |
| --- | --- | --- |
| `frontend` | http://localhost:5173 | The interface (React 19, TypeScript, Vite) |
| `backend` | http://localhost:8000/docs | EcoTwin (Python 3.11, FastAPI); follows and controls the runs, applies the database migrations when it starts |
| `database` | `localhost:5433` | PostgreSQL 17 |
| `broker` | `localhost:1883` | MQTT broker (Eclipse Mosquitto) |
| `simulator` | none | The full floor (`SIM_MODE=v1`); waits until a run is started |
| `demo-simulator` | none | The older demo with one room (`SIM_MODE=demo`, `/api/demo/*`, checked by `scripts/verify_demo.py`) |

The trained model (`ml/artifacts/occupancy-xgb.json`) is part of the repository and the backend does not start without it. With `OCCUPANCY_ENABLED=0` the backend starts without guesses and uses a simple rule: a classroom counts as occupied during a class, any other room when its CO₂ is above 700 ppm. How to train the model again: [ml/README.md](../ml/README.md) (Turkish).

If the connection between simulator and backend breaks, the devices keep their last state and the run goes on when it is back. The messages are described in [simulator-v1.md](contracts/simulator-v1.md) (Turkish).

## Accounts

| Who | Password | May do |
| --- | --- | --- |
| Operator | `123` | Settings, runs |
| Office 1 to 6 | `oda 1` to `oda 6` | Overrule the devices of that office for a while |
| Head of department | `başkan` | The same for that office |
| Classroom 1 and 2 | `derslik 1`, `derslik 2` | The same for that classroom |
| Viewer | none | Look at everything |

## Pages

| Page | What it shows | URD |
| --- | --- | --- |
| `#/kat` Live floor | Floor plan or room cards, coloured by temperature, CO₂, PM2.5 or occupancy; active alerts and latest decisions | UR-UX-01 to 03, 07 |
| `#/oda/:id` Room | Readings, estimated people, view from above, last 60 minutes, decisions, alerts, override | UR-UX-01, 03, UR-RC-01 to 05 |
| `#/gecmis` History | One quantity of one room over time; periods outside the limits are marked | UR-UX-04 |
| `#/enerji` Energy | kWh by day, room and device | UR-UX-05, UR-PM-01 |
| `#/karsilastirma` Reports | A twin run against a baseline run: energy, comfort and air quality by room | UR-UX-06 |
| `#/alarmlar` Alerts | Active and recent alerts and when they are raised | UR-AL-01 to 05, UR-DA-07, UR-PM-07, 08 |
| `#/ayarlar` Settings | Control mode, length of an override, limits of each room (only the Operator can change them) | UR-CT-09, 10 |
| `#/demo` Demo / Evaluation | Start, stop, pause and fast-forward runs; technical status | SDD Table 19 |
| `#/simulasyon` What-if | A short forecast for Classroom 1 with the twin's own model; changes no device | |

## API

| Endpoint | What it does |
| --- | --- |
| `POST /api/session` | Sign in; returns the role and the room |
| `GET /api/runs`, `POST /api/runs` | List runs; start a twin or baseline run |
| `POST /api/runs/{id}/stop`, `/pause`, `/resume`, `/fast-forward` | Control a run |
| `GET /api/runs/compare?twin=&baseline=` | Compare two finished runs, from their Evaluation Logs |
| `GET /api/runs/{id}/metrics` | Daily energy and weekly compliance kept for a run |
| `POST /api/runs/{id}/evaluation-log` | Compute these figures again from the run's Evaluation Log |
| `GET /api/floor`, `GET /api/floor/rooms/{id}/history` | Current state of the floor; latest readings of a room |
| `GET /api/rooms/{id}/history?quantity=&from=&to=` | History of a quantity and the periods outside its limits |
| `GET /api/recommendations` | Commands and the reason for each |
| `GET /api/alerts` | Alerts |
| `GET /api/energy` | Energy by day |
| `GET /api/occupancy` | Estimated people and the forecast for 60 minutes |
| `GET /api/overrides`, `POST /api/overrides`, `DELETE /api/overrides/{id}` | Overrides by the people in the rooms |
| `GET /api/settings`, `PUT /api/settings` | Control mode, length of an override, limits of each room |
| `GET /api/twin/status` | Technical status: step time, queue, connection |
| `GET /api/simulation/defaults`, `POST /api/simulation/forecast` | What-if forecast |
| `GET /api/demo/room`, `POST /api/demo/ventilation` | The older demo with one room |
| `GET /api/health`, `GET /api/health/ready` | Health checks |

Fields and examples: [dashboard-api.md](contracts/dashboard-api.md) (Turkish).

## Database

The tables are SQLAlchemy models in `backend/app/models/`, the schema is managed with Alembic (`backend/alembic/versions/`, currently revision `0009`). See [backend/migrations/README.md](../backend/migrations/README.md). `demo_telemetry` belongs to the older demo with one room.

| Table | Main columns | URD |
| --- | --- | --- |
| `rooms` | id, kind (head/office/classroom), name_tr, name_en, width_m, depth_m, height_m, capacity | 2.6.1 |
| `sensors` | id, room_id, kind (temperature/air_quality/window/energy) | UR-DA-07 |
| `actuators` | id, room_id, kind (ac/purifier/ventilation), rated_power_w | UR-SM-04 |
| `users` | id, role (operator/occupant/viewer), room_id (required for an occupant), password_hash | UR-CN-05, UR-RC-03 |
| `settings` | one row: control_mode (manual/rule_based/predictive), override_minutes, updated_by | UR-CT-09, UR-RC-03 |
| `room_settings` | room_id, comfort_min_c, comfort_max_c, co2_limit_ppm, pm25_limit_ugm3, updated_by | UR-CT-10 |
| `settings_changes` | user_id, changed_at, before, after | UR-CN-05 |
| `scenarios` | id, seed, config (attendance_rate, office_assignment), weather_profile | 1.3.1, SDD IF-07 |
| `timetable` | scenario_id, room_id, course, starts_at, ends_at, enrolment | UR-DA-05 |
| `runs` | id, scenario_id, seed, mode (twin/baseline), state (requested/running/finished/rejected/failed), speed_up, paused, settings_snapshot, requested_at, started_at, ended_at | UR-CN-04 |
| `run_requests` | id, run_id, action (start/stop), status, reason, requested_at, answered_at | SDD IF-06 |
| `telemetry` | run_id, message_id, step, sensor_id, quantity, value, simulated_at, received_at, valid, rejected_reason | UR-DA-01, 06, 08 |
| `actuator_states` | run_id, message_id, step, actuator_id, state (on/standby), setpoint_c, last_command_id, simulated_at | UR-DA-02 |
| `energy_readings` | run_id, message_id, step, actuator_id, energy_wh (per step), simulated_at | UR-DA-03 |
| `window_states` | run_id, message_id, step, room_id, state (open/closed, only when it changes), simulated_at | IF-03, UR-WN-02 to 04 |
| `card_read_events` | run_id, message_id, step, role, pseudonym, attributed_room_id, simulated_at (no name or card number) | UR-CN-03, UR-OC-05, 06 |
| `occupancy_estimates` | run_id, room_id, step, headcount, state, forecast_headcounts (60 minutes), co2_headcount (second estimate from CO₂, classrooms during a class), low_confidence, made_at | UR-OC-01, 07, 09 |
| `commands` | id, seq, run_id, message_id, step, actuator_id, state, setpoint_c, source (twin/override/schedule), reason, reason_code, published_at, confirmed_at | UR-SM-06, UR-RC-01 |
| `overrides` | run_id, actuator_id, user_id, state, setpoint_c, starts_at, ends_at, ended_by | UR-RC-03 to 05 |
| `alerts` | run_id, kind (comfort/co2/pm25/window/sensor/anomaly/connection), severity, room_id, sensor_id, actuator_id, message, raised_at, cleared_at | UR-AL-*, UR-DA-07 |
| `run_metrics` | run_id, room_id, period_kind (day/week), period_start, source (twin/evaluation_log), energy_kwh, occupied_minutes, comfort_compliance, air_quality_compliance | UR-PM-01 to 03, UR-UX-06 |

- A message that arrives twice is stored once, by `(run_id, message_id)`. Impossible readings are kept but marked `valid = false`.
- The real number of people is never in the database. It stays in the Evaluation Log (`data/generated/evaluation-logs/`).
- Every run keeps a copy of the settings it started with, so a comparison can be repeated.
- Deleting a run deletes all its rows.

## Measurements

The same simulated week (`mock-w46`: 9 rooms, 519 sensor faults) at 600×, compared with the baseline run of the same week, 240.5 kWh.

| | Manual | Rule-based | Predictive |
| --- | --- | --- | --- |
| Measured on | 23 November 2026 | 2 December 2026 | 25 December 2026 |
| Energy | 240.4 kWh (0% saved) | 126.2 kWh (47.5% saved) | 143.3 kWh (40.4% saved) |
| Comfort, worst room | 99% | 91.1% (Office 3) | 94.5% (Office 3) |
| CO₂, worst room | 92.8% | 91.3% | 92.4% (Classroom 2) |
| PM2.5, worst room | 100% | 92.4% | 98.4% (Classroom 2) |

The percentages are the share of the occupied minutes within the limits. The URD asks for at least 10% saving, 80% comfort in every room, and 90% for CO₂ and PM2.5. The air conditioners run at 22 °C in all modes, so the saving only comes from when the devices are on.

The occupancy model was trained again on 2 December, which is why an earlier predictive run (23 November, 137.6 kWh, 42.8% saved) differs. Not reached: the guess in the classrooms is within 2 people in 76% (Classroom 1) and 74% (Classroom 2) of the occupied minutes, the URD asks for 80%. Not built: the 30-minute forecast of temperature and CO₂ (UR-PM-04 to 06), and faults of air conditioners, messages and filters in the simulator. All records: [VERIFICATION.md](VERIFICATION.md) (Turkish).
