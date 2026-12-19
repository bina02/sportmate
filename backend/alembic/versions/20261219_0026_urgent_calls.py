"""urgent calls: substitutes during the game, and leaving early on the record

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-19 15:00:00

When a player does not turn up or has to leave, the host can call for substitutes
while the game is on (urgent_calls). A substitute's participation points at the call
it came from (urgent_call_id); such a seat is counted in the call, not in
games.current_count. Leaving during the game becomes a result of its own
(attendance LEFT_EARLY) unless the host confirmed a reason that excuses it
(leave_confirmed_by_host).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ADD VALUE cannot run inside a transaction block on older PostgreSQL releases.
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE attendance ADD VALUE IF NOT EXISTS 'LEFT_EARLY'")
    op.create_table(
        "urgent_calls",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("game_id", sa.BigInteger(), nullable=False),
        sa.Column("opened_by_id", sa.BigInteger(), nullable=False),
        sa.Column("seats", sa.SmallInteger(), nullable=False),
        sa.Column("filled", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column(
            "status",
            sa.Enum("OPEN", "FILLED", "CLOSED", name="urgent_call_status"),
            nullable=False,
        ),
        sa.Column("closes_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "filled BETWEEN 0 AND seats", name=op.f("ck_urgent_calls_filled_within_seats")
        ),
        sa.CheckConstraint("seats > 0", name=op.f("ck_urgent_calls_seats_positive")),
        sa.ForeignKeyConstraint(
            ["game_id"],
            ["games.id"],
            name=op.f("fk_urgent_calls_game_id_games"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["opened_by_id"], ["users.id"], name=op.f("fk_urgent_calls_opened_by_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_urgent_calls")),
    )
    op.create_index(op.f("ix_urgent_calls_game_id"), "urgent_calls", ["game_id"], unique=False)
    op.create_index(
        "uq_urgent_calls_open_game",
        "urgent_calls",
        ["game_id"],
        unique=True,
        postgresql_where=sa.text("status = 'OPEN'"),
    )
    op.add_column(
        "participations",
        sa.Column("leave_confirmed_by_host", sa.Boolean(), server_default="false", nullable=False),
    )
    op.add_column("participations", sa.Column("urgent_call_id", sa.BigInteger(), nullable=True))
    op.create_index(
        "ix_participations_urgent_call_id",
        "participations",
        ["urgent_call_id"],
        unique=False,
        postgresql_where=sa.text("urgent_call_id IS NOT NULL"),
    )
    op.create_foreign_key(
        op.f("fk_participations_urgent_call_id_urgent_calls"),
        "participations",
        "urgent_calls",
        ["urgent_call_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    # PostgreSQL cannot drop an enum value; LEFT_EARLY stays in the type. Before this
    # revision a player who left early counted as attended.
    op.execute("UPDATE participations SET attendance = 'ATTENDED' WHERE attendance = 'LEFT_EARLY'")
    op.drop_constraint(
        op.f("fk_participations_urgent_call_id_urgent_calls"), "participations", type_="foreignkey"
    )
    op.drop_index(
        "ix_participations_urgent_call_id",
        table_name="participations",
        postgresql_where=sa.text("urgent_call_id IS NOT NULL"),
    )
    op.drop_column("participations", "urgent_call_id")
    op.drop_column("participations", "leave_confirmed_by_host")
    op.drop_index(
        "uq_urgent_calls_open_game",
        table_name="urgent_calls",
        postgresql_where=sa.text("status = 'OPEN'"),
    )
    op.drop_index(op.f("ix_urgent_calls_game_id"), table_name="urgent_calls")
    op.drop_table("urgent_calls")
    op.execute("DROP TYPE urgent_call_status")
