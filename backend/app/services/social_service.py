from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import FriendshipState, FriendshipStatus, NotificationKind
from app.domain.notifications import Notification
from app.models import User
from app.repositories.block_repository import BlockRepository
from app.repositories.friendship_repository import FriendshipRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.user_repository import UserRepository
from app.services.user_service import UserNotFoundError


class SocialError(Exception):
    """A request that the friend and block rules turn down."""


class SelfTargetError(SocialError):
    pass


class AlreadyFriendsError(SocialError):
    pass


class AlreadyRequestedError(SocialError):
    pass


class FriendRequestNotFoundError(SocialError):
    pass


class NotFriendsError(SocialError):
    pass


@dataclass(frozen=True)
class FriendRequests:
    incoming: Sequence[User]
    outgoing: Sequence[User]


class SocialService:
    """Friend requests and blocks.

    A block is one-directional and silent: the blocked user is never told, and to them
    the blocker simply looks like an account that does not exist.
    """

    def __init__(
        self,
        session: AsyncSession,
        users: UserRepository,
        friendships: FriendshipRepository,
        blocks: BlockRepository,
        notifications: NotificationRepository,
    ) -> None:
        self._session = session
        self._users = users
        self._friendships = friendships
        self._blocks = blocks
        self._notifications = notifications

    async def list_friends(self, user: User) -> Sequence[User]:
        return await self._friendships.list_friends(user.id)

    async def list_requests(self, user: User) -> FriendRequests:
        return FriendRequests(
            incoming=await self._friendships.incoming_requests(user.id),
            outgoing=await self._friendships.outgoing_requests(user.id),
        )

    async def send_request(self, user: User, target_id: int) -> FriendshipState:
        """Ask to be friends. Returns FRIENDS when the other side had already asked.

        Two people who each send a request are friends at once: neither has to answer
        the other's.
        """
        await self._visible_target(user, target_id)
        await self._friendships.lock_pair(user.id, target_id)
        # Again under the lock: a block may have landed while we waited for it.
        if await self._blocks.exists_between(user.id, target_id):
            raise UserNotFoundError(target_id)
        row = await self._friendships.between(user.id, target_id)
        if row is None:
            self._friendships.add(user.id, target_id)
            await self._notify(NotificationKind.FRIEND_REQUEST, to=target_id, sender=user)
            state = FriendshipState.REQUEST_SENT
        elif row.status == FriendshipStatus.ACCEPTED:
            raise AlreadyFriendsError(target_id)
        elif row.user_id == user.id:
            raise AlreadyRequestedError(target_id)
        else:
            row.status = FriendshipStatus.ACCEPTED
            await self._notify(NotificationKind.FRIEND_ACCEPTED, to=target_id, sender=user)
            state = FriendshipState.FRIENDS
        await self._session.commit()
        return state

    async def accept_request(self, user: User, requester_id: int) -> None:
        await self._friendships.lock_pair(user.id, requester_id)
        row = await self._friendships.between(user.id, requester_id)
        if row is None or row.status != FriendshipStatus.PENDING or row.user_id != requester_id:
            raise FriendRequestNotFoundError(requester_id)
        row.status = FriendshipStatus.ACCEPTED
        await self._notify(NotificationKind.FRIEND_ACCEPTED, to=requester_id, sender=user)
        await self._session.commit()

    async def remove_request(self, user: User, other_id: int) -> None:
        """Decline a request received from `other_id`, or withdraw one sent to them.

        The sender is not told about a decline, and may ask again later.
        """
        await self._friendships.lock_pair(user.id, other_id)
        row = await self._friendships.between(user.id, other_id)
        if row is None or row.status != FriendshipStatus.PENDING:
            raise FriendRequestNotFoundError(other_id)
        await self._friendships.delete(row)
        await self._session.commit()

    async def unfriend(self, user: User, other_id: int) -> None:
        await self._friendships.lock_pair(user.id, other_id)
        row = await self._friendships.between(user.id, other_id)
        if row is None or row.status != FriendshipStatus.ACCEPTED:
            raise NotFriendsError(other_id)
        await self._friendships.delete(row)
        await self._session.commit()

    async def list_blocked(self, user: User) -> Sequence[User]:
        return await self._blocks.list_blocked(user.id)

    async def block(self, user: User, target_id: int) -> None:
        """Block a user. Ends the friendship and drops any request between the two."""
        if target_id == user.id:
            raise SelfTargetError(target_id)
        if await self._users.get(target_id) is None:
            raise UserNotFoundError(target_id)
        await self._friendships.lock_pair(user.id, target_id)
        await self._friendships.delete_between(user.id, target_id)
        await self._blocks.add(user.id, target_id)
        await self._session.commit()

    async def unblock(self, user: User, target_id: int) -> None:
        """Lift a block. The friendship it ended does not come back."""
        await self._blocks.remove(user.id, target_id)
        await self._session.commit()

    async def _visible_target(self, user: User, target_id: int) -> User:
        if target_id == user.id:
            raise SelfTargetError(target_id)
        target = await self._users.get(target_id)
        if target is None or await self._blocks.exists_between(user.id, target_id):
            raise UserNotFoundError(target_id)
        return target

    async def _notify(self, kind: NotificationKind, *, to: int, sender: User) -> None:
        # One per pair, kind and day: asking again after a decline does not ring the
        # other person's phone a second time the same day.
        today = datetime.now(UTC).date().isoformat()
        await self._notifications.enqueue(
            [
                Notification(
                    user_id=to,
                    kind=kind,
                    dedupe_key=f"{kind.value.lower()}:{sender.id}:{to}:{today}",
                    data={"user_id": sender.id, "nickname": sender.nickname},
                )
            ]
        )
