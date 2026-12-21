"""guests: the host approves more guests, and guests need approval by default

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-22 00:30:00

A seated player who wants to bring more guests asks the host
(`participations.requested_guest_count`); the seats are taken when the host says yes.
New games ask the host about applications with guests unless the host turns it off.
Games already posted keep their setting.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("participations", sa.Column("requested_guest_count", sa.SmallInteger()))
    op.create_check_constraint(
        op.f("ck_participations_requested_guest_count_range"),
        "participations",
        "requested_guest_count > guest_count AND requested_guest_count <= 99",
    )
    op.alter_column("games", "guests_need_approval", server_default="true")


def downgrade() -> None:
    op.alter_column("games", "guests_need_approval", server_default="false")
    op.drop_constraint(
        op.f("ck_participations_requested_guest_count_range"), "participations", type_="check"
    )
    op.drop_column("participations", "requested_guest_count")
