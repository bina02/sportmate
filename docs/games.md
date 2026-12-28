# Games: posting and finding

## Endpoints

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| POST | `/api/v1/games` | Bearer | Post a game. Returns `201` with the game and a `Location` header |
| GET | `/api/v1/games` | – | Upcoming games, soonest first (or nearest first with `sort=near`) |
| GET | `/api/v1/games/{id}` | – | One game, including the host, the venue or pinned spot, and remaining seats |
| PUT / DELETE | `/api/v1/games/{id}/cover` | Bearer (host) | Upload the game's cover photo (multipart `file`), or go back to the sport's preset picture. See [Cover photo](#cover-photo) |
| PATCH | `/api/v1/games/{id}` | Bearer (host) | Edit the game, only in ways that cannot hurt its players. See [Editing a game](#editing-a-game) |
| POST | `/api/v1/games/{id}/cancel` | Bearer (host) | Call the game off, with an optional `{ "note": "..." }` (≤ 200 characters). `204`. See [Calling a game off](#calling-a-game-off) |

`GET /games` filters, all optional and combinable:

| Query | Meaning |
| --- | --- |
| `sport` | Sport code, e.g. `futsal` |
| `sports` | Comma-separated sport codes: games of any of them (the home screen's picks for the player's sports) |
| `area` | Municipality from `GET /areas`, e.g. `那覇市` |
| `date_from`, `date_to` | Calendar days in Okinawa time, both inclusive |
| `within_hours` | Only games starting in the next N hours (1–72). 「3時間以内」 sends `3` |
| `has_seats` | `true` hides full games |
| `exclude_mine` | `true` leaves out games the signed-in viewer hosts, is in, waits for or has asked to join (home's あなたにおすすめ) |
| `lat`, `lng` | The viewer's position. Every game then carries `distance_m` |
| `sort` | `soon` (default) or `near`: nearest first. `near` needs `lat`/`lng` |
| `radius_km` | Only games within this many km (≤ 100). Needs `lat`/`lng` |
| `limit`, `offset` | Paging (`limit` ≤ 100) |

The list only shows games that have not started yet and are `OPEN` or `CONFIRMED`.
The detail endpoint returns any game, including cancelled and finished ones, so a
shared link keeps working.

Example request body:

```json
{
  "title": "週末フットサルしませんか",
  "sport": "futsal",
  "venue_id": 3,
  "starts_at": "2026-12-19T19:00:00+09:00",
  "ends_at": "2026-12-19T21:00:00+09:00",
  "capacity": 10,
  "skill_level": "BEGINNER",
  "booking_status": "BOOKED",
  "fee_note": "1人1,000円(現地払い)"
}
```

For a spot that is not a registered venue (a park court, a beach), send `location`
instead of `venue_id`:

```json
"location": { "lat": 26.316, "lng": 127.757, "note": "北谷公園 北側コート" }
```

The app never asks the host for these numbers. The host searches for the place or taps
the map (on the web, Maps JavaScript API with Places), and the pin fills in `lat`/`lng`
and a suggested `note` (the place's name). Coordinates outside Okinawa are refused on
the map before the API's own range check.

### The area comes from the pin

The host never names the area. The server finds the municipality the pin is in and
stores that as the game's `area`, so the area filter and the urgent call (players whose
home area is the game's) always agree with the map. An `area` sent by an older app is
ignored.

- `municipalities` holds the boundaries of Okinawa's 41 municipalities, loaded by
  migration 0032 from `backend/data/okinawa_municipalities.geojson`: 国土数値情報
  行政区域データ (国土交通省, via [niiyz/JapanCityGeoJson](https://github.com/niiyz/JapanCityGeoJson)),
  each islet a polygon of its own, simplified to about 10 m (1 MB, 50,000 points).
- The lookup is one indexed PostGIS query (`MunicipalityRepository.at`): the town whose
  boundary is within 1 km of the pin, nearest first. Inside a town the distance is 0,
  so it wins; the 1 km lets a pin on a beach, a pier or the shoreline the simplified
  boundary misses still count.
- Farther out at sea no town matches and `POST /games` answers 422
  `No Okinawa municipality at this location`.
- The form shows the area as soon as the pin lands, from `GET /areas/at?lat=&lng=`,
  which applies the same rule. While it is unknown the host cannot go on.

Why not the map's reverse geocoder: it needed one more paid API on the web, the phone's
geocoder names towns its own way, and when it failed the form kept the previous pin's
area, so a game could be listed under a town it is not in.

Every other player applies for their own seat. Bringing friends along (`member_ids`) and
applying together (`allow_companions`) were removed; the API ignores those fields if an
older app still sends them, and every new game has `allow_companions: false`.

`GET /sports` lists 38 sports plus `other`. Those with `featured: true` come first and are
the buttons on the game form; the form's その他 button opens a search over the rest.
For a sport outside the list, send `sport: "other"` (その他) with the host's own name for
it. Lists and detail pages show that name, and `?sport=other` finds these games. `other` is
not accepted as a profile sport.

```json
"sport": "other", "sport_name": "ピックルボール"
```

## Rules checked on creation

| Rule | Response |
| --- | --- |
| Exactly one of `venue_id` and `location` | 422 |
| `sport_name` (1–30 characters) with `sport: "other"`, and only then | 422 |
| Times carry a UTC offset; start is in the future and at most 90 days ahead | 422 |
| End is after start; a game lasts at most 12 hours | 422 |
| Capacity 2–100; `min_players` 2–capacity | 422 |
| Pinned spot lies inside Okinawa Prefecture and names a municipality from `/areas` | 422 |
| Sport code and venue exist | 422 with the unknown value in `detail` |
| The host has no other game (hosted, joined, waiting or pending) at an overlapping time | 409 |

## Design decisions

**The host takes the first seat.** Creating a game also creates the host's `JOINED`
participation, in the same transaction, and starts `current_count` at 1. A capacity
of 10 therefore means ten players including the host, which is how hosts describe
their games ("10人で"). Participation features (join, cancel, waitlist) then work with
one consistent count from the start.

**`games.area` is stored on the game.** It is copied from the venue, or chosen by the
host for a pinned spot. The area filter is then a single indexed column, and games at
registered venues and at pinned spots are filtered the same way. Venue areas do not
change after a game is posted, so the copy cannot drift in practice.

**`ends_at` is required.** "12/20 19:00〜21:00" is how a game is described, and the
end time is what the schedule-overlap check ("one game at a time per player", see
[schedule.md](schedule.md)) compares against. A CHECK constraint keeps `ends_at > starts_at` in the database too.

**Dates are Okinawa dates.** Timestamps are stored in UTC. A `date_from=2026-12-20`
filter means 00:00 on 12/20 in Japan time, so a game at 00:30 JST belongs to the
20th even though it is still the 19th in UTC. Japan has no daylight saving time, so
the fixed UTC+9 offset in `app/domain/time.py` is exact and the container needs no
tz database.

**Distance is measured with PostGIS.** A game's place is its pinned spot, or its
venue when it is held at one. That point is copied onto the game
(`games.point_lat/lng`, GiST-indexed; see [database.md](database.md#location)), and
`ST_Distance` / `ST_DWithin` on it give metres on the spheroid. The web app asks for the
browser's position only when 近い順 is pressed, rounds it to about 100 m, and sends
it with the search; the server does not store it. A venue without coordinates has no
distance: it goes last with `sort=near` and is left out by `radius_km`.

**Minimum players default to the sport's.** When the host leaves `min_players` empty,
the sport's `min_players` is used, capped at the capacity (a 4-player futsal game
cannot need 8). The worker cancels a game that is still below it 24 hours before the
start; see [schedule.md](schedule.md).

**No N+1 queries.** `Game.host`, `Game.sport` and `Game.venue` are `lazy="raise"`, so
any code path that touches them without loading them fails in tests instead of
issuing one query per row. The repository loads all three with joins in the same
SELECT as the games.

**List and detail are public.** Like the venue list, browsing games does not need an
account, which lets a host share a link to a game. Only the host's id and nickname
are exposed. Posting needs a signed-in user.

## Web app

| Path | Screen |
| --- | --- |
| `/` | Game list with sport, area, date and "空きあり" filters |
| `/games/:id` | Game detail |
| `/games/new` | Create a game (signed-in users): what, when and where, who can join, then a summary to read back before 「この内容で公開する」. Each step checks its own fields and says what is missing in Japanese (the forms are `noValidate`); step 2 also asks the server whether the host already has a game at that time |

Times are shown and entered in Japan time whatever the device's time zone is. An
end time at or before the start time is read as running past midnight.

## Next steps

- Venue overlap warning on creation: when overlapping games at a venue reach its
  `court_count` (or within 100 m of a pin), show them and offer to join instead.
- Pick a pinned spot on a map instead of typing coordinates.
- Hide games hosted by users the viewer has blocked.


## Calling a game off

The host can cancel their own game at any time before it starts (rain, no court).
A host who still wants the game to happen but cannot come hands it over instead
([host-transfer.md](host-transfer.md)).

| Rule | Detail |
| --- | --- |
| Who | The host only (403). After a hand-over, the new host |
| When | `OPEN` or `CONFIRMED` and not started yet; otherwise 409 |
| Result | `status = CANCELLED`, `cancel_reason = HOST_CANCELLED`, `cancel_note` = the host's note (trimmed; empty means none) |
| Players | `GAME_CANCELLED` to everyone seated, waiting or pending, with `data.reason` and `data.note`. Nobody but the host is ever charged for it, and participation rows stay for the history |
| Late | Within 3 hours of the start the host's own seat is recorded as `LATE_CANCEL`, the same rule as a player giving up a seat ([attendance.md](attendance.md)). Earlier, nothing is recorded |
| Hand-over | An open request to hand the game over is closed (`CANCELLED`) |

Calling off takes the seat lock, then the host's participation row, then the game row:
the same order as leaving and accepting a hand-over. `host_id` is read under the game
lock, so a hand-over accepted a moment earlier makes the old host's request a 403,
and one accepted afterwards finds the game cancelled (409).

## Editing a game

Everyone in a game agreed to what its page showed, so after posting the host may only
change it in ways that cannot hurt them (`GameEditService`, `PATCH /games/{id}`):

| Field | Rule |
| --- | --- |
| `title`, `tagline`, `court_no`, `notes` | Free to rewrite. `""` clears an optional one |
| `capacity` | Can only go up (422 otherwise), at most 100 |
| `min_players` | Can only go down (422 otherwise), and never above the capacity |
| Anything else | Stays as posted: the time, the place, the fee, the level, the join policy and guests. To change those the host calls the game off and posts a new one |

Fields left out are not changed. Only the host (403), and only while the game is
`OPEN` or `CONFIRMED` and has not started (409).

More seats are seat state, so the edit takes the seat lock exclusively, as freeing a
seat does. A full game is reopened, and the new seats go to the waitlist first
(`SeatHandover.pass_on`): well ahead of the start the first groups that fit are
seated, closer to it they are offered the seat. With `CAPACITY_GUARD=redis_counter`
the cached count of free seats is dropped (`CapacityGuard.capacity_changed`) so the
next reservation reloads it from the new capacity. Changes to the words do not bump
the game's optimistic-lock version, so they never fail an application made meanwhile.

## Booking the venue once enough players join

Courts and gyms are often booked only once the game is sure to happen. A host can post
with `booking_status = PENDING` (人数が集まり次第予約) instead of `BOOKED` or `NOT_NEEDED`.

| Rule | Detail |
| --- | --- |
| Posting | Only for a game starting more than 24 hours ahead (422 otherwise): it would be cancelled at once |
| Shown | `booking_status` is on list rows too, so cards say 会場予約前 and the detail page says until when it must be booked |
| Filled up | When the game fills (`OPEN -> CONFIRMED`), the host gets `BOOKING_NEEDED` with `data.deadline`, once per game |
| Booked | `POST /games/{id}/booked` (host only, live games): `PENDING -> BOOKED`, with an optional `court_no` that replaces the game's. Repeating it is harmless |
| Deadline | `BOOKING_DEADLINE_BEFORE` (24 hours) before the start the worker cancels games still `PENDING`: `cancel_reason = BOOKING_NOT_MADE`, `GAME_CANCELLED` to everyone in the game, the host included |
| Records | Nobody is charged for it, the host included: the host said up front the booking depended on players |

24 hours is the same moment as the minimum-players check, so players learn a day ahead
whether the game is on, and the worker runs that check first: a game that is short of
players says so rather than "not booked". The cancel is one `UPDATE ... WHERE
booking_status = 'PENDING'`, and marking it booked locks the game row first, so a host
booking at the deadline either lands first (the game stays) or finds it cancelled (409).

## Cover photo

The picture on a game's card and at the top of its page.

- **No upload (the default)**: the sport's preset photo (`frontend/src/sportCover.ts`,
  `/sports/<sport>.jpg`), or a colored cover with the sport's name for sports without
  one. Nothing is stored for it: `cover_url` is `null` and the web app picks the preset.
- **Upload**: on the first step of 試合を作る the host can pick a photo. It is uploaded
  right after the game is posted (`PUT /games/{id}/cover`); if that upload fails the game
  is still posted with the preset, and the game page says so.
- **Change later**: the host's カバーを変更 button on the game page uploads a new one or
  goes back to the preset, while the game is open or confirmed. Cancelled and finished
  games keep the cover they had (`409`).

Uploads go through the same pipeline as profile pictures ([media.md](media.md)): JPEG,
PNG or WebP up to 10 MB, re-encoded as WebP fitted inside 1280px with all metadata
dropped, stored under `covers/{game}/{uuid}.webp`, and counted against the same hourly
upload limit. The cover is written with a plain `UPDATE` that leaves the game's
optimistic-lock `version` alone, so changing it never fails a player's application made
at the same moment.

