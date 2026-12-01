# Database migrations

Schema changes are managed with **Alembic**; the revision files live in
`backend/alembic/versions/`. `migrations/001_demo.sql` is kept only because
revision `0001` executes it as the baseline for the single-room demo table.

## Everyday commands (run inside `backend/` with the venv active)

| Command | What it does |
| --- | --- |
| `alembic upgrade head` | Apply every pending revision to `DATABASE_URL` |
| `alembic current` | Show which revision the database is at |
| `alembic history` | List revisions |
| `alembic downgrade -1` | Revert the last revision |
| `alembic revision --autogenerate -m "add xyz"` | Diff `app/models` against the DB and write a new revision |
| `alembic check` | Fail if the models and the database differ (use in CI) |
| `alembic upgrade head --sql` | Print the SQL instead of running it |

`DATABASE_URL` comes from the environment (same variable the app uses; default
is the local compose database on `localhost:5433`).

## Making a schema change

1. Edit or add a model in `app/models/` (new modules must be imported in
   `app/models/__init__.py`, otherwise autogenerate cannot see them).
2. `alembic revision --autogenerate -m "short description"`
3. **Read the generated file.** Autogenerate is good at tables, columns and
   indexes but does not detect changes to CHECK constraints, renamed columns
   (it sees drop + add) or data migrations. Fix by hand where needed and add a
   data step with `op.execute(...)` if existing rows must be converted.
4. `alembic upgrade head`, then `alembic check` should report no differences.
5. Commit the model change and the revision file together.

Revision ids are short sequential numbers (`0003`, `0004`, ...) set with
`--rev-id 0003` so the file list reads in order. If two teammates create the
same number on different branches, Alembic refuses to run until one is renamed
and its `down_revision` fixed; `alembic heads` shows the conflict.

## Where migrations run

- **Docker Compose**: the backend image's `CMD` runs `alembic upgrade head`
  and then starts uvicorn, so `docker compose up --build` migrates
  automatically. Compose waits for the database healthcheck first.
- **Local uvicorn**: run `alembic upgrade head` yourself before
  `uvicorn app.main:app --reload`.
- The service never applies migrations lazily at request time; with several
  uvicorn workers that would race.

Existing databases created by the old start-up path already contain
`demo_telemetry`; revision `0001` is idempotent, so `upgrade head` on them
only records the version and creates the new tables.

Revisions: `0001` demo table, `0002` core tables, `0003` `window_states`
(IF-03 window messages; read by the OccupancyEstimator), `0004` scope
clean-up (no lighting kinds, `scenarios.config` instead of `occupancy`/`faults`,
no `ground_truth_headcounts`, `run_metrics.occupied_minutes`), `0005`
`commands.reason_code` and the `connection` Alert kind, `0006`
`overrides.ended_by` (a cancelled override is kept, UR-RC-05), `0007`
`runs.paused` (a pause survives a backend restart).

## Rules

- Never edit a revision that has been pushed; add a new one.
- `demo_telemetry` is intentionally not a model (see `UNMANAGED_TABLES` in
  `alembic/env.py`); it is dropped by a dedicated revision once the frontend
  reads from `/api/rooms/...`.
- Migrations do not touch Docker volumes. `docker compose down -v` deletes the
  database; the next `up` recreates it from scratch via `upgrade head`.
