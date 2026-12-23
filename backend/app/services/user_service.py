from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import Attendance, FriendshipState
from app.domain.handles import RESERVED_HANDLES, is_valid_handle, normalize_handle
from app.models import Sport, User, UserSport
from app.repositories.attendance_repository import AttendanceRepository
from app.repositories.block_repository import BlockRepository
from app.repositories.friendship_repository import FriendshipRepository
from app.repositories.sport_repository import SportRepository
from app.repositories.user_repository import UserRepository
from app.schemas.user import ProfileUpdate, UserSportItem


class UserNotFoundError(Exception):
    pass


class HandleTakenError(Exception):
    """Another account has this handle."""


class ReservedHandleError(Exception):
    """A handle kept for the service itself, which players cannot take."""


class UnknownSportError(Exception):
    def __init__(self, codes: list[str]) -> None:
        super().__init__(codes)
        self.codes = codes


@dataclass(frozen=True)
class Profile:
    user: User
    friendship: FriendshipState
    # Games per final result; results that never occurred are absent.
    attendance: dict[Attendance, int]


class UserService:
    def __init__(
        self,
        session: AsyncSession,
        users: UserRepository,
        sports: SportRepository,
        friendships: FriendshipRepository,
        blocks: BlockRepository,
        attendance: AttendanceRepository,
    ) -> None:
        self._session = session
        self._users = users
        self._sports = sports
        self._friendships = friendships
        self._blocks = blocks
        self._attendance = attendance

    async def profile_for(self, viewer: User, user_id: int) -> "Profile":
        """A user's profile, their attendance record and how the viewer stands with them.

        A block in either direction hides the profile, with the same answer as for an
        account that does not exist.
        """
        user = await self._users.get(user_id, with_profile=True)
        if user is None or await self._blocks.exists_between(viewer.id, user_id):
            raise UserNotFoundError(user_id)
        return Profile(
            user=user,
            friendship=await self._friendships.state(viewer.id, user_id),
            attendance=await self._attendance.counts(user_id),
        )

    async def search(self, viewer: User, nickname: str, limit: int) -> Sequence[User]:
        return await self._users.search_by_nickname(nickname, viewer.id, limit)

    async def find_by_handle(self, viewer: User, handle: str) -> Sequence[User]:
        """The one player with this handle, as a list like the nickname search.

        The whole handle has to be typed: nobody can list accounts by trying prefixes.
        """
        handle = normalize_handle(handle)
        if not is_valid_handle(handle):
            return []
        found = await self._users.find_by_handle(handle, viewer.id)
        return [found] if found else []

    async def handle_available(self, handle: str, *, viewer: User | None = None) -> bool:
        """Whether a sign-up or a profile change could take this handle right now."""
        if not is_valid_handle(handle) or handle in RESERVED_HANDLES:
            return False
        holder = await self._users.get_by_handle(handle)
        return holder is None or (viewer is not None and holder.id == viewer.id)

    async def list_friends(self, user: User) -> Sequence[User]:
        return await self._friendships.list_friends(user.id)

    async def list_sports(self) -> Sequence[Sport]:
        return await self._sports.list()

    async def update_profile(self, user: User, changes: ProfileUpdate) -> User:
        fields = changes.model_dump(exclude_unset=True)
        # nickname is NOT NULL; null for it means "leave as is".
        if fields.get("nickname") is None:
            fields.pop("nickname", None)
        if "nickname" in fields:
            fields["nickname"] = fields["nickname"].strip()
        # handle is set for every live account; null for it means "leave as is" too.
        if fields.get("handle") is None or fields["handle"] == user.handle:
            # Unchanged (the app sends the ID with every save): keep it, even a reserved
            # one an admin set by hand.
            fields.pop("handle", None)
        elif fields["handle"] in RESERVED_HANDLES:
            raise ReservedHandleError(fields["handle"])
        for name, value in fields.items():
            setattr(user, name, value)
        try:
            # The unique constraint decides when two people ask for one handle at once.
            await self._session.commit()
        except IntegrityError:
            await self._session.rollback()
            raise HandleTakenError from None
        return user

    async def replace_sports(self, user: User, items: list[UserSportItem]) -> User:
        """Set the user's sports to exactly this list (PUT semantics)."""
        codes = {item.sport for item in items}
        known = await self._sports.get_by_codes(codes)
        unknown = sorted(codes - known.keys())
        if unknown:
            raise UnknownSportError(unknown)

        current = {row.sport_id: row for row in user.sports}
        wanted = {known[item.sport].id: item for item in items}
        # Update in place where possible so unchanged rows are not deleted and re-inserted.
        user.sports = [
            _upsert(current.get(sport_id), user, known[item.sport], item)
            for sport_id, item in wanted.items()
        ]
        await self._session.commit()
        await self._session.refresh(user, ["sports"])
        return user


def _upsert(row: UserSport | None, user: User, sport: Sport, item: UserSportItem) -> UserSport:
    if row is None:
        return UserSport(user=user, sport=sport, skill_level=item.skill_level)
    row.skill_level = item.skill_level
    return row
