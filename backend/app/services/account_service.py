import asyncio
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import verify_password
from app.domain.enums import AuthProvider
from app.models import User
from app.repositories.account_key_repository import AccountKeyRepository
from app.repositories.identity_repository import IdentityRepository
from app.repositories.user_repository import UserRepository
from app.services.profile_photo_service import ProfilePhotoService
from app.services.withdrawal_service import WithdrawalService

# What other players see in place of a deleted account: in games it played or hosted,
# in game chats and in DMs.
DELETED_NICKNAME = "退会したユーザー"


class PasswordMismatchError(Exception):
    """The password given to confirm the deletion is wrong or missing."""


class AccountService:
    """Deleting one's own account (退会).

    The account is anonymised rather than removed: the row stays, because games,
    results, host transfers and chat messages point at it, and other players' history
    should not change under them. Everything that identifies the person (email,
    password, birth date, photo, bio, area, sports) is wiped, and every link to other
    people, devices and LINE/Google accounts is deleted. The email and the social
    accounts are then free, so the same person can sign up again as a new account.
    """

    def __init__(
        self,
        session: AsyncSession,
        users: UserRepository,
        withdrawals: WithdrawalService,
        photos: ProfilePhotoService,
    ) -> None:
        self._session = session
        self._users = users
        self._withdrawals = withdrawals
        self._photos = photos

    async def delete(self, user: User, password: str | None) -> list[int]:
        """Delete the account. Returns the ids of the games it hosted that were called off.

        An account with a password must give it again. One made with LINE or Google
        and no password has nothing to check; the app asks for an explicit
        confirmation instead.
        """
        if user.password_hash is not None and not await asyncio.to_thread(
            verify_password, password or "", user.password_hash
        ):
            raise PasswordMismatchError

        now = datetime.now(UTC)
        # First lock on the user, as in every path that changes a user's games.
        await self._users.lock(user.id)
        called_off = await self._withdrawals.leave_all_upcoming(user, now)
        # The LINE link is deleted below, but a key made from it stays, like the phone's,
        # so signing up again with the same LINE account brings the record back
        # (docs/phone-verification.md). Linked before keys existed: written now.
        keys = AccountKeyRepository(self._session)
        for identity in await IdentityRepository(self._session).list_for_user(user.id):
            if identity.provider == AuthProvider.LINE:
                await keys.keep_line(user, identity.subject)
        await self._wipe(user, now)
        return called_off

    async def retire(self, user: User) -> None:
        """Retire a new, empty account whose login moved to an existing one.

        Commits the caller's transaction too (PhoneVerificationService.merge). The new
        account had no games, friends or messages, so there is nothing to leave.
        """
        await self._wipe(user, datetime.now(UTC))

    async def _wipe(self, user: User, now: datetime) -> None:
        await self._users.delete_links(user.id)
        # The row stays, so the photos' ON DELETE CASCADE never fires: remove them here.
        pictures = await self._photos.detach_all(user)

        user.deleted_at = now
        user.email = None
        user.password_hash = None
        user.nickname = DELETED_NICKNAME
        user.handle = None
        user.bio = None
        user.home_area = None
        user.birth_date = None
        await self._session.commit()
        # Stored files go only once the rows are gone (S3 on AWS).
        await self._photos.discard_all(pictures)
