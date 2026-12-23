# Reports

Blocking keeps someone out of your way, but nobody else hears about it. A report tells
the people who run the app, and enough reports from strangers stop the player from
reaching anyone until an admin has looked.

## Endpoints

All require a bearer token.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/reports` | `{ "user_id", "reason", "message_id"?, "game_id"?, "note"?, "block"? }`. `204` |
| GET | `/api/v1/users/me/restriction` | `{ restricted, kind, ends_at, note }`: whether you are held, suspended or banned |
| GET | `/api/v1/admin/reports` | Admin. Players with open reports |
| GET | `/api/v1/admin/reports/users/{id}` | Admin. Every report on the player, with the chat around each reported message |
| POST | `/api/v1/admin/reports/users/{id}/decision` | Admin. `{ "action": "DISMISS" \| "WARNING" \| "SUSPENSION" \| "BAN", "days"?, "note"? }` |
| POST | `/api/v1/admin/users/{id}/lift` | Admin. End every hold, suspension and ban in force. `204` |

The admin routes answer `404` to anyone who is not an admin, as if they did not exist.

## Reporting

The app reports from three places: the ⋯ menu on a profile, holding a chat message
(the report then carries `message_id`), and a game (`game_id`). The sheet has one
choice of reason and "ブロックもする", ticked by default.

| Reason | |
| --- | --- |
| `HARASSMENT` | 嫌がらせ・暴言 |
| `SEXUAL` | 性的なメッセージ・行為 |
| `DANGEROUS_PLAY` | 危険なプレー |
| `SPAM` | スパム・勧誘 |
| `INAPPROPRIATE_PROFILE` | 不適切なプロフィール |
| `OTHER` | その他 |

No-shows are not a reason: the attendance record already counts them
([attendance.md](attendance.md)).

| Rule | Response |
| --- | --- |
| Reporting yourself | 422 |
| Unknown or deleted account | 404 |
| `message_id` that is not theirs, or in a conversation the reporter cannot read | 404 |
| `game_id` the two were not both in (host, or applied) | 404 |
| The same person again within 24 hours | 409 |
| More than `REPORT_LIMIT_PER_DAY` (10) reports in 24 hours | 429 |

- **Silent.** The reported player is not told. With `block` the reporter also blocks
  them, exactly as `PUT /blocks/{id}` does ([social.md](social.md#blocks)).
- **Evidence is kept.** Chat messages are never deleted ([chat.md](chat.md)), so a
  report points at the message. A report keeps what the profile showed at the time
  (`profile_snapshot`: nickname, ID, bio, pictures), because the player can change it
  afterwards.
- **Urgent.** A `SEXUAL` report with a junior-high or high-school student on either
  side (`app/domain/school.py`) is marked `urgent` and comes first on the admin page,
  however few reports there are.

## The automatic hold

When `REPORT_HOLD_REPORTERS` (5) **unrelated** players have open reports on someone
within `REPORT_HOLD_WINDOW_DAYS` (30), the account is held (`sanctions.kind = HOLD`)
until an admin decides. The player is notified (`ACCOUNT_SANCTIONED`).

Reporting is easy, so the hold has to be hard to trigger on purpose:

| Abuse | Answer |
| --- | --- |
| A group of friends reports someone together | Friends count as one voice. Reporters are counted in order, skipping anyone who is friends with one already counted (`unrelated_count`) |
| One person reports from several accounts | Accounts that share a phone or LINE key are related too ([phone-verification.md](phone-verification.md#how-the-record-follows)), and with phone verification on only verified reporters count |
| Old grudges add up | Only reports from the last 30 days, and only open ones: a dismissal clears them |
| Two reports arrive together and both place a hold | Reports on one player run under an advisory lock on that player (`ReportRepository.lock_target`) |

`REPORT_HOLD_REPORTERS=0` turns the hold off.

## What a restriction stops

A hold, a suspension and a ban each answer `403 Account restricted` on the ways one
player reaches others:

- joining a game, hosting one, taking a seat from a call for substitutes, saying yes to
  an invitation (everything behind `get_verified_user`);
- sending a chat message, in a DM or a game chat;
- sending a friend request.

Reading, cancelling a game they are in, and everything else stay open, so a held
player can still get out of commitments. The app shows one line on マイページ.

Like a block, a sanction is on the person: every check reads it through `same_person`,
so deleting the account and signing up again with the same phone or LINE account does
not lift it.

## Admin decisions

An admin is a user with `users.is_admin`, set by hand in the database:

```sql
UPDATE users SET is_admin = true WHERE handle = '...';
```

The web app shows them 通報の確認 in 設定. The page lists players with open reports
(urgent first, then held, then by how many reported them); a player's page shows the
reports with the chat around each message, and four buttons:

| Action | Effect |
| --- | --- |
| 問題なし (`DISMISS`) | Reports closed as `DISMISSED`. A hold ends |
| 警告 (`WARNING`) | The player is told; nothing is restricted. A hold ends |
| 7日停止 (`SUSPENSION`, `days`) | Restricted until then. Replaces a hold or an earlier suspension |
| 永久停止 (`BAN`) | Restricted until lifted |

A decision closes every open report on the person at once, and the player gets
`ACCOUNT_SANCTIONED` with `data.kind`, `data.ends_at` and the admin's `data.note`
(except for a dismissal). A warning or dismissal leaves an earlier suspension or ban in
force; `POST /admin/users/{id}/lift` ends it.

## Tables

| Table | |
| --- | --- |
| `reports` | One per report: reporter, target, reason, note, `message_id`, `game_id`, `profile_snapshot`, `urgent`, `status` (`OPEN`, `ACTIONED`, `DISMISSED`) and who resolved it with which sanction |
| `sanctions` | `HOLD`, `WARNING`, `SUSPENSION` or `BAN` on an account, with `ends_at`, the deciding admin (none for a hold), the note shown to the player, and `lifted_at` |
