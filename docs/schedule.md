# Schedule overlaps and the minimum-players check

## One game at a time per player

A player cannot be in two games whose times overlap. "In" means joined, on the
waitlist, or waiting for the host's answer, because any of the three can turn into a
seat without the player doing anything further. The host counts as a player of their
own game.

| Action | When someone has an overlapping game | Response |
| --- | --- | --- |
| `POST /games/{id}/participations` | The player or any friend in the request | 409 `Schedule conflict: <user ids>`, nobody is added |
| `POST /games` | The host | 409 `You already have a game at this time` |

Two games overlap when `a.starts_at < b.ends_at AND a.ends_at > b.starts_at`. A game
that ends at 19:00 and one that starts at 19:00 do not overlap; travel time is the
player's call. Cancelled and finished games, and participations that were cancelled or
rejected, do not hold the time.

`GET /users/me/games/overlapping?starts_at=&ends_at=` lists the signed-in player's own
games that overlap a slot. The form for posting a game asks it on the step where the
time is entered, so the host hears about a clash there and not after filling in the
rest; `POST /games` still checks under the lock described below.

In the web app, when only friends are busy the join panel names them and offers to
apply again without them (`〇〇さんを外して申し込む`).

### Concurrency

Checking "no overlapping game" and then inserting is a check-then-act race: two
requests for different games can both pass the check and both insert. The unique
constraint on (`game_id`, `user_id`) does not help because the games differ.

Every request that adds people to a game therefore first locks the `users` rows of
everyone involved (`SELECT ... FOR NO KEY UPDATE`, in id order), then runs the overlap
query, then inserts, all in one transaction. A second request involving any of the same
people waits at the lock and, under READ COMMITTED, runs its overlap query after the
first has committed, so it sees the new participation and is refused.

- The lock is per user, not per game, so it also covers a friend being added to two
  groups at once, and a player posting a game while joining another.
- Locking in id order keeps two overlapping groups from deadlocking.
- `FOR NO KEY UPDATE` does not conflict with the `FOR KEY SHARE` locks that foreign-key
  checks take on `users`, so unrelated inserts referencing the same user are not held
  up.
- The lock is held only for the length of one join request. Requests for different
  people never wait for each other.

An exclusion constraint (`EXCLUDE USING gist` over the user and a time range) would
enforce the same rule in the schema, but the time range lives on `games` while the
user lives on `participations`, so it would need the game's times copied onto every
participation and kept in sync.

## Minimum-players check

A game that has fewer joined players than `min_players` 24 hours before it starts is
cancelled, so nobody travels to a game that cannot be played.

- Joined players only: the host counts, waitlisted and pending players do not.
  `games.current_count` is exactly this number.
- The check runs once per game. A game that passes stays on even if someone leaves
  later; from then on it is the host's decision.
- A game posted less than 24 hours before its start is not checked. The host is
  posting on short notice and knows who is coming.
- The game becomes `CANCELLED` with `cancel_reason = NOT_ENOUGH_PLAYERS`. Participation
  rows are left as they are and get no attendance verdict, so nobody is charged a late
  cancellation or a no-show. The time is free again for other games.
- The detail page of a cancelled game shows why it was cancelled; the game no longer
  appears in the list.

### How it runs

`python -m app.worker` (the `worker` service in Docker Compose) calls
`GameLifecycleService.cancel_underfilled_games()` every `WORKER_INTERVAL_SECONDS`
(default 60). The whole check is one statement:

```sql
UPDATE games
SET min_players_checked_at = :now,
    status        = CASE WHEN current_count < min_players THEN 'CANCELLED' ELSE status END,
    cancel_reason = CASE WHEN current_count < min_players THEN 'NOT_ENOUGH_PLAYERS' ELSE cancel_reason END
WHERE min_players_checked_at IS NULL
  AND status IN ('OPEN', 'CONFIRMED')
  AND starts_at > :now AND starts_at <= :now + interval '24 hours'
RETURNING id, status;
```

- **Exactly once.** `min_players_checked_at IS NULL` is re-evaluated by PostgreSQL when
  two workers update the same row, so several workers, or a restart in the middle, never
  cancel or notify twice.
- **No lost joins.** The decision reads `current_count` in the same statement that
  writes the status. A join that commits first is counted; a join that comes second
  fails in `CapacityGuard.try_reserve`, which only reserves seats in live games, and
  the player gets a 409.
- **Catches up.** If the worker was down at the 24-hour mark, the next run still finds
  the game, as long as it has not started.

### Notifications

`cancel_underfilled_games` queues a `GAME_CANCELLED` notification for everyone who was
joined, waiting or pending, in the same transaction as the cancellation. Delivery is
described in [notifications.md](notifications.md).

## Not yet covered

- Venue overlap warning when posting a game (see [games.md](games.md)).
- Host-initiated cancellation and changing a game's time after it is posted. A time
  change will need the same overlap check for every player in the game.
- Expiring requests the host has not answered within 48 hours (same worker).
