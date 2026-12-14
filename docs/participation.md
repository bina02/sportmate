# Joining games

## Endpoints

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/api/v1/games/{id}/participations` | Optional | Roster. Signed-in viewers also get their own entry; the host also gets pending requests and the waitlist |
| POST | `/api/v1/games/{id}/participations` | Bearer | Apply, alone or with up to 3 friends. Returns `201` with one entry per person |
| DELETE | `/api/v1/games/{id}/participations/me` | Bearer | Leave the game, the waitlist or a pending request. `204` |
| POST | `/api/v1/games/{id}/participations/{pid}/approve` | Bearer (host) | Seat a pending request and its whole group. `204` |
| POST | `/api/v1/games/{id}/participations/{pid}/reject` | Bearer (host) | Turn down a pending request and its whole group. `204` |
| GET | `/api/v1/users/me/friends` | Bearer | Accepted friends, who can be brought along |

Example request body:

```json
{ "companion_ids": [12, 31] }
```

## What happens on apply

| Join policy | Seats left for everyone applying | Result |
| --- | --- | --- |
| `FREE` | Yes | `JOINED`; the seats are taken now |
| `FREE` | No | `WAITLISTED`, one place in line for the whole group |
| `APPROVAL` | Yes | `PENDING`; no seat is taken until the host approves |
| `APPROVAL` | No | `WAITLISTED` |

When the last seat is taken the game moves from `OPEN` to `CONFIRMED`, and any requests
still `PENDING` are turned down (`REJECTED`). When a seat frees up again the game goes
back to `OPEN`.

## Rules

| Rule | Response |
| --- | --- |
| Game is cancelled, finished or has started | 409 |
| Someone in the request already has an entry (joined, waiting, pending or rejected) | 409, ids in `detail` |
| Someone in the request has another game at an overlapping time | 409 `Schedule conflict: <ids>` |
| Companion is not an accepted friend, is yourself, or more than 3 | 422 |
| The host leaves their own game | 409 |
| Leaving a game you are not in | 404 |
| Approve or reject by anyone but the host | 403 |
| Approve or reject a request that was already answered | 409 |
| Approve a group larger than the seats left | 409 |

A player who cancelled can apply again; their row is reused, because there is one
participation per user and game.

## Design decisions

**Seats go through `CapacityGuard`.** `ParticipationService` never updates
`games.current_count` itself. It asks the guard selected by the `CAPACITY_GUARD`
setting, which today is `conditional_update`: a single
`UPDATE games SET current_count = current_count + n WHERE current_count + n <= capacity`.
PostgreSQL re-evaluates that condition against the newest row when two transactions
race for the same game, so the last seat cannot be given out twice, and the CHECK
constraint `current_count <= capacity` backs it up. Other strategies (row lock, Redis
counter) only need to implement the two methods in `app/domain/capacity.py`.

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
increasing numbers even to concurrent requests. The number only orders the line; the
position a player sees (1 = next) is the rank of their number among those still
waiting, so it closes up when someone ahead leaves.

**Status lives in `games.status`.** `OPEN` ↔ `CONFIRMED` is updated with conditional
`UPDATE`s in the same transaction as the seat change, never from a value read earlier.

**The game's status is re-checked where the seat is taken.** The guard's `UPDATE`
also requires the game to be `OPEN` or `CONFIRMED`, so a request that read the game
just before it was cancelled gets a 409 instead of a seat. See
[schedule.md](schedule.md) for the overlap rule and the automatic cancellation.

## Web app

The game detail page (`/games/:id`) shows the roster and, for signed-in players, a
join button labelled for the case (参加する / 参加を申し込む / キャンセル待ちに登録),
a friend picker for applying together, the player's own status with a cancel button,
and for the host the list of requests with 承認 / 見送る.

## Not yet covered

- Moving the waitlist up when a seat frees (seat offers with a time limit). Until then
  a freed seat goes to the next person who applies, and waitlisted players keep their
  place.
- Expiring requests the host has not answered within 48 hours.
- Notifications to companions, applicants and the host.
- `Idempotency-Key` on apply and approve.
- Friend requests (the friend list is read-only for now).
