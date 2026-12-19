"""Fill a local database with demo accounts and games, to try the app by hand.

Everything goes through the API (in process, no server needed), so the data obeys the
same rules as real use and the notifications, chats and waitlists come out on their own.

    python -m scripts.demo_data

Sign in as demo@sportmate.dev with the password below. The other accounts use the
same password. Some screens only show close to a game's start (check-in opens 30
minutes before, a held waitlist seat lasts 15 minutes). Running the script again
keeps the accounts and adds a fresh pair of those games for the demo account.

Local use only: never run this against a shared or production database.
"""

import asyncio
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from httpx import ASGITransport, AsyncClient

from app.core.config import get_settings
from app.core.database import SessionLocal, engine
from app.main import app
from app.repositories.user_repository import UserRepository
from app.schemas.auth import PasswordAccountData
from app.services.auth_service import AuthService
from scripts.seed import seed

PASSWORD = "sportmate-demo"
JST = ZoneInfo("Asia/Tokyo")
settings = get_settings()


@dataclass(frozen=True)
class Persona:
    key: str
    nickname: str
    home_area: str
    sports: tuple[tuple[str, str], ...]
    bio: str

    @property
    def email(self) -> str:
        return f"{self.key}@sportmate.dev"


PERSONAS = (
    Persona(
        "demo",
        "ヒョンビン",
        "那覇市",
        (("futsal", "INTERMEDIATE"), ("basketball", "BEGINNER"), ("badminton", "INTERMEDIATE")),
        "琉球大学の留学生です。平日の夜にフットサルできる仲間を探しています！",
    ),
    Persona(
        "kenta",
        "けんた",
        "浦添市",
        (("futsal", "ADVANCED"), ("soccer", "ADVANCED")),
        "フットサル歴10年。毎週木曜に浦添で蹴ってます。",
    ),
    Persona(
        "yui",
        "ゆい",
        "宜野湾市",
        (("badminton", "ADVANCED"), ("volleyball", "INTERMEDIATE")),
        "バドミントンのダブルス相手募集中",
    ),
    Persona(
        "hiro",
        "ひろ",
        "那覇市",
        (("futsal", "INTERMEDIATE"), ("basketball", "INTERMEDIATE")),
        "社会人2年目。運動不足解消したい！",
    ),
    Persona(
        "sakura",
        "さくら",
        "沖縄市",
        (("futsal", "BEGINNER"), ("tennis", "INTERMEDIATE")),
        "初心者ですがよろしくお願いします",
    ),
    Persona("daichi", "だいち", "豊見城市", (("basketball", "ADVANCED"),), "元バスケ部"),
    Persona(
        "mio",
        "みお",
        "うるま市",
        (("volleyball", "ADVANCED"), ("badminton", "BEGINNER")),
        "ビーチバレー好き",
    ),
    Persona(
        "taro", "たろう", "北谷町", (("futsal", "INTERMEDIATE"), ("badminton", "INTERMEDIATE")), ""
    ),
    Persona(
        "rin",
        "りん",
        "南風原町",
        (("tennis", "ADVANCED"), ("futsal", "BEGINNER")),
        "週末テニスやってます",
    ),
)


class ApiError(RuntimeError):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


