# Handing a game over

A host who can no longer run a game hands it to one of the players in it. The game
keeps its seats, waitlist and chat; only `games.host_id` changes.

## Endpoints

All require a bearer token.

| Method | Path | Who | Purpose |
| --- | --- | --- | --- |
| GET | `/api/v1/games/{id}/host-transfer` | Host, player asked | The open request, or `null` |
| POST | `/api/v1/games/{id}/host-transfer` | Host | Ask `{ "user_id": 12 }` to take over. `201` |
| DELETE | `/api/v1/games/{id}/host-transfer` | Host | Take the request back. `204` |
| POST | `/api/v1/games/{id}/host-transfer/accept` | Player asked | Become the host. `204` |
| POST | `/api/v1/games/{id}/host-transfer/decline` | Player asked | `204` |

## Rules

- The new host must hold a seat in the game (`JOINED`); 422 otherwise.
- Nothing changes until the player accepts. Until then the host can take the request
  back, and only one request per game is open at a time (409 for a second one; a
  partial unique index on `host_transfers` backs this).
- After acceptance the former host is an ordinary player. They keep their seat, and to
  drop out they leave the game like anyone else. Answering requests, and everything
  else that checks `host_id`, follows the new host at once.
- A request lapses when the player asked leaves the game, and cannot be made or
  accepted once the game has started or was cancelled (409).
- Handing over the venue booking is between the two people; the app does not track it.
- Notifications: `HOST_TRANSFER_REQUESTED` to the player asked,
  `HOST_TRANSFER_ACCEPTED` or `HOST_TRANSFER_DECLINED` to the former host.

## Concurrency

Accepting and leaving the game at the same moment must not end with a host who is not
in the game. Both lock the player's participation row first: whichever comes second
sees the other's result. If the player became host first, leaving answers 409 (the
host cannot leave); if they left first, accepting answers 422. Leaving checks the host
again after taking the lock rather than trusting what it read before.
