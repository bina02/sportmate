# Notifications

Everything the service tells a user about (a seat offer, a host's answer, a friend
request) goes through one table, `notification_outbox`. It is the queue the worker
delivers from and, at the same time, the user's inbox.

## Endpoints

All require a bearer token and only ever show the caller's own notifications.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/notifications?before=&limit=` | Newest first, with `game_title` and `read_at`; page back with `before=<last id>` |
| GET | `/api/v1/notifications/unread-count` | `{ "count": 3 }` |
| POST | `/api/v1/notifications/{id}/read` | Mark one read. `204`; `404` if it is not yours |
| POST | `/api/v1/notifications/read-all` | Mark everything read. `204` |
| WebSocket | `/api/v1/ws` | `{ "type": "notification", "notification": {...} }` as they are delivered (see [chat.md](chat.md)) |

A notification carries `kind`, `game_id` (when it is about a game) and `data`, the few
values the text needs, such as `nickname`, `reason` or `expires_at`. The sentence
itself is composed by the client (`frontend/src/notificationText.ts`), so wording and
language stay out of the database.

## From a change to a user's screen

```
request or worker job
  -> change rows + INSERT notification_outbox   (one transaction)

worker, every NOTIFICATION_INTERVAL_SECONDS (default 2)
  -> SELECT ... WHERE sent_at IS NULL FOR UPDATE SKIP LOCKED
  -> PUBLISH events:user:<id>  (Redis)  -> API process holding the socket -> client
  -> SET sent_at
```

- **Queued with the change.** The row is written in the same transaction as what it
  reports. A change that rolls back notifies nobody; one that commits is not forgotten,
  even if the process dies right after.
- **Once.** `dedupe_key` (unique) names the event; queueing the same event again does
  nothing. The table below lists the keys.
- **In the inbox at once.** The inbox reads the table directly, so a notification is
  visible from the moment its transaction commits, whether or not the worker has
  delivered it yet. Delivery only makes an open app notice it without polling.
- **Delivery can repeat, never be lost.** `sent_at` is set after the event is published.
  If the worker stops in between, the next run publishes again; the client treats the
  event as a hint to reload the inbox and the unread count, so a repeat changes nothing.
- **Several workers.** `SKIP LOCKED` keeps two workers off the same row.
- **Offline users** get no event. They find the notification in the inbox the next time
  they open the app. Push to devices that are not connected is a second `Notifier`
  (`app/domain/notifications.py`) behind the same dispatcher.

Jobs that run on the clock (expiring offers, the minimum-players check, attendance)
still run every `WORKER_INTERVAL_SECONDS`; only delivery runs on the short interval.

## What is sent

| Kind | To | When | `dedupe_key` |
| --- | --- | --- | --- |
| `JOIN_REQUESTED` | Host of an approval game | Someone applies; one notification for a group application | `join-requested:{request}` |
| `ADDED_BY_FRIEND` | Friends included in someone's application | With the application | `added-by-friend:{request}:{user}` |
| `REQUEST_APPROVED` | Applicant | The host approves | Per participation and application |
| `REQUEST_REJECTED` | Applicant | The host declines, or the game fills before an answer (`data.reason = GAME_FULL`) | Per participation and application |
| `GAME_CONFIRMED` | Every seated player | The game fills | `game-confirmed:{game}:{user}` |
| `GAME_CANCELLED` | Everyone seated, waiting or pending | The minimum-players check cancels the game | `game-cancelled:{game}:{user}` |
| `SEAT_CONFIRMED` | Player seated from the waitlist | A seat frees up early enough | `seat-confirmed:{participation}:{waitlist number}` |
| `SEAT_OFFERED` | Player a seat is held for | A seat frees up close to the start | `seat-offered:{participation}:{deadline}` |
| `SEAT_OFFER_EXPIRED` | Player whose offer ran out | The deadline passes | `seat-offer-expired:{offer}` |
| `WAITLIST_SEAT_FREE` | Host of an approval game | A seat frees up with people waiting | One per freed seat |
| `CHECK_IN_OPEN` | Every seated player | Check-in opens, 30 minutes before the start | `check-in-open:{participation}` |
| `NO_SHOW_RECORDED` | The player | Attendance becomes final with a no-show | Per participation |
| `HOST_TRANSFER_REQUESTED` / `_ACCEPTED` / `_DECLINED` | The player asked / the former host | See [host-transfer.md](host-transfer.md) | Per transfer |
| `FRIEND_REQUEST` / `FRIEND_ACCEPTED` | The other person | See [social.md](social.md) | Per pair, kind and day |
| `BLOCKED_USER_JOINED` | A seated player | Someone they blocked is seated | Per game and person |

Chat messages are not notifications: they have their own unread count and live event
(see [chat.md](chat.md)).

`CHECK_IN_OPEN` is queued by the worker for games whose check-in window has opened and
that have not started. A player seated after the reminder went out gets their own, and
a worker that was down during the window's first minutes catches up on its next run.

## Reading

`read_at` is set once and never cleared. Opening the inbox does not mark anything by
itself; the client marks a notification when it is tapped, or all of them with
`read-all`. The unread count is a count over `(user_id, id)` with `read_at IS NULL`.

## Tests

`backend/tests/test_notifications.py` covers the inbox (newest first, unread count,
read state, another user's notification is a 404), what applying, approving and
declining queue for the host, the applicant and friends brought along, the check-in
reminder being queued once, and a notification reaching an open WebSocket after the
worker's delivery run. `test_min_players.py` reads the cancellation notices from the
outbox.

## Not yet covered

- Push to devices without an open connection (Web Push).
- Per-kind mute settings and cleaning up old notifications.
