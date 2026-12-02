"""CO2 mass-balance Headcount beside the model's estimate.

- ``occupancy_estimates.co2_headcount``: the Headcount of a Classroom In Session
  derived from the rate of change of its CO2 concentration (UR-OC-07, use case
  V); NULL for other Rooms and outside classes.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-02 09:00:00+03:00

"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0008'
down_revision: Union[str, Sequence[str], None] = '0007'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('occupancy_estimates', sa.Column('co2_headcount', sa.Integer(), nullable=True))
    op.create_check_constraint('co2_headcount_non_negative', 'occupancy_estimates',
                               'co2_headcount IS NULL OR co2_headcount >= 0')


def downgrade() -> None:
    op.drop_constraint('co2_headcount_non_negative', 'occupancy_estimates', type_='check')
    op.drop_column('occupancy_estimates', 'co2_headcount')
