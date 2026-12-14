# Concurrency: never more players than seats

When a popular game opens, many people tap 参加する within the same second. The rule
the service must keep is simple to state: **a game never has more joined players than
its capacity**, however many requests arrive together and however many API processes
serve them.

The API runs as several processes behind a load balancer, so an in-process lock
(`asyncio.Lock`) cannot protect a seat. The decision has to be made where every
process can see it: in PostgreSQL or in Redis.

## The race

The obvious implementation reads the seat count, compares it with the capacity and
writes it back:

```
request A: SELECT current_count   -> 21 (capacity 22)
request B: SELECT current_count   -> 21
request A: UPDATE current_count = 22, insert participation, COMMIT
request B: UPDATE current_count = 22, insert participation, COMMIT
```

Both were told they got the last seat. The counter says 22, so the
`current_count <= capacity` CHECK constraint is satisfied, but 23 players hold a
`JOINED` participation. This is a lost update, and it is why the counter alone is not
proof of anything: every check in the tests and in the load test counts the
participation rows.

## Strategies

Seats are only ever taken through a `CapacityGuard` (`app/domain/capacity.py`), which
has two operations: `try_reserve(game_id, seats)` and `release(game_id, seats)`. The
`CAPACITY_GUARD` setting selects the implementation
(`app/repositories/capacity_guard.py`).

| `CAPACITY_GUARD` | How a seat is taken | Safe |
| --- | --- | --- |
| `naive` | Read, compare in the application, write the new total | No. Baseline only; the API refuses to start with it unless `APP_ENV` is `local` or `test` |
| `pessimistic_lock` | `SELECT ... FOR NO KEY UPDATE` on the game row, then compare and write | Yes |
| `conditional_update` | One `UPDATE games SET current_count = current_count + n WHERE current_count + n <= capacity` and look at the affected row count | Yes |
| `redis_counter` | A Lua script checks and decrements a seats-left counter in Redis; requests it lets through are then written with the conditional `UPDATE` | Yes |

### `pessimistic_lock`

Each request locks the game row before it reads the count and keeps the lock until its
transaction ends. Requests for the same game run strictly one after another, including
the ones that will be turned away.

The lock mode is `FOR NO KEY UPDATE`, not `FOR UPDATE`. By the time a request reserves
its seats it has inserted its participation rows, and the foreign-key check of that
insert holds `FOR KEY SHARE` on the game row. `FOR UPDATE` conflicts with
`FOR KEY SHARE`, so two requests would wait for each other's key-share lock and
PostgreSQL would abort one of them with a deadlock. `FOR NO KEY UPDATE` is the lock a
plain `UPDATE` of non-key columns takes and does not conflict.

### `conditional_update`

The check and the write are one statement. When two transactions update the same row,
PostgreSQL makes the second wait for the first to finish and then re-evaluates the
`WHERE` clause against the new row version (READ COMMITTED), so the second sees the
seat is gone and updates nothing. A request for a game that is already full does not
match the `WHERE` clause and does not wait for anyone.

### `redis_counter`

`game:{id}:seats_left` holds the seats left. A Lua script reads and decrements it in
one step; Redis runs scripts one at a time, so only as many requests get through as
there are seats. The rest are turned away without touching the game row.

PostgreSQL and Redis cannot commit together, so the counter is treated as a fast
filter and the database as the record. A request that Redis lets through still takes
its seat with the conditional `UPDATE`:

| What went wrong | Effect | Repair |
| --- | --- | --- |
| Transaction rolled back or process died after the Redis decrement | Counter too low. Nobody is overbooked; a free seat looks taken | The counter expires after 60 seconds and is reloaded from PostgreSQL |
| Counter too high (reloaded while other requests were in flight, or a cancellation rolled back after its increment) | A request passes Redis, and the conditional `UPDATE` refuses it | The counter is deleted and reloaded on the next request |
| Redis restarted or the key was evicted | No counter | Loaded from PostgreSQL with `SET NX` |

## Other races around a seat

| Race | How it is closed |
| --- | --- |
| The same player taps twice | Unique (`game_id`, `user_id`); the row is inserted before seats are taken, and the player's existing row is locked first |
| A group of friends applies for the last seats | `try_reserve(n)` takes all `n` seats or none |
| The host approves requests from two devices | Approvals go through the same guard, and the host's answers to one game are serialized on the game row. Without that, an approval that fills the game (and so rejects the other pending requests) deadlocks with another approval holding one of those requests |
| A join arrives while the game is being cancelled | The guard's `UPDATE` also requires the game to be `OPEN` or `CONFIRMED` |
| A player joins two overlapping games at once | Per-user lock, see [schedule.md](schedule.md) |

## Tests

`backend/tests/test_capacity_guards.py` runs every strategy against the same races:

- Two transactions ask for the last seat, the second starting before the first
  commits. `naive` gives it to both; the other three give it to one.
- 40 players apply at once for 5 free seats: exactly 5 are `JOINED`, 35 are
  `WAITLISTED` with waitlist positions 1 to 35, and `current_count` equals the number
  of `JOINED` rows.
- Five groups of three apply at once for 7 free seats: two groups are seated, no group
  is split.
- Players leave while others apply: the count stays equal to the joined rows.
- The host approves six requests at once with two seats left: two succeed.
- The Redis counter set too high or too low on purpose.

CI runs the whole backend test suite once per safe strategy.