class Demo:
    def __init__(self, client: AsyncClient) -> None:
        self.client = client
        self.ids: dict[str, int] = {}
        self.tokens: dict[str, str] = {}
        self.venues: dict[str, int] = {}

    async def call(self, who: str | None, method: str, path: str, **kwargs: Any) -> Any:
        headers = {"Authorization": f"Bearer {self.tokens[who]}"} if who else {}
        response = await self.client.request(
            method, f"{settings.api_v1_prefix}{path}", headers=headers, **kwargs
        )
        if response.status_code >= 400:
            raise ApiError(
                response.status_code,
                f"{method} {path} as {who}: {response.status_code} {response.text}",
            )
        return response.json() if response.content else None

    # --- accounts -------------------------------------------------------------

    async def sign_in_existing(self) -> bool:
        """Log every persona in. False when the demo accounts do not exist yet."""
        for p in PERSONAS:
            response = await self.client.post(
                f"{settings.api_v1_prefix}/auth/login",
                json={"email": p.email, "password": PASSWORD},
            )
            if response.status_code != 200:
                return False
            body = response.json()
            self.tokens[p.key] = body["access_token"]
            self.ids[p.key] = body["user"]["id"]
        return True

    async def create_accounts(self) -> None:
        # The API only signs up new users through LINE/Google, so the demo accounts are
        # email + password accounts made directly, then used through the API like any other.
        for i, p in enumerate(PERSONAS):
            async with SessionLocal() as session:
                service = AuthService(session, UserRepository(session))
                user = await service.create_password_account(
                    PasswordAccountData(
                        email=p.email,
                        password=PASSWORD,
                        nickname=p.nickname,
                        handle=p.key,
                        birth_date=date(1996 + i % 6, 1 + i % 9, 15),
                        home_area=p.home_area,
                    )
                )
                self.tokens[p.key], _ = service.issue_token(user)
                self.ids[p.key] = user.id
            if p.bio:
                await self.call(p.key, "PATCH", "/users/me", json={"bio": p.bio})
            await self.call(
                p.key,
                "PUT",
                "/users/me/sports",
                json={"sports": [{"sport": s, "skill_level": lvl} for s, lvl in p.sports]},
            )

    async def befriend(self, a: str, b: str) -> None:
        await self.call(a, "POST", "/friends/requests", json={"user_id": self.ids[b]})
        await self.call(b, "POST", f"/friends/requests/{self.ids[a]}/accept")

    # --- games ----------------------------------------------------------------

    async def load_venues(self) -> None:
        for venue in await self.call("demo", "GET", "/venues", params={"limit": 100}):
            self.venues[venue["name"]] = venue["id"]

    async def game(
        self, host: str, *, venue: str | None = None, members: tuple[str, ...] = (), **fields: Any
    ) -> int:
        body = fields | {"member_ids": [self.ids[m] for m in members]}
        if venue is not None:
            body["venue_id"] = self.venues[venue]
        game = await self.call(host, "POST", "/games", json=body)
        await self.confirm(game["id"], *members)
        return game["id"]

    async def join(self, game_id: int, who: str, *with_: str) -> list[dict]:
        entries = await self.call(
            who,
            "POST",
            f"/games/{game_id}/participations",
            json={"companion_ids": [self.ids[w] for w in with_]},
        )
        await self.confirm(game_id, *with_)
        return entries

    async def confirm(self, game_id: int, *friends: str) -> None:
        """Friends who were brought along say yes, as they would in the app."""
        for who in friends:
            await self.call(who, "POST", f"/games/{game_id}/participations/me/confirm")

    async def leave(self, game_id: int, who: str) -> None:
        await self.call(who, "DELETE", f"/games/{game_id}/participations/me")

    async def chat(self, game_id: int, lines: list[tuple[str, str]]) -> None:
        conv = await self.call(lines[0][0], "GET", f"/games/{game_id}/conversation")
        for who, text in lines:
            await self.call(
                who, "POST", f"/conversations/{conv['id']}/messages", json={"body": text}
            )

    async def dm(self, a: str, b: str, lines: list[tuple[str, str]]) -> None:
        conv = await self.call(a, "POST", "/conversations/dm", json={"user_id": self.ids[b]})
        for who, text in lines:
            await self.call(
                who, "POST", f"/conversations/{conv['id']}/messages", json={"body": text}
            )


def at(days: int, hour: int, minute: int = 0) -> datetime:
    """A Japan time `days` from today, as an aware datetime."""
    day = datetime.now(JST).date() + timedelta(days=days)
    return datetime.combine(day, time(hour, minute), JST)


def span(start: datetime, hours: float) -> dict[str, str]:
    return {"starts_at": start.isoformat(), "ends_at": (start + timedelta(hours=hours)).isoformat()}


