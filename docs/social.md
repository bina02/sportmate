# Friends and blocks

## Endpoints

All require a bearer token.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/friends` | Accepted friends |
| DELETE | `/api/v1/friends/{user_id}` | End a friendship. `204` |
| GET | `/api/v1/friends/requests` | `incoming` (waiting for your answer) and `outgoing` |
| POST | `/api/v1/friends/requests` | Ask `{ "user_id": 12 }` to be friends. `201` with `state` |
| POST | `/api/v1/friends/requests/{user_id}/accept` | Accept the request that user sent you. `204` |
| DELETE | `/api/v1/friends/requests/{user_id}` | Decline their request, or withdraw yours. `204` |
| GET | `/api/v1/blocks` | Users you have blocked |
| PUT | `/api/v1/blocks/{user_id}` | Block. Idempotent, `204` |
| DELETE | `/api/v1/blocks/{user_id}` | Unblock. `204` |
| GET | `/api/v1/users?nickname=` | Find players by part of their nickname |
| GET | `/api/v1/users?handle=` | Find the one player with exactly this ID (`@` optional) |
| GET | `/api/v1/users/{id}` | Profile, with `friendship`: `NONE`, `REQUEST_SENT`, `REQUEST_RECEIVED` or `FRIENDS` |
| GET | `/api/v1/games?friends=true` | Upcoming games a friend hosts or has joined |

## Finding someone: IDs and QR codes

Nicknames are free text and not unique, so a nickname search cannot single out the
person standing next to you. Every account therefore has a **handle** (`users.handle`,
shown as `@kenta_okinawa`): 3–20 characters of `a-z`, `0-9` and `_`, unique, stored
lowercase without the `@` (`app/domain/handles.py`).

- **Picked at sign-up, changeable later.** The sign-up form asks for it
  (`POST /auth/oauth/signup`), and `PATCH /users/me` changes it. Both answer
  `409 handle_taken` when someone else has it; the unique constraint decides when two
  people ask at once. `GET /auth/handles/{handle}` tells the forms whether an ID is free
  while it is typed. Accounts older than this feature got `user<id>`.
- **Search is by the whole ID.** `GET /users?handle=` finds at most one player and
  nothing for part of an ID, so accounts cannot be listed by trying prefixes. Blocks
  hide the account as in the nickname search. Results of both searches carry the
  handle, which tells apart people with the same nickname.
- **A deleted account has no handle**, so the ID is free again.
- **QR code.** `/friends` shows the player's own code: a link to `/users/{id}`, so any
  phone camera can read it (the same idea as check-in), and the profile it opens has
  the request button. The link uses the account id, not the handle, so a printed or
  saved code keeps working after an ID change.

## Friend requests

A friendship is one row in `friendships`, from the user who asked to the user who was
asked. It is `PENDING` until the other side accepts, then `ACCEPTED` and mutual. Only
accepted friends can be brought along when applying for a game
([participation.md](participation.md)).

| Rule | Response |
| --- | --- |
| The other user has already asked you | `201`, `state: FRIENDS`. Two crossing requests make a friendship; nobody has to answer |
| You have already asked, or you are already friends | 409 |
| Unknown user, or a block exists in either direction | 404 |
| Request to yourself | 422 |
| Accepting a request you sent yourself, or one that does not exist | 404 |

- **Declining is silent.** The row is deleted and the sender is not told. They may ask
  again.
- **Notifications.** The receiver gets `FRIEND_REQUEST`, the sender gets
  `FRIEND_ACCEPTED`. Each is queued at most once per pair and day, so asking again
  after a decline does not notify a second time the same day.
- **Concurrency.** Every change between two users first locks both `users` rows in id
  order. Two requests crossing at the same moment therefore run one after the other
  and end as exactly one accepted friendship, and a request cannot slip past a block
  that is being written.

## Blocks

Okinawa is small, and two people who do not get along will keep meeting at games. A
block therefore does not keep anyone out of other people's games. It helps the person
who blocked stay clear of the other, and the blocked person is never shown anything.
The one exception is the blocker's own games: a host decides who plays in theirs.

| Effect | Detail |
| --- | --- |
| Friendship ends | The friendship or pending request between the two is deleted. Unblocking does not bring it back |
| No requests | Neither can send the other a friend request (404) |
| Profiles hidden | `GET /users/{id}` answers 404 for both, the same as for an unknown account. Neither appears in the other's search |
| Game list | Games hosted by someone you blocked are left out of your list. The game page itself still opens |
| Warning on the game page | `blocked_user_joined: true` when someone you blocked holds a seat. The app asks once more before you apply |
| Notification | If you are already in a game and someone you blocked is seated later, you get `BLOCKED_USER_JOINED`, once per game and person |
| Your own games | Someone you blocked cannot apply to a game you host, on their own or as a companion ([abuse.md](abuse.md)) |

A block is one row in `blocks` and has a direction: the effects in the game list, the
warning and the notification apply to the person who blocked only.

### A block follows the person to a new account

Deleting the account and signing up again would otherwise be a way out of every block.
So when a blocked account is deleted (退会), the blocks *on* it stay (the blocks it made
itself are deleted with it), and every check reads them through the account keys
(`same_person`, [phone-verification.md](phone-verification.md#how-the-record-follows)):
a new account that verifies the same phone number or signs up with the same LINE
account is blocked by everyone who blocked the old one, with all the effects above. The
blocker's list shows the new account (a deleted one with no successor is not listed),
and unblocking it lifts the block on the earlier accounts too. The row keeps only the
two ids; the deleted account's personal data is wiped as before
([auth.md](auth.md)). A new account that has verified neither (Google only, no phone)
is not recognised; with phone verification on it cannot join or host until it verifies,
and verifying the old number brings the blocks back.

## Web app

- `/friends`: the player's own ID and QR code, search by nickname or by `@ID`, answer incoming requests (承認 / 拒否), open a DM with
  a friend, see sent requests and undo blocks. A link leads to the home list filtered
  to games friends host or play in (`/?friends=1`).
- `/users/:id`: another player's attendance record and, depending on the friendship,
  a button to send a request, answer one or open a DM. The ⋯ menu reports
  ([reports.md](reports.md)) or blocks; blocking asks for confirmation in a sheet first.
- `/profile` shows the player's own record as others see it; `/profile/edit` changes
  nickname, ID, bio, age group, area and sport levels.
