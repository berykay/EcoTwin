"""Columns and values the full ControlManager and AlertManager need.

- ``commands.reason_code``: a stable code for each Recommendation, so the
  dashboard can show it in English and Turkish (UR-RC-01, UR-CN-08).
- ``alerts.kind`` gets ``connection``: the Connection Alert of the Degraded
  state (SDD 2.3). It concerns the whole floor, so it needs no room, sensor
  or actuator.

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-12 12:00:00+03:00

"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0005'
down_revision: Union[str, Sequence[str], None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('commands', sa.Column('reason_code', sa.Text(), nullable=True))
    op.drop_constraint(op.f('ck_alerts_kind'), 'alerts', type_='check')
    op.create_check_constraint(
        'kind', 'alerts', "kind IN ('comfort', 'co2', 'pm25', 'window', 'sensor', 'anomaly', 'connection')")
    op.drop_constraint(op.f('ck_alerts_target'), 'alerts', type_='check')
    op.create_check_constraint(
        'target', 'alerts',
        "kind = 'connection' OR room_id IS NOT NULL OR sensor_id IS NOT NULL OR actuator_id IS NOT NULL")


def downgrade() -> None:
    op.execute("DELETE FROM alerts WHERE kind = 'connection'")
    op.drop_constraint(op.f('ck_alerts_target'), 'alerts', type_='check')
    op.create_check_constraint(
        'target', 'alerts', 'room_id IS NOT NULL OR sensor_id IS NOT NULL OR actuator_id IS NOT NULL')
    op.drop_constraint(op.f('ck_alerts_kind'), 'alerts', type_='check')
    op.create_check_constraint(
        'kind', 'alerts', "kind IN ('comfort', 'co2', 'pm25', 'window', 'sensor', 'anomaly')")
    op.drop_column('commands', 'reason_code')