def soon(minutes: int) -> datetime:
    """`minutes` from now, rounded up to the next 5 minutes."""
    t = datetime.now(UTC) + timedelta(minutes=minutes)
    return (t + timedelta(minutes=-t.minute % 5)).replace(second=0, microsecond=0)


async def build_social(d: Demo) -> None:
    for friend in ("kenta", "yui", "hiro"):
        await d.befriend("demo", friend)
    await d.befriend("kenta", "yui")
    await d.befriend("kenta", "hiro")
    await d.befriend("yui", "taro")
    await d.befriend("sakura", "rin")
    # Requests still waiting: one for the demo account to answer, one it sent.
    await d.call("sakura", "POST", "/friends/requests", json={"user_id": d.ids["demo"]})
    await d.call("demo", "POST", "/friends/requests", json={"user_id": d.ids["mio"]})

    await d.dm(
        "kenta",
        "demo",
        [
            ("kenta", "明日のフットサル来れる？"),
            ("demo", "行けます！ひろも誘いました"),
            ("kenta", "ナイス！ビブス持っていくね"),
            ("kenta", "あと駐車場は裏側が空いてるよ"),
        ],
    )
    await d.dm("yui", "demo", [("yui", "バドミントン、キャンセル出たら連絡するね")])


async def build_games(d: Demo) -> None:
    common = {"skill_level": "INTERMEDIATE", "booking_status": "BOOKED", "min_players": 2}

    # 1. A futsal game the demo account joined with a friend, with a lively chat.
    futsal = await d.game(
        "kenta",
        venue="フットサルティーダイン沖縄",
        sport="futsal",
        title="平日夜フットサル@豊見城",
        tagline="仕事帰りにゆるく蹴りましょう！",
        capacity=10,
        fee_note="1人 800円",
        court_no="Aコート",
        notes="ビブスあり。シューズはフットサル用でお願いします。",
        **span(at(1, 19, 30), 2),
        **common,
    )
    await d.join(futsal, "demo", "hiro")
    for who in ("yui", "taro", "rin"):
        await d.join(futsal, who)
    await d.chat(
        futsal,
        [
            ("kenta", "よろしくお願いします！ビブスは持っていきます"),
            ("yui", "少し遅れるかもです🙏"),
            ("demo", "了解です！楽しみにしてます"),
            ("hiro", "ボール1つ持っていきます"),
        ],
    )

    # 2. The demo account hosts an approval game with requests waiting for its answer.
    basket = await d.game(
        "demo",
        venue="ラウンドワンスタジアム沖縄宜野湾店",
        sport="basketball",
        title="初心者歓迎ゆるバスケ",
        tagline="ルールがあやふやでも大丈夫です",
        capacity=8,
        join_policy="APPROVAL",
        fee_note="施設利用料 各自",
        notes="初心者大歓迎です。参加リクエストを確認してから承認します。",
        **span(at(3, 10), 2),
        **(common | {"skill_level": "BEGINNER"}),
    )
    approved = await d.join(basket, "kenta")
    await d.call("demo", "POST", f"/games/{basket}/participations/{approved[0]['id']}/approve")
    for who in ("daichi", "sakura", "taro"):
        await d.join(basket, who)

    # 3. A full badminton game: the demo account is second on the waitlist.
    badminton = await d.game(
        "yui",
        sport="badminton",
        title="バドミントン ダブルス練習",
        capacity=4,
        members=("kenta",),
        location={
            "lat": "26.2440",
            "lng": "127.7630",
            "note": "宜野湾市立体育館 サブアリーナ",
            "area": "宜野湾市",
        },
        fee_note="シャトル代 200円",
        **span(at(2, 20), 2),
        **(common | {"skill_level": "ADVANCED"}),
    )
    for who in ("taro", "rin", "daichi", "demo"):
        await d.join(badminton, who)
    await d.chat(badminton, [("yui", "満員になりました！キャンセル待ちの方は少々お待ちを")])

    # 4. Open games around the island, so the list and filters have something to show.
    await d.game(
        "daichi",
        venue="ラウンドワンスタジアム沖縄宜野湾店",
        sport="basketball",
        title="ガチ目の3on3",
        capacity=6,
        **span(at(1, 21), 2),
        **(common | {"skill_level": "ADVANCED"}),
    )
    tennis = await d.game(
        "rin",
        sport="tennis",
        title="週末テニス ダブルス",
        capacity=4,
        location={
            "lat": "26.2170",
            "lng": "127.6870",
            "note": "奥武山公園テニスコート 3番",
            "area": "那覇市",
        },
        fee_note="コート代 割り勘",
        **span(at(4, 9), 2),
        **common,
    )
    await d.join(tennis, "sakura")
    volley = await d.game(
        "mio",
        sport="volleyball",
        title="ビーチバレー 夕方の部",
        capacity=8,
        location={
            "lat": "26.2210",
            "lng": "127.6700",
            "note": "波の上ビーチ 北側",
            "area": "那覇市",
        },
        booking_status="NOT_NEEDED",
        skill_level="BEGINNER",
        min_players=2,
        **span(at(5, 17), 2),
    )
    await d.join(volley, "yui")
    soccer = await d.game(
        "kenta",
        venue="ぎのわん海浜公園 多目的運動場",
        sport="soccer",
        title="日曜サッカー 11人制",
        capacity=22,
        fee_note="1人 500円",
        **span(at(6, 8), 2),
        **common,
    )
    for who in ("hiro", "taro", "daichi"):
        await d.join(soccer, who)
    await d.game(
        "sakura",
        venue="沖縄県総合運動公園レクリエーションドーム",
        sport="futsal",
        title="初心者フットサル 女性歓迎",
        capacity=10,
        **span(at(7, 14), 2),
        **(common | {"skill_level": "BEGINNER"}),
    )


