from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, LargeBinary, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.enums import AccountKeyKind
from app.models._types import pg_enum
from app.models.base import Base


class AccountKey(Base):
    """A keyed hash of something that identifies the person behind an account.

    Only HMAC-SHA256(ACCOUNT_KEY_SECRET, kind:value) is stored, never the phone number
    or LINE id. The row outlives the account (退会 does not delete it), so a new account
    that verifies the same phone, or signs up with the same LINE account, is recognised
    and inherits the old attendance record. See docs/phone-verification.md.

    The hash is not unique: a deleted account and its successor share it. That an
    active account holds a phone at most once is checked under an advisory lock.
    """

    __tablename__ = "account_keys"
    __table_args__ = (
        UniqueConstraint("user_id", "kind"),
        Index("ix_account_keys_kind_hash", "kind", "key_hash"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[AccountKeyKind] = mapped_column(pg_enum(AccountKeyKind, "account_key_kind"))
    key_hash: Mapped[bytes] = mapped_column(LargeBinary(32))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
