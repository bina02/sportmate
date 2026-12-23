"""Players report each other; admins decide; enough unrelated reports hold an account.

See docs/reports.md.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import (
    AgeGroup,
    ConversationType,
    NotificationKind,
    ReportReason,
    ReportStatus,
    SanctionKind,
)
from app.domain.notifications import Notification
from app.domain.school import age_group
from app.models import Game, Message, Report, Sanction, User
from app.repositories.block_repository import BlockRepository
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.friendship_repository import FriendshipRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.report_repository import OpenCase, ReportRepository, SanctionRepository
from app.repositories.user_repository import UserRepository
from app.services.user_service import UserNotFoundError

# A report on one person by the same reporter, at most once in this long.
REPORT_AGAIN_AFTER = timedelta(days=1)
REPORT_LIMIT_WINDOW = timedelta(days=1)
# Messages shown before and after a reported one on the admin page.
MESSAGE_CONTEXT = 5


class ReportError(Exception):
    """A report or decision that the rules turn down."""


class SelfReportError(ReportError):
    pass


class AlreadyReportedError(ReportError):
    pass


class ReportLimitError(ReportError):
    pass


class ReportedMessageNotFoundError(ReportError):
    """No such message by this player in a conversation the reporter can read."""


class ReportedGameNotFoundError(ReportError):
    """No such game, or the two players were not both in it."""


class InvalidDecisionError(ReportError):
    pass


@dataclass(frozen=True)
class ReportDraft:
    target_id: int
    reason: ReportReason
    note: str | None = None
    message_id: int | None = None
    game_id: int | None = None
    block: bool = True


@dataclass(frozen=True)
class ReportView:
    report: Report
    reporter: User | None
    messages: list[Message]
    game: Game | None


@dataclass(frozen=True)
class CaseView:
    target: User
    restriction: Sanction | None
    sanctions: Sequence[Sanction]
    reports: list[ReportView]
    senders: dict[int, User]


class Decision:
    WARNING = "WARNING"
    SUSPENSION = "SUSPENSION"
    BAN = "BAN"
    DISMISS = "DISMISS"


def profile_snapshot(user: User) -> dict:
    return {
        "nickname": user.nickname,
        "handle": user.handle,
        "bio": user.bio,
        "avatar_url": user.avatar_url,
        "photos": [photo.url for photo in user.photos],
    }


def _is_minor(user: User | None) -> bool:
    return user is not None and age_group(user.birth_date) != AgeGroup.ADULT


def unrelated_count(reporters: Sequence[int], related: set[frozenset[int]]) -> int:
    """How many of the reporters count, taking them in order and skipping anyone
    related to one already counted (friends, or two accounts of one person).

    Greedy, not the largest possible set: it only has to make sure that a group of
    friends counts as one voice, and it never counts more than there are.
    """
    counted: list[int] = []
    for reporter in reporters:
        if all(frozenset((reporter, other)) not in related for other in counted):
            counted.append(reporter)
    return len(counted)


class ReportService:
    def __init__(
        self,
        session: AsyncSession,
        reports: ReportRepository,
        sanctions: SanctionRepository,
        users: UserRepository,
        conversations: ConversationRepository,
        friendships: FriendshipRepository,
        blocks: BlockRepository,
        notifications: NotificationRepository,
        *,
        hold_reporters: int,
        hold_window: timedelta,
        limit_per_day: int,
        verified_reporters_only: bool,
    ) -> None:
        self._session = session
        self._reports = reports
        self._sanctions = sanctions
        self._users = users
        self._conversations = conversations
        self._friendships = friendships
        self._blocks = blocks
        self._notifications = notifications
        self._hold_reporters = hold_reporters
        self._hold_window = hold_window
        self._limit_per_day = limit_per_day
        self._verified_only = verified_reporters_only

    # Players

    async def report(self, reporter: User, draft: ReportDraft, now: datetime | None = None) -> None:
        """File a report. The reported player is not told."""
        now = now or datetime.now(UTC)
        if draft.target_id == reporter.id:
            raise SelfReportError(draft.target_id)
        target = await self._users.get(draft.target_id)
        if target is None or target.is_deleted:
            raise UserNotFoundError(draft.target_id)
        if draft.message_id is not None:
            await self._check_message(reporter, target, draft.message_id)
        if draft.game_id is not None:
            players = await self._reports.in_game(draft.game_id, [reporter.id, target.id])
            if players != {reporter.id, target.id}:
                raise ReportedGameNotFoundError(draft.game_id)

        await self._reports.lock_target(target.id)
        if await self._reports.reported_since(reporter.id, target.id, now - REPORT_AGAIN_AFTER):
            raise AlreadyReportedError(target.id)
        if self._limit_per_day > 0:
            sent = await self._reports.count_by_reporter_since(
                reporter.id, now - REPORT_LIMIT_WINDOW
            )
            if sent >= self._limit_per_day:
                raise ReportLimitError(reporter.id)

        await self._users.load_photos(target)
        self._reports.add(
            Report(
                reporter_id=reporter.id,
                target_id=target.id,
                reason=draft.reason,
                note=draft.note,
                message_id=draft.message_id,
                game_id=draft.game_id,
                profile_snapshot=profile_snapshot(target),
                urgent=draft.reason == ReportReason.SEXUAL
                and (_is_minor(reporter) or _is_minor(target)),
            )
        )
        if draft.block:
            await self._friendships.lock_pair(reporter.id, target.id)
            await self._friendships.delete_between(reporter.id, target.id)
            await self._blocks.add(reporter.id, target.id)
        await self._session.flush()
        await self._hold_if_due(target, now)
        await self._session.commit()

    async def restriction(self, user: User, now: datetime | None = None) -> Sanction | None:
        return await self._sanctions.restriction(user.id, now or datetime.now(UTC))

    async def _check_message(self, reporter: User, target: User, message_id: int) -> None:
        message = await self._session.get(Message, message_id)
        if message is None or message.sender_id != target.id:
            raise ReportedMessageNotFoundError(message_id)
        conversation = await self._conversations.get(message.conversation_id)
        if conversation is None:
            raise ReportedMessageNotFoundError(message_id)
        if conversation.type == ConversationType.DM:
            members = await self._conversations.dm_member_ids(conversation.id)
        else:
            members = await self._conversations.game_member_ids(conversation.game_id)
        # A player who left a finished game's chat can still report what was said there.
        if reporter.id not in members and not await self._conversations.has_left(
            conversation.id, reporter.id
        ):
            raise ReportedMessageNotFoundError(message_id)

    async def _hold_if_due(self, target: User, now: datetime) -> None:
        """Hold the account when enough unrelated players have open reports on it.

        Runs under the target's lock, so two reports at once place one hold.
        """
        if self._hold_reporters <= 0:
            return
        if await self._sanctions.restriction(target.id, now) is not None:
            return
        reporters = await self._reports.open_reporters(
            target.id, now - self._hold_window, verified_only=self._verified_only
        )
        if len(reporters) < self._hold_reporters:
            return
        related = await self._reports.related_pairs(reporters)
        if unrelated_count(reporters, related) < self._hold_reporters:
            return
        sanction = Sanction(user_id=target.id, kind=SanctionKind.HOLD)
        self._sanctions.add(sanction)
        await self._session.flush()
        await self._notify(target.id, sanction)

    # Admins

    async def open_cases(self) -> list[OpenCase]:
        """Urgent ones first, then held accounts, then by how many reported them."""
        cases = await self._reports.open_cases()
        return sorted(
            cases,
            key=lambda c: (not c.urgent, not c.held, -c.reporters, -c.latest_at.timestamp()),
        )

    async def case(self, target_id: int, now: datetime | None = None) -> CaseView:
        now = now or datetime.now(UTC)
        target = await self._users.get(target_id)
        if target is None:
            raise UserNotFoundError(target_id)
        await self._users.load_photos(target)
        reports = await self._reports.about(target_id)
        reporters = await self._reports.users({r.reporter_id for r in reports if r.reporter_id})
        threads = await self._reports.messages_around(
            {r.message_id for r in reports if r.message_id}, context=MESSAGE_CONTEXT
        )
        games = await self._reports.games({r.game_id for r in reports if r.game_id})
        senders = await self._reports.users(
            {m.sender_id for thread in threads.values() for m in thread}
        )
        return CaseView(
            target=target,
            restriction=await self._sanctions.restriction(target_id, now),
            sanctions=await self._sanctions.history(target_id),
            reports=[
                ReportView(
                    report=r,
                    reporter=reporters.get(r.reporter_id) if r.reporter_id else None,
                    messages=threads.get(r.message_id, []) if r.message_id else [],
                    game=games.get(r.game_id) if r.game_id else None,
                )
                for r in reports
            ],
            senders=senders,
        )

    async def decide(
        self,
        admin: User,
        target_id: int,
        action: str,
        *,
        days: int | None = None,
        note: str | None = None,
        now: datetime | None = None,
    ) -> Sanction | None:
        """Close the open reports on the person with a decision.

        Any decision ends a hold. A suspension or ban replaces one in force; a warning
        or dismissal leaves an earlier suspension or ban as it is.
        """
        now = now or datetime.now(UTC)
        target = await self._users.get(target_id)
        if target is None:
            raise UserNotFoundError(target_id)
        if target_id == admin.id:
            raise InvalidDecisionError("You cannot decide on yourself")
        if (action == Decision.SUSPENSION) != (days is not None):
            raise InvalidDecisionError("days goes with SUSPENSION, and only with it")
        await self._reports.lock_target(target_id)

        restricting = action in (Decision.SUSPENSION, Decision.BAN)
        await self._sanctions.lift(target_id, now, holds_only=not restricting)
        sanction = None
        if action != Decision.DISMISS:
            sanction = Sanction(
                user_id=target_id,
                kind=SanctionKind(action),
                ends_at=now + timedelta(days=days) if days is not None else None,
                decided_by=admin.id,
                note=note,
            )
            self._sanctions.add(sanction)
            await self._session.flush()
            await self._notify(target_id, sanction)
        await self._reports.resolve_open(
            target_id,
            status=ReportStatus.DISMISSED if sanction is None else ReportStatus.ACTIONED,
            admin_id=admin.id,
            sanction_id=sanction.id if sanction else None,
            now=now,
        )
        await self._session.commit()
        return sanction

    async def lift(self, admin: User, target_id: int, now: datetime | None = None) -> None:
        """End every hold, suspension and ban in force on the person."""
        if await self._users.get(target_id) is None:
            raise UserNotFoundError(target_id)
        await self._reports.lock_target(target_id)
        await self._sanctions.lift(target_id, now or datetime.now(UTC), holds_only=False)
        await self._session.commit()

    async def _notify(self, user_id: int, sanction: Sanction) -> None:
        await self._notifications.enqueue(
            [
                Notification(
                    user_id=user_id,
                    kind=NotificationKind.ACCOUNT_SANCTIONED,
                    dedupe_key=f"account_sanctioned:{sanction.id}",
                    data={
                        "kind": sanction.kind.value,
                        "ends_at": sanction.ends_at.isoformat() if sanction.ends_at else None,
                        "note": sanction.note,
                    },
                )
            ]
        )
