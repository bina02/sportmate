from datetime import UTC, datetime

from sqlalchemy import Select, func, select, union
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.domain.account_keys import account_key
from app.domain.enums import AccountKeyKind
from app.models import AccountKey, User


def same_person(user_ids: Select) -> Select:
    """(owner_id, member_id) rows: each user in `user_ids` with every account that shares
    one of its keys, deleted ones included, and with itself.

    Attendance queries join on this so that a new account that verified the phone (or
    LINE account) of a deleted one carries that account's record.
    """
    owners = user_ids.subquery()
    mine = AccountKey.__table__.alias("mine")
    theirs = AccountKey.__table__.alias("theirs")
    shared = (
        select(mine.c.user_id.label("owner_id"), theirs.c.user_id.label("member_id"))
        .join(theirs, (theirs.c.kind == mine.c.kind) & (theirs.c.key_hash == mine.c.key_hash))
        .where(mine.c.user_id.in_(select(owners)))
    )
    itself = select(owners.c[0].label("owner_id"), owners.c[0].label("member_id"))
    # UNION, not UNION ALL: an account and its key's own row would otherwise count twice.
    return select(union(shared, itself).subquery())


class AccountKeyRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def lock(self, kind: AccountKeyKind, key_hash: bytes) -> None:
        """Serialise claims of one key until the transaction ends.

        The hash is not unique (deleted accounts keep theirs), so "at most one active
        account per phone" is a check, and this lock keeps two accounts from passing it
        at the same time.
        """
        lock_key = func.hashtextextended(f"account_key:{kind.value}:{key_hash.hex()}", 0)
        await self._session.execute(select(func.pg_advisory_xact_lock(lock_key)))

    async def active_holder(self, kind: AccountKeyKind, key_hash: bytes) -> int | None:
        """The account that is not deleted and holds this key, if any."""
        stmt = (
            select(AccountKey.user_id)
            .join(User, User.id == AccountKey.user_id)
            .where(
                AccountKey.kind == kind,
                AccountKey.key_hash == key_hash,
                User.deleted_at.is_(None),
            )
            .limit(1)
        )
        return await self._session.scalar(stmt)

    async def get(self, user_id: int, kind: AccountKeyKind) -> bytes | None:
        return await self._session.scalar(
            select(AccountKey.key_hash).where(
                AccountKey.user_id == user_id, AccountKey.kind == kind
            )
        )

    async def put(self, user_id: int, kind: AccountKeyKind, key_hash: bytes) -> None:
        """Keep the key for the user; an existing key of that kind stays as it is."""
        stmt = insert(AccountKey).values(user_id=user_id, kind=kind, key_hash=key_hash)
        await self._session.execute(stmt.on_conflict_do_nothing(index_elements=["user_id", "kind"]))

    async def keep_line(self, user: User, line_subject: str) -> None:
        """Keep the LINE account's key and count the user as verified.

        Written when LINE is linked or used to sign up, and again on deletion (and on
        unlinking) for accounts linked before keys existed, so the key is there after
        the LINE link itself is deleted. An account keeps the first LINE key it got: a
        different LINE account linked later is a way to log in but verifies nothing,
        or one LINE account could verify an account without being held by it.
        """
        key_hash = line_key(line_subject)
        await self.put(user.id, AccountKeyKind.LINE, key_hash)
        if user.identity_verified_at is None and (
            await self.get(user.id, AccountKeyKind.LINE) == key_hash
        ):
            user.identity_verified_at = datetime.now(UTC)


def line_key(line_subject: str) -> bytes:
    return account_key(get_settings().account_key_secret, AccountKeyKind.LINE, line_subject)
