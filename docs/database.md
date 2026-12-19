# Database

PostgreSQL 17 with PostGIS. The schema is managed by Alembic (`backend/alembic/versions`,
one numbered revision per change, `0001` to `0024`); each file's docstring says what
it adds. There are 21 tables:

| Table | Purpose | Key constraints |
| --- | --- | --- |
| `users` | Accounts and profile; a deleted account keeps its row with `deleted_at` set | `email` unique |
| `user_identities` | LINE / Google accounts linked to a user | (`provider`, `subject`) unique, (`user_id`, `provider`) unique |
| `account_keys` | Keyed hashes of a verified phone or LINE account, kept after deletion to carry the attendance record over | (`user_id`, `kind`) unique, index (`kind`, `key_hash`) |
| `sports` | Sport master with default roster size | `code` unique |
| `user_sports` | Skill level per user and sport | PK (`user_id`, `sport_id`) |
| `user_photos` | Photos shown with the self-introduction | index `user_id` |
| `push_subscriptions` | Web Push endpoints per device | `endpoint` unique |
| `venues` | Venue master (seeded from CSV) | `name` unique, GiST index on location |
| `games` | A game posted by a host | `current_count <= capacity`, `ends_at > starts_at`, venue or pinned location required, GiST index on `point_lat/lng` |
| `participations` | A user's place in a game | (`game_id`, `user_id`) unique |
| `urgent_calls` | The host's call for substitutes during a game: seats wanted, seats taken, closing time | One `OPEN` row per game (partial unique index); `filled <= seats` |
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
| `conversation_leaves` | Players who left the chat of a game that is over | PK (`conversation_id`, `user_id`) |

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

`venues.lat/lng` and `games.location_lat/lng` (a pinned spot, for games not at a
registered venue) are plain WGS84 decimals.

`games.point_lat/lng` is where the game takes place for distance search: the pinned
spot, else the venue's coordinates, NULL when neither is known. It is a copy, set when
the game is posted (`Game.place_at_venue` / `Game.pin`) and refreshed by the seed when a
venue's coordinates change (`GameRepository.refresh_venue_points`), so that the nearby
search (`sort=near`, `radius_km`) measures one column with one index instead of
`COALESCE(pin, venue)`, which no index can serve.

Expression GiST indexes on `geography(ST_MakePoint(lng, lat))` (`ix_games_point`,
`ix_venues_location`) support distance queries. The query must use the same expression
for the index to apply:

```sql
SELECT id FROM games
WHERE ST_DWithin(ST_SetSRID(ST_MakePoint(point_lng, point_lat), 4326)::geography,
                 ST_SetSRID(ST_MakePoint(127.6809, 26.2124), 4326)::geography, 3000);
```

## Loading related rows

Relationships whose loading would otherwise be implicit are `lazy="raise"`, so a code
path that touches one without loading it fails in tests instead of issuing a query per
row: `Game.host`, `Game.sport`, `Game.venue`, and `User.sports` / `User.photos`. The
sports and photos are loaded only where a profile is shown (`/users/me` and the routes
that answer with `MyProfile`, sign-in, `GET /users/{id}`) through
`UserRepository.load_profile` or `get(..., with_profile=True)`; the signed-in user that
every other request looks up is a single-row SELECT.
