"""Keep the paused flag of a run in the database.

- ``runs.paused``: true while the Simulator holds the twin run between two
  steps. It used to live only in the memory of the backend, so a restart
  during a pause made EcoTwin think the run was running and Degrade it.

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-19 14:00:00+03:00

"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0007'
down_revision: Union[str, Sequence[str], None] = '0006'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('runs', sa.Column('paused', sa.Boolean(), server_default=sa.false(), nullable=False))


def downgrade() -> None:
    op.drop_column('runs', 'paused')
