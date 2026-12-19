# Check-in and attendance

Attendance is decided by each player's own check-in, not by the host. The host checks
in like everyone else.

## Endpoints

All require a bearer token and a seat in the game (`JOINED`), otherwise 403.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/games/{id}/check-in` | Check in with `{ "position": { "lat", "lng", "accuracy_m" } }` or `{ "code": "..." }` |
| GET | `/api/v1/games/{id}/check-in/code` | A code for other players to scan. Only after checking in |
| POST | `/api/v1/games/{id}/check-in/leave` | `{ "reason": "INJURY" \| "PERSONAL" }`: had to leave during the game. The host is told. `204` |
| POST | `/api/v1/games/{id}/early-leaves` | Host only. `{ "user_id", "reason" }`: a checked-in player left, and why; `reason: null` takes it back. `204` |
| GET | `/api/v1/games/{id}/attendance` | Who has checked in, what you answered, and whom you may answer for |
| POST | `/api/v1/games/{id}/attendance-confirmations` | `{ "user_id", "attended" }`: vouch for a player who did not check in, or dispute it. `204` |
| GET | `/api/v1/users/{id}` | Profile with `attendance`: `attended`, `no_show`, `late_cancel`, `left_early`, `attendance_rate` (attended / (attended + no_show + late_cancel + left_early)). The app shows only `attended` and the rate |

## Check-in

Check-in is open from 30 minutes before the start until 30 minutes after it (422
outside that time). A substitute who came in through the host's call for players
([urgent-call.md](urgent-call.md)) checks in until the game ends, and a checked-in
player's code can be shown until then.

| Way | Rule |
| --- | --- |
| Position | The reported position must be within the venue's radius: `venues.check_in_radius` (100 m by default, wider for large parks), or 100 m around the pin of a game at a pinned location. The radius is widened by the accuracy the device reports, up to 300 m at most. The position is compared once and not stored |
| Code | A player who has checked in shows a QR code. It contains a token signed by the server for that player and game, valid for 45 seconds; the app replaces it every 30. Any checked-in player's code works, so no host is needed. The QR code is a link to the check-in screen (`/games/{id}/check-in?code=…`), so a phone's own camera can scan it |

Checking in twice returns the first check-in. A venue without coordinates on record
cannot be checked in to by position (422).

## Players who could not check in

From the start of the game until 24 hours after its end, players who checked in can
say of a player who did not: "they were there" (`attended: true`) or "they were not"
(`attended: false`). Saying it again replaces the earlier answer.

- Two or more vouches and no dispute count as attended. One dispute cancels the
  vouching.
- This counts at most twice per player in 90 days. It is for the dead battery, not a
  way to check in.

### Keeping it honest

People who know each other could cover for each other, so answers and codes only count
between players with no relation:

| Related means | Effect |
| --- | --- |
| Accepted friends | 403 on scanning their code or answering for them |
| Applied together (same `group_id`) | Same |

Only players who checked in on site themselves (by position or code) can answer. If a
game has too few unrelated players, position is the only way to check in.

Positions can be faked and strangers can agree to cover for each other. The aim is not
a perfect verdict but that not showing up leaves a record.

## The final result

24 hours after the end the worker makes attendance final and the game becomes
`FINISHED` (`AttendanceService.finalize_due_games`). The status change is the claim:
with several workers, each game is judged once.

| Result | When |
| --- | --- |
| `ATTENDED` | Checked in, or vouched for as above (`check_in_method = PEER`), and stayed, or left for a reason the host excused |
| `LEFT_EARLY` | Checked in, then left during the game ([below](#leaving-during-the-game)). The player gets `LEFT_EARLY_RECORDED` |
| `NO_SHOW` | Held a seat, no check-in, not vouched for. The player gets `NO_SHOW_RECORDED` |
| `LATE_CANCEL` | Gave up a seat within 3 hours of the start, or, for the host, called the game off within that time ([games.md](games.md#calling-a-game-off)). Recorded at that moment, counted separately from no-shows |
| `VOID` | Fewer than two players checked in: the game is taken not to have happened (rain, no court) and nobody is a no-show |

Games cancelled before they start are never judged (apart from the host's late cancellation above). Leaving a waitlist or turning down
a held seat is never a late cancellation. A late cancellation is cleared only when the
player holds a seat in the same game again (joining, approval, a seat from the waitlist):
from then on they are judged on whether they show up. Applying again and only waiting
(a pending request, the waitlist) keeps it, and so does leaving again from there.

### Leaving during the game

A player who checked in and has to go says so on the check-in screen with a reason
(`INJURY`, `PERSONAL`). The host is told (`PLAYER_LEFT_EARLY`) and can call for a
substitute. The host can also record the leave of a player who walked off without a
word, and take a record back.

What it means for the player is decided when attendance is made final:

| Leave | Result |
| --- | --- |
| The host confirmed it with `INJURY` (`leave_confirmed_by_host`) | `ATTENDED` |
| The host recorded `PERSONAL` | `LEFT_EARLY` |
| Reported by the player, never confirmed by the host | `LEFT_EARLY`, whatever reason they gave |

The player's own word does not excuse them: otherwise everyone leaving would tap
"injury". Once the host has confirmed a reason, the player cannot change it. The host
has until the review period ends, 24 hours after the game. The host's own leave is
theirs to report and nobody excuses it.

`LEFT_EARLY` lowers the attendance rate like a late cancellation and is counted
separately from no-shows. The game still counts as played in the home screen's 〇月の記録.

### Leaving because of a blocked user

A player who was seated first and then sees someone they blocked get a seat
([social.md](social.md)) may leave within the three hours without a late cancellation
being recorded (`participations.late_cancel_waived`). This is allowed twice in 90
days; after that it is a late cancellation like any other.

## Web app

`/games/:id/check-in` is the check-in screen for seated players: the window's times,
the position check, the QR code to show once checked in, who has checked in so far,
leaving during the game, and after the start the players without a check-in to answer
for. The game page links to it from the day before the game. The `CHECK_IN_OPEN`
notification opens it directly.
