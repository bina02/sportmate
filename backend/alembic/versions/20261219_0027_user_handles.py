"""user handles: a unique ID friends can search for

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-19 20:00:00

Nicknames are not unique, so there was no sure way to find one particular person.
users.handle is that: lowercase letters, digits and `_`, 3-20 characters, unique.
New accounts pick theirs when signing up. Accounts that already exist get `user<id>`
(the id is already in their profile's address) and can change it in the profile
editor. A deleted account has none, which frees its handle.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("handle", sa.String(length=20), nullable=True))
    op.execute("UPDATE users SET handle = 'user' || id WHERE deleted_at IS NULL")
    op.create_unique_constraint(op.f("uq_users_handle"), "users", ["handle"])


def downgrade() -> None:
    op.drop_constraint(op.f("uq_users_handle"), "users", type_="unique")
    op.drop_column("users", "handle")
