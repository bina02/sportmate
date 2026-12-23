"""Reports, the automatic hold, and admin decisions (docs/reports.md)."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.core.database import SessionLocal
from app.domain.enums import NotificationKind, ReportStatus, SanctionKind
from app.models import Report, Sanction, User
from app.services.report_service import unrelated_count
from tests.conftest import bearer
from tests.test_chat import game_chat, open_dm, send
from tests.test_participations import create_game, joined_ok
from tests.test_social import block, get, make_friends, notifications, request_friend, uid

API = "/api/v1"
HOLD_AT = 5


async def report(client, reporter: dict, target: dict, **body: object):
    return await client.post(
        f"{API}/reports",
        headers=bearer(reporter["access_token"]),
        json={"user_id": uid(target), "reason": "HARASSMENT"} | body,
    )


async def reported_ok(client, reporter: dict, target: dict, **body: object) -> None:
    response = await report(client, reporter, target, **body)
    assert response.status_code == 204, response.text


async def restriction(client, user: dict) -> dict:
    response = await get(client, user, "/users/me/restriction")
    assert response.status_code == 200, response.text
    return response.json()


async def reports_on(target: dict) -> list[Report]:
    async with SessionLocal() as session:
        stmt = select(Report).where(Report.target_id == uid(target)).order_by(Report.id)
        return list((await session.scalars(stmt)).all())


async def make_admin(user: dict) -> dict:
    async with SessionLocal() as session:
        await session.execute(update(User).where(User.id == uid(user)).values(is_admin=True))
        await session.commit()
    return user


@pytest.fixture
def people(signup):
    async def _people(n: int, name: str = "通報者") -> list[dict]:
        return [await signup(nickname=f"{name}{i}") for i in range(n)]

    return _people


@pytest.fixture
async def admin(signup) -> dict:
    return await make_admin(await signup(nickname="運営"))


# --- Reporting --------------------------------------------------------------------------


async def test_report_keeps_the_profile_and_blocks_by_default(client, signup):
    reporter, target = await signup(nickname="あや"), await signup(nickname="けんた")
    await make_friends(client, reporter, target)
    await client.patch(
        f"{API}/users/me", headers=bearer(target["access_token"]), json={"bio": "ひどい自己紹介"}
    )

    await reported_ok(client, reporter, target, reason="INAPPROPRIATE_PROFILE", note="  見て  ")

    (row,) = await reports_on(target)
    assert row.reporter_id == uid(reporter)
    assert row.status == ReportStatus.OPEN
    assert row.note == "見て"
    assert row.profile_snapshot["bio"] == "ひどい自己紹介"
    assert row.profile_snapshot["nickname"] == "けんた"
    # Blocked: the friendship is gone and the profile is hidden from the reporter.
    assert (await get(client, reporter, f"/users/{uid(target)}")).status_code == 404
    assert [b["id"] for b in (await get(client, reporter, "/blocks")).json()] == [uid(target)]
    # The reported player hears nothing.
    assert await notifications(target, NotificationKind.ACCOUNT_SANCTIONED) == []


async def test_report_without_blocking(client, signup):
    reporter, target = await signup(), await signup()
    await reported_ok(client, reporter, target, block=False)
    assert (await get(client, reporter, "/blocks")).json() == []


async def test_report_rules(client, signup):
    reporter, target = await signup(), await signup()
    assert (await report(client, reporter, reporter)).status_code == 422
    unknown = {"user": {"id": 2**40}}
    assert (await report(client, reporter, unknown)).status_code == 404
    assert (await report(client, reporter, target, reason="NO_SHOW")).status_code == 422
    assert (await report(client, reporter, target, note="あ" * 501)).status_code == 422

    await reported_ok(client, reporter, target)
    assert (await report(client, reporter, target)).status_code == 409


async def test_report_limit_per_day(client, signup, people):
    reporter = await signup()
    targets = await people(11, "相手")
    for target in targets[:10]:
        await reported_ok(client, reporter, target, block=False)
    assert (await report(client, reporter, targets[10])).status_code == 429


async def test_report_a_message(client, signup):
    reporter, target, outsider = await signup(), await signup(), await signup()
    await make_friends(client, reporter, target)
    dm = (await open_dm(client, reporter, target)).json()["id"]
    theirs = (await send(client, target, dm, "ひどいメッセージ")).json()["id"]
    mine = (await send(client, reporter, dm, "やめて")).json()["id"]

    # Only a message of theirs, in a conversation the reporter can read.
    assert (await report(client, reporter, target, message_id=mine)).status_code == 404
    assert (await report(client, outsider, target, message_id=theirs)).status_code == 404
    await reported_ok(client, reporter, target, message_id=theirs)
    (row,) = await reports_on(target)
    assert row.message_id == theirs


async def test_report_from_a_game(client, signup, sports):
    host, player, stranger = await signup(), await signup(), await signup()
    game = await create_game(client, host)
    await joined_ok(client, game, player)

    assert (await report(client, stranger, player, game_id=game["id"])).status_code == 404
    await reported_ok(client, host, player, game_id=game["id"])

    chat = (await game_chat(client, player, game)).json()["id"]
    said = (await send(client, host, chat, "遅いよ")).json()["id"]
    await reported_ok(client, player, host, message_id=said, reason="DANGEROUS_PLAY")


async def test_sexual_report_involving_a_minor_is_urgent(client, signup):
    adult = await signup()
    student = await signup(birth_date=f"{datetime.now(UTC).year - 15}-06-01")
    await reported_ok(client, student, adult, reason="SEXUAL")
    await reported_ok(client, adult, student, reason="HARASSMENT")
    other = await signup()
    await reported_ok(client, other, adult, reason="HARASSMENT")
    assert [r.urgent for r in await reports_on(adult)] == [True, False]
    assert [r.urgent for r in await reports_on(student)] == [False]


# --- The automatic hold -----------------------------------------------------------------


def test_unrelated_count_takes_friends_as_one():
    assert unrelated_count([1, 2, 3], set()) == 3
    assert unrelated_count([1, 2, 3], {frozenset((1, 2))}) == 2
    assert unrelated_count([1, 2, 3], {frozenset((1, 2)), frozenset((2, 3))}) == 2
    assert unrelated_count([1, 2, 3], {frozenset((1, 2)), frozenset((1, 3))}) == 1


async def test_enough_unrelated_reports_hold_the_account(client, signup, people, sports):
    target, friend = await signup(nickname="けんた"), await signup()
    await make_friends(client, target, friend)
    dm = (await open_dm(client, target, friend)).json()["id"]
    reporters = await people(HOLD_AT)

    for reporter in reporters[:-1]:
        await reported_ok(client, reporter, target)
    assert (await restriction(client, target))["restricted"] is False

    await reported_ok(client, reporters[-1], target)
    held = await restriction(client, target)
    assert held["restricted"] is True
    assert held["kind"] == "HOLD"
    assert held["ends_at"] is None
    (note,) = await notifications(target, NotificationKind.ACCOUNT_SANCTIONED)
    assert note.data["kind"] == "HOLD"

    # Held: no joining, hosting, messages or friend requests.
    restricted = {"detail": "Account restricted"}
    game = await create_game(client, friend)
    join = await client.post(
        f"{API}/games/{game['id']}/participations", headers=bearer(target["access_token"])
    )
    assert (join.status_code, join.json()) == (403, restricted)
    assert (await send(client, target, dm)).json() == restricted
    assert (await request_friend(client, target, await signup())).json() == restricted
    # Reading still works, and the friend can still write to them.
    assert (await get(client, target, f"/conversations/{dm}/messages")).status_code == 200
    assert (await send(client, friend, dm)).status_code == 201

    # A sixth report places no second hold.
    await reported_ok(client, await signup(), target)
    async with SessionLocal() as session:
        holds = await session.scalars(select(Sanction).where(Sanction.user_id == uid(target)))
        assert [s.kind for s in holds] == [SanctionKind.HOLD]


async def test_friends_reporting_together_count_once(client, signup, people):
    target = await signup()
    reporters = await people(HOLD_AT)
    await make_friends(client, reporters[0], reporters[1])
    for reporter in reporters:
        await reported_ok(client, reporter, target)
    assert (await restriction(client, target))["restricted"] is False

    await reported_ok(client, await signup(), target)
    assert (await restriction(client, target))["restricted"] is True


async def test_old_reports_do_not_count(client, signup, people):
    target = await signup()
    reporters = await people(HOLD_AT)
    for reporter in reporters[:-1]:
        await reported_ok(client, reporter, target)
    async with SessionLocal() as session:
        await session.execute(
            update(Report)
            .where(Report.target_id == uid(target))
            .values(created_at=datetime.now(UTC) - timedelta(days=31))
        )
        await session.commit()
    await reported_ok(client, reporters[-1], target)
    assert (await restriction(client, target))["restricted"] is False


# --- Admins -----------------------------------------------------------------------------


async def hold(client, target: dict, reporters: list[dict]) -> None:
    for reporter in reporters:
        await reported_ok(client, reporter, target)
    assert (await restriction(client, target))["restricted"] is True


async def admin_post(client, admin: dict, path: str, body: dict | None = None):
    return await client.post(f"{API}{path}", headers=bearer(admin["access_token"]), json=body)


async def test_admin_pages_are_hidden_from_players(client, signup):
    player = await signup()
    me = (await get(client, player, "/users/me")).json()
    assert me["is_admin"] is False
    assert (await get(client, player, "/admin/reports")).status_code == 404
    decision = await admin_post(
        client, player, f"/admin/reports/users/{uid(player)}/decision", {"action": "DISMISS"}
    )
    assert decision.status_code == 404


async def test_admin_sees_the_case(client, signup, admin):
    reporter, target = await signup(nickname="ひなた"), await signup(nickname="けんた")
    await make_friends(client, reporter, target)
    dm = (await open_dm(client, reporter, target)).json()["id"]
    before = (await send(client, target, dm, "先週のPK")).json()["id"]
    said = (await send(client, target, dm, "潰すからな")).json()["id"]
    await reported_ok(client, reporter, target, message_id=said, note="怖いです")

    cases = (await get(client, admin, "/admin/reports")).json()
    mine = next(c for c in cases if c["user"]["id"] == uid(target))
    assert (mine["open_reports"], mine["reporters"], mine["held"]) == (1, 1, False)
    assert mine["reasons"] == ["HARASSMENT"]

    case = (await get(client, admin, f"/admin/reports/users/{uid(target)}")).json()
    assert case["restriction"]["restricted"] is False
    (row,) = case["reports"]
    assert row["note"] == "怖いです"
    assert row["reporter"]["nickname"] == "ひなた"
    assert [(m["id"], m["reported"]) for m in row["messages"]] == [(before, False), (said, True)]
    assert row["messages"][1]["sender_nickname"] == "けんた"


async def test_suspension_replaces_the_hold(client, signup, people, admin):
    target = await signup()
    await hold(client, target, await people(HOLD_AT))

    path = f"/admin/reports/users/{uid(target)}/decision"
    assert (await admin_post(client, admin, path, {"action": "SUSPENSION"})).status_code == 422
    assert (
        await admin_post(client, admin, path, {"action": "WARNING", "days": 3})
    ).status_code == 422
    response = await admin_post(
        client, admin, path, {"action": "SUSPENSION", "days": 7, "note": "暴言のため"}
    )
    assert response.status_code == 200, response.text
    assert response.json()["kind"] == "SUSPENSION"

    now = await restriction(client, target)
    assert (now["kind"], now["note"]) == ("SUSPENSION", "暴言のため")
    ends = datetime.fromisoformat(now["ends_at"])
    assert timedelta(days=6) < ends - datetime.now(UTC) <= timedelta(days=7)
    assert {r.status for r in await reports_on(target)} == {ReportStatus.ACTIONED}
    kinds = [
        n.data["kind"] for n in await notifications(target, NotificationKind.ACCOUNT_SANCTIONED)
    ]
    assert sorted(kinds) == ["HOLD", "SUSPENSION"]
    # Nothing open any more.
    cases = (await get(client, admin, "/admin/reports")).json()
    assert uid(target) not in [c["user"]["id"] for c in cases]

    # Lifting it early.
    assert (await admin_post(client, admin, f"/admin/users/{uid(target)}/lift")).status_code == 204
    assert (await restriction(client, target))["restricted"] is False


async def test_dismissal_ends_the_hold(client, signup, people, admin):
    target = await signup()
    await hold(client, target, await people(HOLD_AT))
    response = await admin_post(
        client, admin, f"/admin/reports/users/{uid(target)}/decision", {"action": "DISMISS"}
    )
    assert (response.status_code, response.json()) == (200, None)
    assert (await restriction(client, target))["restricted"] is False
    assert {r.status for r in await reports_on(target)} == {ReportStatus.DISMISSED}
    # The same reports cannot hold the account again: only open ones count.
    await reported_ok(client, await signup(), target)
    assert (await restriction(client, target))["restricted"] is False


async def test_a_warning_does_not_restrict(client, signup, admin):
    reporter, target = await signup(), await signup()
    await reported_ok(client, reporter, target)
    response = await admin_post(
        client, admin, f"/admin/reports/users/{uid(target)}/decision", {"action": "WARNING"}
    )
    assert response.json()["kind"] == "WARNING"
    assert (await restriction(client, target))["restricted"] is False
    (note,) = await notifications(target, NotificationKind.ACCOUNT_SANCTIONED)
    assert note.data["kind"] == "WARNING"


async def test_a_ban_has_no_end(client, signup, admin):
    reporter, target = await signup(), await signup()
    await reported_ok(client, reporter, target, block=False)
    await admin_post(
        client, admin, f"/admin/reports/users/{uid(target)}/decision", {"action": "BAN"}
    )
    banned = await restriction(client, target)
    assert (banned["kind"], banned["ends_at"]) == ("BAN", None)
    # A later warning leaves the ban in force.
    await reported_ok(client, await signup(), target)
    await admin_post(
        client, admin, f"/admin/reports/users/{uid(target)}/decision", {"action": "WARNING"}
    )
    assert (await restriction(client, target))["kind"] == "BAN"


async def test_blocked_reporter_still_reports(client, signup):
    reporter, target = await signup(), await signup()
    await block(client, target, reporter)
    await reported_ok(client, reporter, target)
