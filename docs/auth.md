# Authentication and profiles

## Endpoints

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| POST | `/api/v1/auth/signup` | – | Create an account; returns a token so the user is signed in right away |
| POST | `/api/v1/auth/login` | – | Email + password → access token |
| GET | `/api/v1/users/me` | Bearer | Own profile, including email and birth date |
| PATCH | `/api/v1/users/me` | Bearer | Partial update of nickname, bio, avatar, home area, student type |
| PUT | `/api/v1/users/me/sports` | Bearer | Replace the list of sports and skill levels |
| GET | `/api/v1/users/{id}` | Bearer | Another player's public profile (no email, no birth date) |
| GET | `/api/v1/sports` | – | Sport master, for pickers |
| GET | `/api/v1/areas` | – | The 41 Okinawa municipalities accepted as a home area |

In Swagger (`/docs`), sign up or log in, copy `access_token`, and paste it into
**Authorize**.

## Design decisions

**Stateless JWT access tokens (HS256).** The API reads only the user id from the
token (`sub`), so any instance can verify a request without a session store. The
algorithm is pinned on decode, so a token cannot pick `none` or another algorithm.
Each request still loads the user row, so a deleted account stops working before its
token expires. The app refuses to start outside local/test with the placeholder secret
or one shorter than 32 characters.

**Argon2id password hashes** (via `pwdlib`). Memory-hard, so guessing against a leaked
table is expensive on GPUs. Passwords need 8–128 characters and no composition rules,
following NIST SP 800-63B.

**No account enumeration.** A wrong password and an unknown email return the same 401
body, and an unknown email is still checked against a dummy hash so both take the same
time.

**The unique constraint decides duplicate emails.** Signup does not check "does this
email exist?" first: two concurrent signups would both pass that check. It inserts and
turns the `IntegrityError` into 409. Emails are lowercased before storage and lookup.

**Profile writes split by meaning.** Profile fields are a `PATCH` (only sent fields
change; `null` clears an optional field). Sports are a `PUT` of the whole list, which
matches the screen (a picker of all sports) and avoids one endpoint per add/remove.
Existing rows are updated in place, not deleted and reinserted.

**Home area is a fixed list.** Matching compares a player's area with `venues.area`,
so free text ("那覇", "那覇市", "Naha") would break it. The list lives in
`app/domain/areas.py` and is served by `/areas` so the web app does not duplicate it.

**Public vs. private profile.** Other players see nickname, area, student type and
sports. Email and birth date are only in `/users/me`. Profiles are visible to signed-in
users only. Sign-up is limited to ages 13 and up.

## Web app

The token is kept in `localStorage` so a reload keeps the user signed in, and the API
client adds it as `Authorization: Bearer …`. Any 401 on an authenticated request signs
the user out. `RequireAuth` sends signed-out visitors to the login page and back to
where they were afterwards.

Trade-off: a script injected into the page (XSS) could read `localStorage`.

## Next steps

- Refresh tokens in an httpOnly, SameSite cookie with a short-lived in-memory access
  token, and server-side revocation (logout everywhere).
- Rate limiting on `/auth/login` (Redis counter per IP and email).
- Email verification and password reset.
