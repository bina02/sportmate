# Waitlist: who gets a seat that frees up

A full game keeps taking applications and puts them on the waitlist. When a seat frees
up, it goes to the waitlist before anyone new can take it.

## Rules

| When the seat frees up | What happens | Time to accept |
| --- | --- | --- |
| More than 3 hours before the start | The first in line is seated and told | None |
| 3 to 2 hours before | The seat is held for the first in line, who is asked to accept | 15 minutes |
| 2 to 1 hours before | Same | 10 minutes |
| Less than 1 hour before | Same. Nothing is passed on once the game has started | 5 minutes, at most until the start |

Close to the start a player may no longer be looking at their phone. Seating them
unasked would make them a no-show, so they are asked first.

- **Order.** Each application draws a number from a database sequence when it reaches
  the server, before it waits for anything. The waitlist is ordered by that number.
  People who apply together share one number.
- **Groups.** A group (a player and their guests) moves up only when there is room for
  all of it.
  - *More than 3 hours before the start, and the game has its minimum:* seats the
    first group in line cannot use yet are kept for it. They show as free, but nobody
    behind the group is seated first, and a new applicant who would fit joins the line
    instead (`line_goes_first` on the roster tells the app to say so). Otherwise a
    group of three could be passed over every time a single seat frees up.
  - *Within 3 hours, or while the game is below `min_players`:* filling the game comes
    first. The group keeps its place, the seat goes to the next in line who fits, and
    seats nobody waiting can use are open to new applicants.

  The rule is `keeps_seats_for_first_in_line` in `app/domain/waitlist.py`. When the
  three-hour mark passes, the worker's "fill free seats" job offers the kept seats to
  whoever fits.
- **A held seat is taken.** While a seat is held for someone it counts towards
  `current_count`, so the game stays full and new applications are waitlisted.
  `current_count` = joined players + held seats.
- **Accepting.** Each player accepts for themselves, also in a group: every member has
  their own held seat and deadline.
- **Declining or not answering.** The player leaves the waitlist and the seat moves to
  the next in line, with a deadline worked out again from the time left then. A player
  who missed an offer can apply again like anyone else.
- **Approval games.** There is no automatic order. A freed seat becomes free, the host
  is notified, and the host approves someone from the waitlist with the same endpoint
  used for new requests.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/games/{id}/participations` | `me.offer_expires_at` is set while a seat is held for the viewer |
| POST | `/api/v1/games/{id}/participations/me/offer/accept` | Take the held seat. `204`; `404` if none is held; `409` after the deadline |
| DELETE | `/api/v1/games/{id}/participations/me` | Also declines a held seat |
| POST | `/api/v1/games/{id}/participations/{pid}/approve` | In an approval game the host can approve a waitlisted entry |

## Keeping the hand-over atomic

Three things can go wrong when a cancellation and new applications overlap.

1. **A new applicant takes the freed seat ahead of the waitlist.** The seat is never
   released and re-reserved. It stays counted in `current_count` and changes owner
   inside the cancelling transaction, so no other request ever sees it free.
2. **An applicant is waitlisted just as a seat frees up, and neither side notices.**
   The cancellation looks at the waitlist, finds it empty and releases the seat. At
   the same moment an application sees the game full and joins the waitlist. Both
   commit: a free seat and a waiting player, and the next newcomer would get the seat.
3. **Two cancellations seat the same waiting player**, or a player accepts an offer
   while the worker expires it.

All three are closed by one **seat lock per game**, a reader-writer lock taken as a
PostgreSQL transaction-level advisory lock (`GameRepository.lock_seats`):

| Who | Mode | Why |
| --- | --- | --- |
| Applying, accepting an offer, the host approving | Shared | They do not wait for each other; seats among them are settled by the `CapacityGuard` |
| Cancelling, expiring offers, the worker's sweep | Exclusive | While a seat changes hands, no application is half-way between "seated" and "waitlisted", and every committed waitlist entry is visible |

With the lock, case 2 has two outcomes. If the cancellation gets the lock first, the
application waits, then finds the seat free and takes it. If the application gets it
first, the cancellation waits for it to commit, then sees the new waitlist entry and
hands the seat over.

An advisory lock is used instead of a lock on the `games` row because row locks have
no mode that lets applicants share: a shared row lock would block the `UPDATE` that
takes a seat. Locks are always taken in the same order: `users` rows (schedule check),
the seat lock, participation rows, the `games` row.

The cost on the hot path is one extra statement per application and no waiting unless
a seat of that game is being freed at that moment.

## Worker

`python -m app.worker` runs these on every tick (`WORKER_INTERVAL_SECONDS`, 60 by
default), each game in its own transaction under its exclusive seat lock:

- **Expire offers** whose deadline has passed and pass the seats on. An offer can
  therefore stay open up to one tick past its deadline; accepting is refused from the
  deadline on regardless.
- **Fill free seats**: games that have a free seat and someone waiting who fits. Seats
  are handed over when they free up, so this normally finds nothing. It covers seats
  that became available outside a request, such as a Redis seat counter that was too
  low and has been reloaded.
- **Deliver notifications** from the outbox, in a loop of its own on a shorter
  interval (`NOTIFICATION_INTERVAL_SECONDS`, 2 by default), so a slow push service
  never delays expiring offers.

Each job runs in its own session; one that fails is logged and rolled back, and the
jobs after it still run on that tick.

Every job can run from several workers at once: the seat lock serializes work on one
game, and an offer that is already closed is not found again.

## Notifications are queued once

A notification is written to `notification_outbox` in the same transaction as the
change it reports, so a change that rolls back notifies nobody and one that commits is
not forgotten. Each row names its event in `dedupe_key` (unique); queueing the same
event again does nothing.

| Notification | To | `dedupe_key` |
| --- | --- | --- |
| `GAME_CONFIRMED` | Every joined player when the game fills | `game-confirmed:{game}:{user}`: once per player and game, even if the game reopens and fills again |
| `SEAT_CONFIRMED` | A player seated from the waitlist | `seat-confirmed:{participation}:{waitlist number}` |
| `SEAT_OFFERED` | A player a seat is held for | `seat-offered:{participation}:{deadline}` |
| `SEAT_OFFER_EXPIRED` | A player whose offer ran out | `seat-offer-expired:{offer}` |
| `WAITLIST_SEAT_FREE` | The host of an approval game | One per freed seat |

The worker claims undelivered rows with `FOR UPDATE SKIP LOCKED`, sets `sent_at` and
commits, then hands them to the `Notifier` with no transaction open. Two workers never
pick the same row, and a row is pushed at most once; the inbox has it either way. [notifications.md](notifications.md) lists every kind and
describes the inbox and live delivery.

## Tests

`backend/tests/test_waitlist.py` covers the rules above and these races, the races once
per seat-reservation strategy:

- A seat frees up while 15 new players apply: the waiting player gets it, all 15 are
  waitlisted.
- Five seated players leave at once with seven waiting: the first five in line are
  seated, in order.
- A player accepts while the worker expires the offer: exactly one of the two happens.
- Three workers expire the same offer: the seat moves one place down the line.
- The host approves from the waitlist while players leave.

## Web app

A held seat opens `/games/:id/offer`: a countdown to the deadline, 承諾して参加確定 and
今回は見送る. The `SEAT_OFFERED` notification and the banner on マイ試合 lead there; the
game page shows the same choice in the player's status card.

## Not yet covered

- Delivering notifications to devices.
- Expiring requests the host has not answered within 48 hours.
- `Idempotency-Key` on apply and approve.