async def build_soon(d: Demo) -> bool:
    """Games close to their start, for the screens that only show then.

    False when the ones from an earlier run are still on: players cannot be in two
    games at once, so new ones can be added once those have started.
    """
    common = {
        "skill_level": "INTERMEDIATE",
        "booking_status": "BOOKED",
        "min_players": 2,
        "sport": "futsal",
        "venue_id": d.venues["フットサルパーク東浜"],
    }

    # Check-in is open: starts in about 20 minutes and the demo account is in it.
    try:
        check_in = await d.game(
            "hiro",
            title="【まもなく開始】朝フットサル",
            capacity=10,
            **span(soon(20), 1.5),
            **common,
        )
    except ApiError as e:
        if e.status == 409:
            return False
        raise
    for who in ("demo", "kenta", "taro"):
        await d.join(check_in, who)

    # A held seat: the game is full, the demo account waits, and a player drops out
    # less than three hours before the start, so the seat is offered for 15 minutes.
    offer = await d.game(
        "taro",
        title="【キャンセル待ち】少人数フットサル",
        capacity=3,
        **span(soon(150), 2),
        **common,
    )
    for who in ("rin", "sakura", "demo"):
        await d.join(offer, who)
    await d.leave(offer, "sakura")
    return True


async def main() -> None:
    if settings.app_env not in ("local", "test"):
        raise SystemExit(f"Refusing to add demo data with APP_ENV={settings.app_env}")
    await seed()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://demo") as client:
        d = Demo(client)
        fresh = not await d.sign_in_existing()
        if fresh:
            await d.create_accounts()
        await d.load_venues()
        if fresh:
            await build_social(d)
            await build_games(d)
        added_soon = await build_soon(d)
    await engine.dispose()

    if fresh:
        print("Demo data ready.")
    elif added_soon:
        print("Demo accounts exist; added fresh near-start games.")
    else:
        print("Demo accounts exist; the near-start games from the last run are still on.")
    print(f"  Sign in: demo@sportmate.dev / {PASSWORD}")
    others = ", ".join(p.email for p in PERSONAS[1:])
    print(f"  Others (same password): {others}")


if __name__ == "__main__":
    asyncio.run(main())
