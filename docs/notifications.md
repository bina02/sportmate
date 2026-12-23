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
| GET | `/api/v1/push/config` | `{ "public_key": "..." }` for `PushManager.subscribe`; `null` when Web Push is not set up. No token needed |
| PUT | `/api/v1/push/subscriptions` | Register this device for Web Push (`PushSubscription.toJSON()`). `204` |
| DELETE | `/api/v1/push/subscriptions?endpoint=` | Stop Web Push to this device. `204` |
| WebSocket | `/api/v1/ws` | `{ "type": "notification", "notification": {...} }` as they are delivered (see [chat.md](chat.md)) |

A notification carries `kind`, `game_id` (when it is about a game) and `data`, the few
values the text needs, such as `nickname`, `reason` or `expires_at`. The sentence
itself is composed by the client (`frontend/src/notificationText.ts`), so wording and
language stay out of the database.

## From a change to a user's screen

```
request or worker job
  -> change rows + INSERT notification_outbox   (one transaction)

worker, every NOTIFICATION_INTERVAL_SECONDS (default 2), one short transaction:
  -> UPDATE ... SET sent_at = now() WHERE id IN
       (SELECT ... WHERE sent_at IS NULL ORDER BY id LIMIT 100 FOR UPDATE SKIP LOCKED)
  -> load the batch's devices and game titles (two IN queries)
  -> COMMIT
then, with no transaction open, up to 10 notifications at a time:
  -> PUBLISH events:user:<id>  (Redis)  -> API process holding the socket -> client
  -> Web Push to each registered device  -> push service -> service worker
then one short transaction:
  -> DELETE devices the push services reported gone
```

- **Queued with the change.** The row is written in the same transaction as what it
  reports. A change that rolls back notifies nobody; one that commits is not forgotten,
  even if the process dies right after.
- **Once.** `dedupe_key` (unique) names the event; queueing the same event again does
  nothing. The table below lists the keys.
- **In the inbox at once.** The inbox reads the table directly, so a notification is
  visible from the moment its transaction commits, whether or not the worker has
  delivered it yet. Delivery only makes an open app notice it without polling.
- **Pushed at most once.** `sent_at` is set when the worker claims the batch, before
  anything is pushed, and that claim commits at once. No lock or transaction is held
  while Redis and the push services are called, so a slow push service (10 seconds per
  device at worst) delays only its own batch. If the worker dies after the claim, that
  batch is not pushed; it is in the inbox all the same, and the app refreshes the inbox
  whenever it opens. A batch is never pushed twice.
- **One bad row holds nothing up.** A row of an unknown kind, or one whose push raises,
  is logged and skipped; it keeps its `sent_at` and is not tried again. The other
  notifications of the batch go out regardless. Redis being down is not an error here:
  the publish is skipped with a warning, as for any other live event.
- **No query per notification.** The devices of every user in the batch and the titles
  of their games are loaded once, before the claim commits; if that fails, the claim
  rolls back and the next run takes the same batch.
- **Several workers.** `SKIP LOCKED` keeps two workers off the same row, and a claimed
  row has `sent_at` set, so no later run picks it again.
- **Devices without an open app** get it by Web Push when the user turned it on (below).
  Either way the notification is in the inbox the next time they open the app.

Jobs that run on the clock (expiring offers, the minimum-players check, attendance)
run every `WORKER_INTERVAL_SECONDS` in a loop of their own; delivery runs on the short
interval in another. The two are separate tasks, so a slow push batch never delays an
expiring seat offer, and a long job run never delays notifications. Each job runs in
its own session: one that raises is logged and rolled back, and the jobs after it still
run. On `SIGTERM` (`docker stop`) or `SIGINT` both loops finish what they are doing and
the worker exits.

## What is sent

