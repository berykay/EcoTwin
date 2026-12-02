"""run_metrics: who computed the figure.

- ``run_metrics.source``: ``twin`` for the figures ReportingEvaluation computes
  during a run from EcoTwin's own data (daily energy at 24:00, weekly compliance
  over the twin's Occupied Minutes, UR-PM-01..03); ``evaluation_log`` for the
  figures recomputed after the run from the Simulator's Evaluation Log, over the
  Ground-Truth Occupied Minutes (IF-12, SDD 3.1). Both may exist for one period,
  so the source joins the primary key.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-02 11:00:00+03:00

"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0009'
down_revision: Union[str, Sequence[str], None] = '0008'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('run_metrics', sa.Column('source', sa.Text(), server_default='twin', nullable=False))
    op.create_check_constraint('source', 'run_metrics', "source IN ('twin', 'evaluation_log')")
    op.drop_constraint('pk_run_metrics', 'run_metrics', type_='primary')
    op.create_primary_key('pk_run_metrics', 'run_metrics',
                          ['run_id', 'room_id', 'period_kind', 'period_start', 'source'])


def downgrade() -> None:
    op.execute("DELETE FROM run_metrics WHERE source <> 'twin'")
    op.drop_constraint('pk_run_metrics', 'run_metrics', type_='primary')
    op.create_primary_key('pk_run_metrics', 'run_metrics', ['run_id', 'room_id', 'period_kind', 'period_start'])
    op.drop_constraint('source', 'run_metrics', type_='check')
    op.drop_column('run_metrics', 'source')
