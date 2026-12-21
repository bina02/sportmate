# Joining games

## Endpoints

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/api/v1/games/{id}/participations?limit=&offset=` | Optional | Roster: every seated player, and how many are pending and waiting. Signed-in viewers also get their own entry; the host also gets one page (`limit` default 50, at most 200) of the pending requests and of the waitlist |
| POST | `/api/v1/games/{id}/participations` | Bearer | Apply for your own seat, plus one per guest: `{"guests": n}` up to the game's limit (body optional). Returns `201` with your entry. Applying together with friends who have accounts was removed, and `companion_ids` from an older app is ignored |
| PATCH | `/api/v1/games/{id}/participations/me` | Bearer | Change your guests: `{"guests": n}`. Fewer: their seats go to the waitlist. More: asks the host (`requested_guest_count` in your entry), seated players only (409 otherwise); the number you bring now withdraws the request. The host's own guests take free seats at once (409 if they do not fit). `204` |
| POST | `/api/v1/games/{id}/participations/{pid}/guests/approve` | Bearer (host) | Seat the extra guests a player asked for. 409 `Not enough seats left` keeps the request open; 404 when there is none. `204` |
| POST | `/api/v1/games/{id}/participations/{pid}/guests/reject` | Bearer (host) | Say no to more guests; the player keeps the ones they had. `204` |
| POST | `/api/v1/games/{id}/guest-attendance` | Bearer (host) | `{"user_id", "came"}`: whether a player's guests came. `false` records that player as a no-show when attendance is made final. From the start until 24 hours after the end. `204` |
| DELETE | `/api/v1/games/{id}/participations/me` | Bearer | Leave the game, the waitlist or a pending request, or decline a held seat. `204` |
| POST | `/api/v1/games/{id}/participations/me/offer/accept` | Bearer | Take the seat being held for you. `204` |
| POST | `/api/v1/games/{id}/participations/me/confirm` | Bearer | Kept for invitations made before applying together was removed (`confirm_by` in your entry). `204`; to say no, `DELETE .../me` |
| POST | `/api/v1/games/{id}/participations/{pid}/remove` | Bearer (host) | Take a seated or waiting player out; they cannot apply again. `204` |
| POST | `/api/v1/games/{id}/participations/{pid}/approve` | Bearer (host) | Seat a pending request and its whole group. `204` |
| POST | `/api/v1/games/{id}/participations/{pid}/reject` | Bearer (host) | Turn down a pending request and its whole group. `204` |
| GET | `/api/v1/users/me/friends` | Bearer | Accepted friends |
| GET | `/api/v1/users/me/games?when=upcoming\|past` | Bearer | The player's own games with their status, place in line and any held seat (see below) |

Friends are made with friend requests; see [social.md](social.md).

## What happens on apply

| Join policy | Seats left for everyone applying | Result |
| --- | --- | --- |
| `FREE` | Yes | `JOINED`; the seats are taken now |
| `FREE` | No | `WAITLISTED`, one place in line for the whole group |
| `APPROVAL` | Yes | `PENDING`; no seat is taken until the host approves |
| `APPROVAL` | No | `WAITLISTED` |

When the last seat is taken the game moves from `OPEN` to `CONFIRMED`, and any requests
still `PENDING` are turned down (`REJECTED`). A seat that frees up goes to the waitlist
first ([waitlist.md](waitlist.md)); if nobody waiting can use it, the game goes back
to `OPEN`.

## Guests (同行者)

A player may bring friends who have no account ("田中 +3"). Guests have no row of their
own: the player's participation holds `1 + guest_count` seats, they join, wait, leave and
are approved together with the player, and the player answers for them.

- The host sets `max_guests` (default 0 = not allowed) when posting the game. How much
  of the roster one group may take is the host's call: the only bound is the roster
  less the host's seat and the player's, `capacity - 2` (`guest_limit` in
  `app/domain/abuse.py`). `max_group_size` on the game is that limit plus the player.
- The host may bring guests too: `host_guests` (up to `capacity - 1`) when posting
  takes those seats at once, and the host can change the number later with
  `PATCH .../me`. More guests take free seats ahead of the waitlist (it is their
  game), and are refused with 409 `Not enough seats left` when the seats are taken.
- `guests_need_approval` (on by default; the host may turn it off): in a `FREE` game,
  applications with guests wait for the host (`PENDING`), while players applying alone are still seated at once. Such a
  request is refused (409 `Not enough seats left`) when the seats are not there,
  because the FREE waitlist seats people automatically and would skip the host.
- A request waiting for the host (in any game) is withdrawn when other players are
  seated and fewer seats are left than it asks for: the host could no longer approve
  it. The applicant is told (`REQUEST_REJECTED`, reason `NOT_ENOUGH_SEATS`) and, unlike
  after a rejection, may apply again with fewer guests.
- Dropping every guest from such a request (`PATCH .../me` with `guests: 0`) in a
  `FREE` game no longer needs the host: the player is seated at once, or waitlisted
  when no seat is free. A waiting player who drops guests is seated if they now fit.
- Seats are counted in `games.current_count` like any other: guests fill the game, and
  a freed group of seats goes to the first waiting entry whose player and guests all fit.
- Guests cannot check in. The host reports on the check-in screen whether they came;
  if not, the player who brought them is recorded as `NO_SHOW`, even if they came.
- More guests later always wait for the host, whatever `guests_need_approval` says, so
  nobody comes alone and then adds friends unasked. Only a seated player asks
  (`requested_guest_count`); the host is told (`GUESTS_REQUESTED`) and answers with
  `.../guests/approve` or `.../guests/reject` (`GUESTS_APPROVED` / `GUESTS_REJECTED`).
  An approval takes free seats at once, within the game's guest limit; when they are
  not free it fails with 409 and the request stays open. Leaving or bringing fewer
  guests drops the request.
- Fewer guests can be set at any time before the start, without a late-cancellation
  record (not yet covered: reducing at the last minute is not penalised).
- The game chat and the roster show the player as 「田中 +3」.

## Rules

| Rule | Response |
| --- | --- |
| Game is cancelled, finished or has started | 409 |
| The player already has an entry (joined, waiting, pending or rejected) | 409 |
| The player has another game at an overlapping time | 409 |
| The host leaves their own game | 409 |
| Leaving a game you are not in | 404 |
| Approve or reject by anyone but the host | 403 |
| Approve or reject a request that was already answered | 409 |
| Accept a seat when none is held for you | 404 |
| Accept a held seat after its deadline | 409 |
| Approve a group larger than the seats left | 409 |

A player who cancelled can apply again; their row is reused, because there is one
participation per user and game.

## Design decisions

**Three services, split by what they do to a place.** `ParticipationService`
(`app/services/participation_service.py`) takes places: applying, saying yes to a
friend, taking a held seat, and the host's approve/reject. `WithdrawalService`
(`withdrawal_service.py`) gives them back: leaving, the host removing a player or
calling the whole game off, invitations running out (worker) and account deletion.
Seats change only through `CapacityGuard`, and a freed seat always goes to the
waitlist through `SeatHandover`.
`ParticipationQueryService` (`participation_queries.py`) is the read side: the roster
and "my games", with places in line and held seats; it takes no locks. Rule
violations shared by these and the routes live in `app/domain/errors.py`.

**Seats go through `CapacityGuard`.** `ParticipationService` never updates
`games.current_count` itself. It asks the guard selected by the `CAPACITY_GUARD`
setting; the default is `conditional_update`, a single
`UPDATE games SET current_count = current_count + n WHERE current_count + n <= capacity`.
The CHECK constraint `current_count <= capacity` backs it up. The other strategies and
the races they are tested against are described in [concurrency.md](concurrency.md).

**One transaction per request.** Participation rows are inserted and flushed before
seats are reserved. A duplicate request fails on the unique (`game_id`, `user_id`)
constraint and rolls back without touching the seat count. Existing rows of the people
applying are locked with `SELECT ... FOR UPDATE`, so a double tap on a re-join waits
for the first request and then sees its result.

**Groups are all or nothing.** People who apply together share a `group_id`. They take
`n` seats in one guard call, or wait together under one waitlist number, and a host
approves or rejects them together. After that each member is on their own: anyone can
leave without affecting the others.

**Waitlist numbers come from a sequence.** `participations_waitlist_no_seq` hands out
increasing numbers even to concurrent requests. A request draws its number on arrival,
before it waits for any lock. The number only orders the line; the
position a player sees (1 = next) is the rank of their number among those still
waiting, so it closes up when someone ahead leaves.

**Status lives in `games.status`.** `OPEN` ↔ `CONFIRMED` is updated with conditional
`UPDATE`s in the same transaction as the seat change, never from a value read earlier.

**The game's status is re-checked where the seat is taken.** The guard's `UPDATE`
also requires the game to be `OPEN` or `CONFIRMED`, so a request that read the game
just before it was cancelled gets a 409 instead of a seat. See
[schedule.md](schedule.md) for the overlap rule and the automatic cancellation.

## My games

`GET /api/v1/users/me/games` lists the games the caller hosts, has joined, is waiting
for or has asked to join, each with `status`, `is_host`, `waitlist_position`,
`offer_expires_at`, `checked_in`, `attendance` and `pending_count` (requests waiting
for the host's answer, in games the caller hosts; the home screen's やること uses it).

- `when=upcoming` (default): games that have not ended and are still on (`OPEN` or
  `CONFIRMED`), soonest first. A cancelled game drops out at once; the
  `GAME_CANCELLED` notification, which links to the game, says why. Leaving a game, or
  being turned down, also takes it off the list.
- `when=past`: games that ended with the player seated, latest first.

`GET /api/v1/users/me/games/record` is the home screen's 〇月の記録, counted on the
server from the games the caller attended (`attendance = ATTENDED`), on the Okinawa
calendar: `this_month`, `last_month`, `streak_weeks` (weeks in a row, Monday to Sunday,
with a game attended; the current week counts once played in and does not break the
streak before that) and `recent_weeks` (the last 7 weeks, oldest first).

## Web app

The game detail page (`/games/:id`) shows the roster and, for signed-in players, a
join button labelled for the case (参加する / 参加を申し込む / キャンセル待ちに登録).
Applying opens a sheet to pick up to three friends to bring along. The player's own
status and cancel button sit above the details; the host gets the list of requests
with 承認 / 見送る. The マイ試合 tab (`/my-games`) lists upcoming games by status and
the games already played.

## Not yet covered

- Expiring requests the host has not answered within 48 hours.
- `Idempotency-Key` on apply and approve.
- Friend requests (the friend list is read-only for now).
