"""social login identities; age group from birth date instead of student type

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-15 12:13:58.515910

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "user_identities",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("provider", sa.Enum("google", "line", name="auth_provider"), nullable=False),
        sa.Column("subject", sa.String(length=255), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_identities_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_identities")),
        sa.UniqueConstraint(
            "provider", "subject", name=op.f("uq_user_identities_provider_subject")
        ),
        sa.UniqueConstraint(
            "user_id", "provider", name=op.f("uq_user_identities_user_id_provider")
        ),
    )
    op.alter_column("users", "email", existing_type=sa.VARCHAR(length=255), nullable=True)
    op.alter_column("users", "password_hash", existing_type=sa.VARCHAR(length=255), nullable=True)

    # The age group is now worked out from the birth date on every read.
    op.drop_column("users", "student_type")
    op.execute("DROP TYPE student_type")


def downgrade() -> None:
    student_type = sa.Enum("NONE", "JUNIOR_HIGH", "HIGH_SCHOOL", "UNIVERSITY", name="student_type")
    student_type.create(op.get_bind())
    op.add_column(
        "users",
        sa.Column("student_type", student_type, server_default="NONE", nullable=False),
    )
    # Accounts made with LINE/Google have no password (and maybe no email), which the
    # old schema requires. Deleting them fails once they have played or hosted games,
    # so give them values that can never sign in instead (no hash verifies "!").
    op.execute(
        "UPDATE users SET email = COALESCE(email, 'social-' || id || '@invalid'),"
        " password_hash = COALESCE(password_hash, '!')"
        " WHERE password_hash IS NULL OR email IS NULL"
    )
    op.alter_column("users", "password_hash", existing_type=sa.VARCHAR(length=255), nullable=False)
    op.alter_column("users", "email", existing_type=sa.VARCHAR(length=255), nullable=False)
    op.drop_table("user_identities")
    op.execute("DROP TYPE auth_provider")