| Kind | To | When | `dedupe_key` |
| --- | --- | --- | --- |
| `JOIN_REQUESTED` | Host of an approval game | Someone applies; one notification for a group application | `join-requested:{game}:{applicant}:{day}` (once a day per applicant) |
| `ADDED_BY_FRIEND` | Friends included in someone's application | With the application; `data.confirm_by` says until when to say yes | `added-by-friend:{request}:{user}` |
| `COMPANION_DECLINED` | Whoever brought a friend along | The friend said no or did not answer (`data.reason`) | Per participation and application |
| `REMOVED_BY_HOST` | A removed player | The host takes them out | `removed-by-host:{participation}` |
| `REQUEST_APPROVED` | Applicant | The host approves | Per participation and application |
| `REQUEST_REJECTED` | Applicant | The host declines, or the game fills before an answer (`data.reason = GAME_FULL`) | Per participation and application |
| `GUESTS_REQUESTED` | Host | A seated player asks to bring more guests (`data.guests`, `data.current`, `data.participation_id`) | Per request |
| `GUESTS_APPROVED` / `GUESTS_REJECTED` | That player | The host answers; `data.guests` is the number asked for | Per answer |
| `GAME_CONFIRMED` | Every seated player | The game fills | `game-confirmed:{game}:{user}` |
| `BOOKING_NEEDED` | Host of a game posted as 人数が集まり次第予約 | The game fills; `data.deadline` is when it is cancelled if still not booked | `booking-needed:{game}` |
| `GAME_CANCELLED` | Everyone seated, waiting or pending | The minimum-players check cancels the game, the venue was never booked (`BOOKING_NOT_MADE`), the host calls it off (`data.note`), or the host deletes their account. `data.reason` is the `CancelReason` | `game-cancelled:{game}:{user}` |
| `SEAT_CONFIRMED` | Player seated from the waitlist | A seat frees up early enough | `seat-confirmed:{participation}:{waitlist number}` |
| `SEAT_OFFERED` | Player a seat is held for | A seat frees up close to the start | `seat-offered:{participation}:{deadline}` |
| `SEAT_OFFER_EXPIRED` | Player whose offer ran out | The deadline passes | `seat-offer-expired:{offer}` |
| `WAITLIST_SEAT_FREE` | Host of an approval game | A seat frees up with people waiting | One per freed seat |
| `CHECK_IN_OPEN` | Every seated player | Check-in opens, 30 minutes before the start | `check-in-open:{participation}` |
| `NO_SHOW_RECORDED` | The player | Attendance becomes final with a no-show | Per participation |
| `PLAYER_LEFT_EARLY` | The host | A checked-in player reports leaving during the game | Per participation |
| `LEFT_EARLY_RECORDED` | The player | Attendance becomes final with `LEFT_EARLY` | Per participation |
| `URGENT_CALL` | Players waiting for the game, and players of the sport in its area | The host calls for substitutes during the game ([urgent-call.md](urgent-call.md)) | `urgent-call:{game}:{user}`: once per person and game |
| `URGENT_CALL_ACCEPTED` | The host | Someone takes a seat from the call | Per call and player |
| `HOST_TRANSFER_REQUESTED` / `_ACCEPTED` / `_DECLINED` | The player asked / the former host | See [host-transfer.md](host-transfer.md) | Per transfer |
| `FRIEND_REQUEST` / `FRIEND_ACCEPTED` | The other person | See [social.md](social.md) | Per pair, kind and day |
| `BLOCKED_USER_JOINED` | A seated player | Someone they blocked is seated | Per game and person |
| `ACCOUNT_SANCTIONED` | The reported player | Held automatically, or warned, suspended or banned by an admin ([reports.md](reports.md)) | Per sanction |

Chat messages are not notifications: they have their own unread count and live event
(see [chat.md](chat.md)).

`CHECK_IN_OPEN` is queued by the worker for games whose check-in window has opened and
that have not started. A player seated after the reminder went out gets their own, and
a worker that was down during the window's first minutes catches up on its next run.

## Web Push

`WebPushNotifier` (`app/services/web_push.py`) runs behind the same dispatcher as the
WebSocket delivery, as a second `Notifier`. It is on when `VAPID_PUBLIC_KEY`,
`VAPID_PRIVATE_KEY` and `VAPID_SUBJECT` are set (`python -m scripts.vapid_keys` prints a
new pair); otherwise `/push/config` answers `null` and the app hides the switch.

- **Devices.** `push_subscriptions` holds one row per browser or installed app:
  endpoint (unique) and the two keys the payload is encrypted with. A device belongs to
  the account that registered it last; the app registers it again after every sign-in
  and removes it on sign-out, so a shared phone never shows another person's
  notifications.
- **Endpoints.** The worker posts to the URL a client hands over, so only `https` URLs
  at the push services in use are accepted (FCM, Mozilla, Apple, Windows;
  `PUSH_SERVICE_HOSTS` in `app/schemas/push.py`).
- **Payload.** The inbox entry as JSON (`id`, `kind`, `game_id`, `game_title`, `data`,
  `created_at`), encrypted with `aes128gcm` and signed with VAPID (`pywebpush`). The
  service worker (`frontend/src/sw.ts`) builds the text with the same
  `notificationText.ts` as the app, and a tap opens the screen the notification is
  about.
- **Delivery options.** `Urgency: high` for seat offers, check-in reminders and
  cancellations. `TTL` is 12 hours, and for a seat offer the time left until it
  expires, so a phone that comes back online late is not told about an offer that is
  gone.
- **Failures.** A device the push service reports as gone (`404`/`410`) is not tried
  again for the rest of the batch and is deleted in a short transaction after it. Any
  other failure is logged and the notification still counts as delivered: it is in the
  inbox already, and Web Push is best effort.

On iPhone and iPad, Safari offers Web Push only to the app added to the home screen
(iOS 16.4 and later). The profile screen explains this and shows how to add it.

## Reading

`read_at` is set once and never cleared. Opening the inbox does not mark anything by
itself; the client marks a notification when it is tapped, or all of them with
`read-all`. The unread count is a count over `(user_id, id)` with `read_at IS NULL`.

## Tests

`backend/tests/test_notifications.py` covers the inbox (newest first, unread count,
read state, another user's notification is a 404), what applying, approving and
declining queue for the host, the applicant and friends brought along, the check-in
reminder being queued once, and a notification reaching an open WebSocket after the
worker's delivery run. `test_waitlist.py` covers three workers draining the queue
with each notification pushed once, and a row of an unknown kind or one whose push
fails being skipped while the rest of the batch goes out. `test_worker.py` covers a
failing job not stopping the jobs after it, and a stuck delivery run not holding back
the jobs (and stopping cleanly). `test_min_players.py` reads the cancellation notices from the
outbox. `test_push.py` covers registering, moving and removing a device, the endpoint
check, the notifier (every device, gone ones dropped, a failing one kept, urgency and
TTL), a batch of six notifications for three users pushed with four queries in all
(claim, devices, titles, deleting a gone device) and the sender against a stand-in push service on localhost (encrypted body,
VAPID header, `410` reported as gone).

## Not yet covered

- Per-kind mute settings and cleaning up old notifications.
