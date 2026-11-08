"""Align the schema with the URD/SDD scope.

- No lighting (Won't Have): drop the ``illuminance`` sensor kind, the
  ``luminaire`` actuator kind and ``timetable.projector``.
- ``scenarios``: EcoTwin may only know what IF-07 hands it, so ``occupancy``
  becomes ``config`` (attendance_rate, office_assignment) and ``faults`` goes;
  the occupancy and fault scenarios stay with the Simulator.
- ``ground_truth_headcounts`` is dropped: the Ground-Truth Headcount never
  enters EcoTwin's data store (SDD 4.3); it lives in the Evaluation Log only.
- ``run_metrics.occupied_minutes``: the Occupied Minutes a weekly compliance
  ratio was computed over (UR-UX-06, /api/runs/compare).

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-08 19:00:00+03:00

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0004'
down_revision: Union[str, Sequence[str], None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Lighting out of scope. Any rows of those kinds are refused by the new CHECKs,
    # so remove them first (nothing writes them; the demo never used them).
    op.execute("DELETE FROM telemetry WHERE sensor_id IN (SELECT id FROM sensors WHERE kind = 'illuminance')")
    op.execute("DELETE FROM sensors WHERE kind = 'illuminance'")
    op.execute("DELETE FROM actuators WHERE kind = 'luminaire'")
    op.drop_constraint(op.f('ck_sensors_kind'), 'sensors', type_='check')
    op.create_check_constraint('kind', 'sensors',
                               "kind IN ('temperature', 'air_quality', 'window', 'energy')")
    op.drop_constraint(op.f('ck_actuators_kind'), 'actuators', type_='check')
    op.create_check_constraint('kind', 'actuators', "kind IN ('ac', 'purifier', 'ventilation')")
    op.drop_column('timetable', 'projector')

    # scenarios: only the IF-07 part EcoTwin may know.
    op.alter_column('scenarios', 'occupancy', new_column_name='config')
    op.drop_column('scenarios', 'faults')

    # Ground truth stays in the Evaluation Log (SDD 4.3).
    op.drop_table('ground_truth_headcounts')

    op.add_column('run_metrics', sa.Column('occupied_minutes', sa.Integer(), nullable=True))
    op.create_check_constraint('occupied_minutes', 'run_metrics',
                               'occupied_minutes IS NULL OR occupied_minutes >= 0')


def downgrade() -> None:
    op.drop_constraint(op.f('ck_run_metrics_occupied_minutes'), 'run_metrics', type_='check')
    op.drop_column('run_metrics', 'occupied_minutes')

    op.create_table(
        'ground_truth_headcounts',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('run_id', sa.String(length=128), nullable=False),
        sa.Column('room_id', sa.String(length=64), nullable=False),
        sa.Column('headcount', sa.Integer(), nullable=False),
        sa.Column('simulated_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint('headcount >= 0', name=op.f('ck_ground_truth_headcounts_non_negative')),
        sa.ForeignKeyConstraint(['room_id'], ['rooms.id'], name=op.f('fk_ground_truth_headcounts_room_id_rooms')),
        sa.ForeignKeyConstraint(['run_id'], ['runs.id'], name=op.f('fk_ground_truth_headcounts_run_id_runs'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_ground_truth_headcounts')),
        sa.UniqueConstraint('run_id', 'room_id', 'simulated_at', name='uq_ground_truth_headcounts_sample'),
    )

    op.add_column('scenarios', sa.Column('faults', postgresql.JSONB(astext_type=sa.Text()), nullable=False,
                                         server_default=sa.text("'{}'::jsonb")))
    op.alter_column('scenarios', 'faults', server_default=None)
    op.alter_column('scenarios', 'config', new_column_name='occupancy')

    op.add_column('timetable', sa.Column('projector', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.alter_column('timetable', 'projector', server_default=None)
    op.drop_constraint(op.f('ck_actuators_kind'), 'actuators', type_='check')
    op.create_check_constraint('kind', 'actuators',
                               "kind IN ('ac', 'purifier', 'ventilation', 'luminaire')")
    op.drop_constraint(op.f('ck_sensors_kind'), 'sensors', type_='check')
    op.create_check_constraint('kind', 'sensors',
                               "kind IN ('temperature', 'air_quality', 'illuminance', 'window', 'energy')")
