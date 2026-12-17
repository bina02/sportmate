# Misuse of applying together

> **Applying together was removed.** Players now apply for their own seat only, and a
> host can no longer seat friends when posting a game. The API ignores `companion_ids`,
> `member_ids` and `allow_companions`. The confirm flow below is kept only for invitations
> made before the change; removing a player, blocks and rate limits still apply as written.

Applying with friends makes it easy to fill a game in one tap. The same feature lets a
player drag someone into a game, take a small game over, or flood a host with requests.
Each rule below answers one of those scenarios.

| Scenario | Rule |
| --- | --- |
| A friend adds you to a game you never agreed to, and leaving close to the start counts as a late cancellation on **your** record | A friend who was brought along holds a place but must say yes within 30 minutes (`confirm_by`). Saying no, or not answering, frees the place and records nothing |
| One player and three friends take every seat of a small game the moment it is posted | One application brings in at most half the roster (and at most 4 people). The host can turn applying together off for a game |
| Someone already in the game behaves badly, and the host has no way to act | The host can remove a seated or waiting player. They cannot apply to that game again |
| A blocked user keeps joining the host's games | Players the host has blocked cannot apply to the host's games, on their own or as someone's companion |
| A player applies and cancels over and over, ringing the host's phone each time | 10 applications an hour per player, 4 a day to one game, and one `JOIN_REQUESTED` per applicant, game and day |

## Friends say yes before they are in

```
POST /games/{id}/participations        {"companion_ids": [12]}
  -> the friend's entry comes back JOINED / WAITLISTED / PENDING like the applicant's,
     with confirm_by = min(now + 30 min, start)
POST /games/{id}/participations/me/confirm   (the friend) -> 204, confirm_by cleared
DELETE /games/{id}/participations/me         (the friend) -> 204, place freed, no record
```

- The place is **held**, not just promised: it counts against the capacity while the
  friend decides, so the group still lands together and cannot be split by a stranger
  taking the seat in between.
- The worker (`WithdrawalService.expire_invitations`) takes out friends whose time is
  up, under the game's exclusive seat lock, and passes the freed seats to the waitlist
  with the same `SeatHandover` as any cancellation. The applicant is told
  (`COMPANION_DECLINED`, `data.reason` `DECLINED` or `EXPIRED`).
- The same applies to friends the host lists when posting a game (`member_ids`).
- A late cancellation is never recorded for a player who had not said yes.

## Group size

`max_group_size = 1` when the host turned `allow_companions` off, otherwise
`max(1, min(4, capacity // 2))`:

| Capacity | 2 | 3 | 4 | 6 | 8 or more |
| --- | --- | --- | --- | --- | --- |
| Largest group | 1 | 1 | 2 | 3 | 4 |

`GameDetail` carries `allow_companions` and `max_group_size` so the app only offers as
many friends as the game takes. A larger request is `422 Group too large: at most <n>`.

## Removing a player

`POST /games/{id}/participations/{pid}/remove`, host only.

- Seated and waiting players can be removed; pending requests are answered with
  `reject`, and the host cannot remove themselves (`409`).
- The row stays, as `REJECTED` with `removed_at` set, so a new application from that
  player (alone or as a companion) is `403 Cannot join this game: <ids>`. The check
  also covers earlier, deleted accounts of the same person (`same_person` over the
  account keys), so 退会 and signing up again with the same phone or LINE account does
  not get them back in ([social.md](social.md#a-block-follows-the-person-to-a-new-account)).
- A freed seat goes to the waitlist in the same transaction, a held seat offer is
  closed, and a pending host hand-over to that player is cancelled.
- Nothing is recorded against the removed player's attendance; they get
  `REMOVED_BY_HOST`.

## Host's blocks

`join` checks the host's blocks against everyone in the request, including blocks on
a deleted earlier account of the same person. The answer is the same
`403 Cannot join this game` as for a removed player, so a blocked player does not learn
that they were blocked. Blocks between other players still only warn
(`BLOCKED_USER_JOINED`); see [social.md](social.md).

## How often one may apply

Fixed-window counters in Redis (`app/core/rate_limit.py`). One Lua script increments the
counter and sets its expiry together, so a counter can never be left without one.

| Limit | Counts | Over it |
| --- | --- | --- |
| 10 per hour, all games (`JOIN_LIMIT_PER_HOUR`) | Every attempt | `429` with `Retry-After` |
| 4 per day, one game (`JOIN_LIMIT_PER_GAME_PER_DAY`) | Applications that went through, so a double tap or a schedule conflict fixed and resent does not use up a try | `429` with `Retry-After` |

`0` turns a limit off; the load test does, because it applies from a few hundred
accounts to many games at once.

## Concurrency

None of this changes how seats are counted. Every place that is freed (a friend saying
no, an invitation running out, a removal) goes through the same path as a cancellation:
exclusive seat lock, row lock, `SeatHandover.pass_on`, commit (all of them live in
`WithdrawalService`). Confirming takes the
shared seat lock, like accepting a seat offer, so it cannot overlap with the worker
freeing the same place. `test_removing_and_leaving_at_once_frees_one_seat` checks that a
removal racing the player's own cancellation frees exactly one seat.
