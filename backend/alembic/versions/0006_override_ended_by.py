"""Keep every override: record who cancelled it instead of deleting the row.

- ``overrides.ended_by``: the user who cancelled the override before its end.
  ``ends_at`` is pulled back to the moment of the cancellation, so "ended
  by" + "ends_at" say who closed it and when. NULL: it ran out by itself.
- ``ck_overrides_interval`` allows ``starts_at = ends_at``: an override
  cancelled the moment it was made used to be deleted (UR-RC-05 asks for a
  record of every override).

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-19 12:00:00+03:00

"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0006'
down_revision: Union[str, Sequence[str], None] = '0005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('overrides', sa.Column('ended_by', sa.String(length=64), nullable=True))
    op.create_foreign_key(op.f('fk_overrides_ended_by_users'), 'overrides', 'users', ['ended_by'], ['id'])
    op.drop_constraint(op.f('ck_overrides_interval'), 'overrides', type_='check')
    op.create_check_constraint('interval', 'overrides', 'starts_at <= ends_at')


def downgrade() -> None:
    # The old schema cannot hold an override of zero length (it used to delete those).
    op.execute('DELETE FROM overrides WHERE starts_at = ends_at')
    op.drop_constraint(op.f('ck_overrides_interval'), 'overrides', type_='check')
    op.create_check_constraint('interval', 'overrides', 'starts_at < ends_at')
    op.drop_constraint(op.f('fk_overrides_ended_by_users'), 'overrides', type_='foreignkey')
    op.drop_column('overrides', 'ended_by')
