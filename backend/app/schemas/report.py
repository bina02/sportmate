from datetime import datetime
from typing import Any, Literal, Self

from pydantic import BaseModel, Field, model_validator

from app.domain.enums import ReportReason, ReportStatus, SanctionKind
from app.models import Sanction
from app.repositories.report_repository import OpenCase
from app.schemas.participation import Member
from app.services.report_service import CaseView, ReportDraft, ReportView


class ReportCreate(BaseModel):
    user_id: int
    reason: ReportReason
    note: str | None = Field(None, max_length=500)
    message_id: int | None = Field(None, description="A chat message of theirs")
    game_id: int | None = Field(None, description="A game you were both in")
    block: bool = Field(True, description="Also block them, as PUT /blocks/{id} does")

    def draft(self) -> ReportDraft:
        note = (self.note or "").strip() or None
        return ReportDraft(
            target_id=self.user_id,
            reason=self.reason,
            note=note,
            message_id=self.message_id,
            game_id=self.game_id,
            block=self.block,
        )


class SanctionRead(BaseModel):
    id: int
    kind: SanctionKind
    created_at: datetime
    ends_at: datetime | None
    note: str | None
    lifted_at: datetime | None
    automatic: bool

    @classmethod
    def build(cls, s: Sanction) -> Self:
        return cls(
            id=s.id,
            kind=s.kind,
            created_at=s.created_at,
            ends_at=s.ends_at,
            note=s.note,
            lifted_at=s.lifted_at,
            automatic=s.decided_by is None,
        )


class Restriction(BaseModel):
    """What keeps the signed-in player from joining, hosting and messaging."""

    restricted: bool
    kind: SanctionKind | None = None
    ends_at: datetime | None = Field(None, description="None: until an admin lifts it")
    note: str | None = None

    @classmethod
    def build(cls, sanction: Sanction | None) -> Self:
        if sanction is None:
            return cls(restricted=False)
        return cls(
            restricted=True, kind=sanction.kind, ends_at=sanction.ends_at, note=sanction.note
        )


class CaseSummary(BaseModel):
    user: Member
    handle: str | None
    open_reports: int
    reporters: int
    latest_at: datetime
    reasons: list[ReportReason]
    urgent: bool = Field(description="A sexual report with a minor on either side")
    held: bool = Field(description="Restricted now (automatic hold, suspension or ban)")

    @classmethod
    def build(cls, case: OpenCase) -> Self:
        user = case.target
        return cls(
            user=Member.from_user(user),
            handle=user.handle,
            open_reports=case.open_reports,
            reporters=case.reporters,
            latest_at=case.latest_at,
            reasons=case.reasons,
            urgent=case.urgent,
            held=case.held,
        )


class ContextMessage(BaseModel):
    id: int
    sender_id: int
    sender_nickname: str
    body: str
    created_at: datetime
    reported: bool


class GameRef(BaseModel):
    id: int
    title: str
    starts_at: datetime


class ReportRead(BaseModel):
    id: int
    reason: ReportReason
    note: str | None
    status: ReportStatus
    created_at: datetime
    reporter: Member | None = Field(description="None when the reporter deleted their account")
    profile_snapshot: dict[str, Any]
    messages: list[ContextMessage] = Field(
        description="The reported message with the ones around it, oldest first"
    )
    game: GameRef | None
    urgent: bool

    @classmethod
    def build(cls, view: ReportView, senders: dict) -> Self:
        r = view.report
        return cls(
            id=r.id,
            reason=r.reason,
            note=r.note,
            status=r.status,
            created_at=r.created_at,
            reporter=Member.from_user(view.reporter) if view.reporter else None,
            profile_snapshot=r.profile_snapshot,
            messages=[
                ContextMessage(
                    id=m.id,
                    sender_id=m.sender_id,
                    sender_nickname=senders[m.sender_id].nickname if m.sender_id in senders else "",
                    body=m.body,
                    created_at=m.created_at,
                    reported=m.id == r.message_id,
                )
                for m in view.messages
            ],
            game=GameRef(id=view.game.id, title=view.game.title, starts_at=view.game.starts_at)
            if view.game
            else None,
            urgent=r.urgent,
        )


class CaseRead(BaseModel):
    user: Member
    handle: str | None
    bio: str | None
    joined_at: datetime
    deleted: bool
    restriction: Restriction
    sanctions: list[SanctionRead]
    reports: list[ReportRead]

    @classmethod
    def build(cls, case: CaseView) -> Self:
        u = case.target
        return cls(
            user=Member.from_user(u),
            handle=u.handle,
            bio=u.bio,
            joined_at=u.created_at,
            deleted=u.is_deleted,
            restriction=Restriction.build(case.restriction),
            sanctions=[SanctionRead.build(s) for s in case.sanctions],
            reports=[ReportRead.build(r, case.senders) for r in case.reports],
        )


class DecisionCreate(BaseModel):
    action: Literal["DISMISS", "WARNING", "SUSPENSION", "BAN"]
    days: int | None = Field(None, ge=1, le=365, description="SUSPENSION only")
    note: str | None = Field(None, max_length=500, description="Shown to the player")

    @model_validator(mode="after")
    def _days_with_suspension(self) -> Self:
        if (self.action == "SUSPENSION") != (self.days is not None):
            raise ValueError("days goes with SUSPENSION, and only with it")
        return self
