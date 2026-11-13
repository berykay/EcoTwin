"""Baseline: the single-room demo table.

Runs the same idempotent SQL the service used to apply lazily
(``migrations/001_demo.sql``), so ``alembic upgrade head`` is harmless on
databases that already have ``demo_telemetry`` from the old start-up path
and creates it on fresh ones.

Revision ID: 0001
Revises:
Create Date: 2026-10-20

"""
from __future__ import annotations

from pathlib import Path
from typing import Sequence, Union

from alembic import op

revision: str = "0001"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DEMO_SQL = Path(__file__).resolve().parents[2] / "migrations" / "001_demo.sql"


def upgrade() -> None:
    op.execute(DEMO_SQL.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS demo_telemetry")
