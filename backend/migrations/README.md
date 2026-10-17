# Database migrations

`001_demo.sql` creates the `demo_telemetry` table with a unique `(run_id,
sequence)` constraint and indexes supporting latest-room and per-run history
queries. All statements are idempotent, so application startup and message
retries can safely apply the migration more than once. The migration does not
drop or truncate tables and does not alter container volumes.

The FastAPI service reads this SQL file from `migrations/` before storing or
querying telemetry. The Docker image copies this directory alongside `app/`.
