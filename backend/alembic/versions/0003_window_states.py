"""Window States of the Rooms (IF-03 window messages).

Needed by the OccupancyEstimator (``window_open`` feature) and the open-window
rule (UR-WN-01..04). One row per window message, deduplicated like the other
floor messages on ``(run_id, message_id)``.

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-04 20:30:00+03:00

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '0003'
down_revision: Union[str, Sequence[str], None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'window_states',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('run_id', sa.String(length=128), nullable=False),
        sa.Column('message_id', sa.String(length=64), nullable=False),
        sa.Column('step', sa.Integer(), nullable=False),
        sa.Column('room_id', sa.String(length=64), nullable=False),
        sa.Column('state', sa.Text(), nullable=False),
        sa.Column('simulated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('received_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.CheckConstraint("state IN ('open', 'closed')", name=op.f('ck_window_states_state')),
        sa.CheckConstraint('step >= 0', name=op.f('ck_window_states_step')),
        sa.ForeignKeyConstraint(['room_id'], ['rooms.id'], name=op.f('fk_window_states_room_id_rooms')),
        sa.ForeignKeyConstraint(['run_id'], ['runs.id'], name=op.f('fk_window_states_run_id_runs'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_window_states')),
        sa.UniqueConstraint('run_id', 'message_id', name='uq_window_states_dedup'),
    )
    op.create_index('ix_window_states_room_time', 'window_states', ['room_id', 'simulated_at'], unique=False)
    op.create_index('ix_window_states_run_step', 'window_states', ['run_id', 'step'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_window_states_run_step', table_name='window_states')
    op.drop_index('ix_window_states_room_time', table_name='window_states')
    op.drop_table('window_states')
