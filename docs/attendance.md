# Check-in and attendance

Attendance is decided by each player's own check-in, not by the host. The host checks
in like everyone else.

## Endpoints

All require a bearer token and a seat in the game (`JOINED`), otherwise 403.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/games/{id}/check-in` | Check in with `{ "position": { "lat", "lng", "accuracy_m" } }` or `{ "code": "..." }` |
| GET | `/api/v1/games/{id}/check-in/code` | A code for other players to scan. Only after checking in |
| POST | `/api/v1/games/{id}/check-in/leave` | `{ "reason": "INJURY" \| "PERSONAL" }`: had to leave during the game. `204` |
| GET | `/api/v1/games/{id}/attendance` | Who has checked in, what you answered, and whom you may answer for |
| POST | `/api/v1/games/{id}/attendance-confirmations` | `{ "user_id", "attended" }`: vouch for a player who did not check in, or dispute it. `204` |
| GET | `/api/v1/users/{id}` | Profile with `attendance`: `attended`, `no_show`, `late_cancel`, `attendance_rate` (attended / (attended + no_show + late_cancel)). The app shows only `attended` and the rate |

## Check-in

Check-in is open from 30 minutes before the start until 30 minutes after it (422
outside that time).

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
| `ATTENDED` | Checked in, or vouched for as above (`check_in_method = PEER`). Leaving early does not change it |
| `NO_SHOW` | Held a seat, no check-in, not vouched for. The player gets `NO_SHOW_RECORDED` |
| `LATE_CANCEL` | Gave up a seat within 3 hours of the start, or, for the host, called the game off within that time ([games.md](games.md#calling-a-game-off)). Recorded at that moment, counted separately from no-shows |
| `VOID` | Fewer than two players checked in: the game is taken not to have happened (rain, no court) and nobody is a no-show |

Games cancelled before they start are never judged (apart from the host's late cancellation above). Leaving a waitlist or turning down
a held seat is never a late cancellation. A late cancellation is cleared only when the
player holds a seat in the same game again (joining, approval, a seat from the waitlist):
from then on they are judged on whether they show up. Applying again and only waiting
(a pending request, the waitlist) keeps it, and so does leaving again from there.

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
