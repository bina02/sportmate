# Urgent calls (急募): filling a place during the game

Joining stops when a game starts. When a player does not turn up, or has to leave
half-way, the host can call for substitutes while the game is on.

## Flow

1. A player leaves and says so on the check-in screen, or simply never checks in.
   The host is told about a reported leave (`PLAYER_LEFT_EARLY`).
2. The host opens a call for as many players as the game is short of.
3. Players who were waiting for this game, and players of the sport whose home area is
   the game's, get `URGENT_CALL`.
4. Whoever accepts first is seated at once. The host gets `URGENT_CALL_ACCEPTED`.
5. The substitute checks in on arrival (by position, or the code of a player who is
   there) any time until the game ends.

## Endpoints

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/api/v1/games/{id}/urgent-call` | Optional | The latest call, whether seats can be taken now, and for the host how many players are missing |
| POST | `/api/v1/games/{id}/urgent-call` | Bearer (host) | `{"seats": 1-5}`: open a call. `201` |
| DELETE | `/api/v1/games/{id}/urgent-call` | Bearer (host) | Stop taking substitutes. Those who accepted stay. `204` |
| POST | `/api/v1/games/{id}/urgent-call/accept` | Bearer (verified) | Take a seat. `204`; `404` when no call is open (also once it has filled), `409` when someone else was faster |

## Rules

| Rule | Detail |
| --- | --- |
| When | From the start of the game until 15 minutes before its end. The call closes then |
| How many | At most the players the game is short of: `capacity` minus the players who checked in and have not left, minus substitutes on their way (`vacancies` in `app/domain/urgent_call.py`). A seated player without a check-in, a player who left, guests reported absent and seats nobody took all count as places to fill |
| One at a time | One open call per game (partial unique index), three calls per game in all |
| A substitute on the way | Counts as a filled place for 30 minutes after accepting. Without a check-in by then the host can call again |
| Who is told | Everyone waitlisted or pending in this game, then up to 50 players picked at random who have the sport on their profile and the game's area as home area, are not in another live game at that time and have no block with the host either way. Positions are never stored, so "nearby" is the home area. A person is told once per game, however many calls follow |
| Who may accept | Anyone who could have applied: not blocked by the host, not taken out of this game before, no other game at the same time, phone verified. A player still seated in the game cannot; one who left early cannot come back through the call |
| Attendance | A substitute is judged like any player: check-in is `ATTENDED`, accepting and not coming is `NO_SHOW` |

## Seats

A substitute's seat is counted in the call (`urgent_calls.filled`), not in
`games.current_count`. The player being replaced keeps their own entry and result
(no-show, left early), so the game's count, status and waitlist stay as they were at
the start and none of the seat-reservation strategies ([concurrency.md](concurrency.md))
is involved. The substitute's `participations` row is `JOINED` with `urgent_call_id`
set, which puts them on the roster, in the game chat and on the check-in sheet.

**First come, first served** is one statement:

```sql
UPDATE urgent_calls
   SET filled = filled + 1,
       status = CASE WHEN filled + 1 >= seats THEN 'FILLED' ELSE 'OPEN' END
 WHERE id = :id AND status = 'OPEN' AND filled < seats AND closes_at > now()
```

PostgreSQL re-checks the `WHERE` against the latest row when several people accept at
once, so a call for one player seats one. The participation row is written first; an
acceptance that loses rolls back and leaves nothing behind. `CHECK (filled BETWEEN 0
AND seats)` backs it up.

## Leaving during the game

Leaving early used to count as attended whatever the reason. It is now a result of its
own ([attendance.md](attendance.md#leaving-during-the-game)): `LEFT_EARLY`, unless the
host confirms a reason that excuses it (an injury).

## Tests

`backend/tests/test_urgent_call.py`: the vacancy count, the time window and the three
calls per game, eight players accepting one seat at once, who is told and who may
accept, a substitute's check-in after the usual window, and a substitute who does not
come.

## Not yet covered

- The call does not use a live position. A player who allows it could be matched by
  distance to the venue instead of home area.
- A call that nobody answers is not widened to neighbouring areas.
