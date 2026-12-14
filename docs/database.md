# Database

PostgreSQL 17 with PostGIS. Thirteen tables are created by the initial Alembic migration. Migration `0002` adds the
game title, end time, area, fee and notes columns, `0003` the waitlist sequence, `0004`
`games.cancel_reason` and `games.min_players_checked_at` for the minimum-players check, and
`0005` the `notification_outbox` table and the one-open-offer index on `seat_offers`, and
`0006` `attendance_confirmations.attended` and `participations.late_cancel_waived`, and
`0007` the `host_transfers` table, and
`0008` `conversations.dm_key`, the `conversation_reads` table and a chat for every existing game, and
`0009` `notification_outbox.read_at` and the inbox index on (`user_id`, `id`).

| Table | Purpose | Key constraints |
| --- | --- | --- |
| `users` | Accounts and profile | `email` unique |
| `sports` | Sport master with default roster size | `code` unique |
| `user_sports` | Skill level per user and sport | PK (`user_id`, `sport_id`) |
| `venues` | Venue master (seeded from CSV) | `name` unique, GiST index on location |
| `games` | A game posted by a host | `current_count <= capacity`, `ends_at > starts_at`, venue or pinned location required |
| `participations` | A user's place in a game | (`game_id`, `user_id`) unique |
| `seat_offers` | Freed seat held for a waiting player, with a deadline | One `OFFERED` row per participation (partial unique index) |
| `host_transfers` | A host asking a seated player to take the game over | One `PENDING` row per game (partial unique index) |
| `notification_outbox` | Notifications queued with the change they report; also each user's inbox (`read_at`) | `dedupe_key` unique |
| `attendance_confirmations` | What a checked-in player says about one who did not check in (`attended` true or false) | (`game_id`, `confirmer_id`, `target_id`) unique |
| `friendships` | Friend requests and friends | PK (`user_id`, `friend_id`), not self |
| `blocks` | One-directional blocks | PK (`blocker_id`, `blocked_id`), not self |
| `conversations` | DM or game chat room | `game_id` required for GAME, unique; `dm_key` required for DM, unique |
| `conversation_members` | DM members (game chat members come from participations) | PK (`conversation_id`, `user_id`) |
| `messages` | Chat messages | index (`conversation_id`, `id`) |
| `conversation_reads` | How far a user has read a conversation | PK (`conversation_id`, `user_id`) |

## Roster integrity

The roster limit is enforced by the database regardless of how a seat is reserved:
`games.current_count` can never exceed `games.capacity` (CHECK constraint), and a user
can hold only one participation per game (unique constraint). Seat reservation itself
sits behind the `CapacityGuard` interface (`app/domain/capacity.py`), so strategies
(row lock, conditional `UPDATE`, Redis counter) can be swapped by configuration and
compared under load; see [concurrency.md](concurrency.md). `current_count` is the
number of joined players plus the seats held for waiting players
([waitlist.md](waitlist.md)).

## Location

`venues.lat/lng` and `games.location_lat/lng` are plain WGS84 decimals. Expression
GiST indexes on `geography(ST_MakePoint(lng, lat))` support distance queries such as
check-in radius and nearby games:

```sql
SELECT name FROM venues
WHERE ST_DWithin(ST_MakePoint(lng, lat)::geography,
                 ST_MakePoint(127.6809, 26.2124)::geography, 3000);
```
