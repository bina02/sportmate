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
| A seat frees up while new players apply | The seat goes to the waitlist first, under a per-game seat lock, see [waitlist.md](waitlist.md) |

## Measured under load

Measured on 2026-12-14 on one 4-vCPU, 15 GB Linux machine that ran everything:
PostgreSQL 16.16, Redis 7.0, the API (Python 3.12, uvicorn with 3 worker processes,
15 database connections each) and Locust. Each figure is a single run. Numbers from a
shared developer machine say how the strategies compare, not what production will
serve; they are to be taken again on the deployed environment.

![Overbooked seats, 95th percentile latency and seat-step throughput per strategy](img/capacity-strategies.png)

### A rush on new games

Every simulated player applies for each of 10 games of 22 seats (21 free, the host
holds one), all players starting within the first second and all going through the
games in the same order. So the whole crowd lands on one game at a time, and every
request is a write: 210 seats to win, everyone else is waitlisted.

500 players, 5,000 requests:

| Strategy | Requests | Requests/s | p50 | p95 | p99 | Errors | Overbooked seats |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `naive` | 5,000 | 199 | 2.0 s | 4.6 s | 6.6 s | 0.00% | 863 |
| `pessimistic_lock` | 5,000 | 177 | 2.4 s | 3.9 s | 4.7 s | 0.00% | 0 |
| `conditional_update` | 5,000 | 214 | 1.9 s | 4.8 s | 6.9 s | 0.00% | 0 |
| `redis_counter` | 5,000 | 201 | 1.6 s | 4.7 s | 7.0 s | 0.00% | 0 |

1,000 players, 10,000 requests:

| Strategy | Requests | Requests/s | p50 | p95 | p99 | Errors | Overbooked seats |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `naive` | 10,000 | 212 | 3.7 s | 9.1 s | 14.0 s | 0.00% | 1026 |
| `pessimistic_lock` | 10,000 | 167 | 4.9 s | 8.1 s | 9.8 s | 0.00% | 0 |
| `conditional_update` | 10,011 | 177 | 3.5 s | 11.0 s | 17.0 s | 0.11% | 0 |
| `redis_counter` | 10,002 | 215 | 3.9 s | 9.6 s | 15.0 s | 0.02% | 0 |

- **`naive` overbooks badly**: 863 and 1,026 players seated beyond capacity across the
  10 games, with `current_count` still within its limit in every game.
- **The three safe strategies seated exactly 22 players in every game**, in every run.
  `current_count` matched the joined rows and no waitlist number was handed out twice.
- **End to end they are equally fast.** The differences between them are within what
  two runs of the same strategy differ by. The machine is saturated by the Python
  processes, and reserving the seat is one of about fifteen statements in a join
  request (authentication, schedule lock and check, inserting the participation,
  reading back the entry), so the strategy barely shows. Latencies are in seconds
  because 500 to 1,000 requests arrive at once at an API that serves roughly 170 to 215 per
  second on this machine; they are queueing time.
- A few requests failed at 1,000 players (0.11% at most): HTTP 500s, which in a
  diagnostic run were requests that had waited more than 30 seconds for a database
  connection (`pool_timeout`), and `409 Already applied` answers to applications
  that reached the API a second time.

### Cancellations during the rush

Same rush with 500 players; each player who gets a seat then gives it up and applies
again, so seats are handed to the waitlist while others are still applying
(about 210 cancellations per run).

| Strategy | Requests | Requests/s | p50 | p95 | p99 | Errors | Overbooked seats |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `pessimistic_lock` | 5,424 | 160 | 2.5 s | 4.5 s | 5.6 s | 0.00% | 0 |
| `conditional_update` | 5,420 | 201 | 2.1 s | 4.9 s | 7.9 s | 0.00% | 0 |
| `redis_counter` | 5,424 | 193 | 2.0 s | 5.4 s | 7.9 s | 0.00% | 0 |

After every run each game had exactly 22 joined players, and no game was left with a
free seat while someone who fits was waiting.

### The seat step on its own

`loadtest/guard_bench.py` runs only a transaction around `try_reserve` for one seat of
one game: 2,000 reservations from 50 connections, median of 5 rounds.

| Strategy | Reservations/s | p50 | p95 | p99 | Seats granted (21 free) |
| --- | ---: | ---: | ---: | ---: | ---: |
| `naive` | 620 | 41.1 ms | 273.3 ms | 456.8 ms | 1606 |
| `pessimistic_lock` | 911 | 57.7 ms | 76.8 ms | 226.9 ms | 21 |
| `conditional_update` | 769 | 55.3 ms | 98.9 ms | 331.7 ms | 21 |
| `redis_counter` | 2,828 | 9.4 ms | 14.5 ms | 296.0 ms | 21 |

- `naive` granted 1,606 seats out of 21.
- `redis_counter` is about three times faster at this step: 1,979 of the 2,000
  requests are turned away by Redis and never open a database transaction.
- `pessimistic_lock` and `conditional_update` are close. Both are one round trip for a
  request that finds the game full; the row lock is held for a single statement.

### Default: `conditional_update`

- All three safe strategies kept every game within capacity. Correctness does not
  separate them.
- Neither does speed where a player would notice it: end to end they are level.
- `conditional_update` is the simplest to run. It is one statement, holds no lock
  between a read and a write, and depends on nothing but the database that stores
  the participation anyway.
- `redis_counter` wins clearly at the seat step, but that step is a small part of a
  request today, and it adds a second system whose counter has to be reconciled with
  the database. It becomes the better choice if PostgreSQL turns out to be the
  bottleneck on the deployed environment, and switching is a configuration change.
- `pessimistic_lock` gives nothing over `conditional_update` here and queues every
  request for a game behind one lock for as long as its transaction runs.

### Running it

```bash
cd backend
pip install -e ".[dev,loadtest]"
alembic upgrade head                       # a database you can throw away
loadtest/run.sh conditional_update 1000    # strategy, players, [rush|churn]
python -m loadtest.guard_bench --out loadtest/results/guard_bench.json
python -m loadtest.report --chart ../docs/img/capacity-strategies.png
```

`run.sh` prepares players and games, starts the API with the strategy, runs Locust
and then `loadtest/verify.py`, which counts participation rows per game and exits
non-zero if any game has more joined players than seats.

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
