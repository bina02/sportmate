"""LINE sign-ups verify a phone too: clear the verification LINE stood in for

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-17 09:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Accounts that were counted as verified only because they use LINE, without a
    # phone verified by SMS, are asked for one on their next sign-in
    # (docs/phone-verification.md). Their games and record stay as they are.
    op.execute(
        "UPDATE users SET identity_verified_at = NULL"
        " WHERE identity_verified_at IS NOT NULL AND NOT EXISTS ("
        "   SELECT 1 FROM account_keys"
        "   WHERE account_keys.user_id = users.id AND account_keys.kind = 'PHONE')"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE users SET identity_verified_at = now() FROM user_identities"
        " WHERE user_identities.user_id = users.id AND user_identities.provider = 'line'"
        " AND users.identity_verified_at IS NULL"
    )
