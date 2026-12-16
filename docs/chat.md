# Chat

Two kinds of conversation share one model: direct messages between friends, and one
group chat per game. `conversations.type` tells them apart (`DM`, `GAME`).

## Endpoints

All require a bearer token.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/conversations` | Your DMs and the chats of games you hold a seat in, latest activity first, with `unread_count` |
| GET | `/api/v1/conversations/unread-count` | Unread messages across all of them |
| POST | `/api/v1/conversations/dm` | `{ "user_id": 12 }`: the DM with a friend, created the first time |
| GET | `/api/v1/games/{id}/conversation` | The game's chat |
| GET | `/api/v1/conversations/{id}/messages?before=&limit=` | One page, oldest first; page back with `before=<first id>` |
| POST | `/api/v1/conversations/{id}/messages` | `{ "body": "..." }`, 1 to 2000 characters. `201` |
| POST | `/api/v1/conversations/{id}/read` | Mark read up to `message_id`, or everything so far. `204` |
| POST | `/api/v1/conversations/{id}/leave` | Leave the chat of a game that has ended or was cancelled. `204`; `409` before that, `422` for a DM |
| WebSocket | `/api/v1/ws` | Live events for the signed-in user |

## Who can read and write

| Conversation | Members | Writing |
| --- | --- | --- |
| DM | The two people; one DM per pair (`conversations.dm_key`, unique) | Only while they are friends. Ending the friendship, or a block (which ends it), closes the DM for writing; what was said stays readable |
| Game chat | Players holding a seat (`JOINED`), the host included. Computed from `participations`, not stored | Until 7 days after the game ends, then read-only |

- Players on the waitlist or waiting for the host's answer do not see the game chat.
  They get in when they are seated and then see the earlier messages; a player who
  leaves the game loses access.
- Every game gets its chat when it is created.
- In a game chat, messages from someone the reader has blocked carry
  `sender_blocked: true` and the app shows them folded. The sender is not told.
- A DM with a junior-high or high-school student shows a badge at the top
  (`other.age_group`, worked out from the birth date).
- Messages are never deleted, so a reported conversation can be reviewed later.

## Leaving a game chat

Once a game has ended (`ends_at` has passed, or it is `FINISHED`) or was `CANCELLED`,
each player can leave its chat (`can_leave: true` in the list). Before that the chat
is how the game is arranged, and the way out is to cancel the participation.

- Leaving adds a row to `conversation_leaves`. The player stays seated in the game;
  only the chat is left.
- The chat drops out of their list and unread count, and they are no longer a
  recipient of its messages (live events are worked out from the same member list).
- Opening it again answers `403` with `"You left this chat"`; there is no way back in.
  Leaving twice is the same as leaving once.

## Unread counts

`conversation_reads` holds, per user and conversation, the id of the last message
read. Unread = messages from other people with a higher id. The marker only moves
forward, and sending a message moves the sender's marker to that message.

## Live delivery

```
POST /conversations/{id}/messages
  -> INSERT message, COMMIT
  -> PUBLISH events:user:<member id>   (one per other member, Redis)

API process A ── SUBSCRIBE events:user:<ids connected to A> ──> WebSocket(s)
API process B ── SUBSCRIBE events:user:<ids connected to B> ──> WebSocket(s)
```

- Messages are written through REST only. The WebSocket carries events from the server
  to the client, so there is one write path, and a retry is an ordinary HTTP retry.
- Each user has a Redis channel. A process subscribes to the channels of the users
  connected to it (`ConnectionHub`), so it does not matter which process holds a
  socket, and a user with two tabs gets the event on both.
- The message is committed before anything is published. The event carries the whole
  message, so the web app adds it to the open chat and updates the conversation list
  and unread counts in place, without asking the API again. Still, a client that was
  offline, or a Redis hiccup, loses nothing: on every (re)connect (`ready`) the app
  reads conversations and messages again, and the next fetch returns the message.
- Recipients are worked out when the message is sent, so a player who left the game
  gets nothing more.

### Protocol

1. The client connects and sends `{"type": "auth", "token": "<access token>"}` within
   5 seconds. The token is not in the URL, where it would end up in access logs.
2. The server answers `{"type": "ready"}`, or closes with code `4401`.
3. The server sends events:

```json
{
  "type": "message",
  "conversation_id": 31,
  "conversation_type": "GAME",
  "game_id": 12,
  "message": {
    "id": 870,
    "sender": { "id": 5, "nickname": "たろう", "avatar_url": null },
    "body": "ビブス持っていきます",
    "created_at": "2026-12-20T09:41:07+00:00",
    "sender_blocked": false
  }
}
```

The client may send the text frame `ping`; the server answers `pong`.

## Web app

The メッセージ tab (`/messages`) splits conversations into 試合チャット and 友達DM, with
an unread count on each. A game's chat opens at `/games/:id/chat`; seated players
switch between it and the game page with the 情報 / チャット tabs at the top. A DM opens
at `/messages/:id`, and when the other person is a junior high or high school student
the screen says so above the messages. When sending is closed (the game has ended, or
the two are no longer friends) the input is replaced by a short note. A chat opens on the newest 50 messages; 以前のメッセージを表示 at the top loads
the 50 before them (`before=<first id>`) and keeps the screen where it was. Opening a
chat with a new message from someone else marks it read.
