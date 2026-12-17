# Authentication and profiles

## Endpoints

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| POST | `/api/v1/auth/login` | – | Email + password → access token (only accounts made before sign-up became LINE/Google only) |
| GET | `/api/v1/auth/oauth/providers` | – | LINE/Google providers configured on this server |
| POST | `/api/v1/auth/oauth/{provider}/start` | – | Authorize URL + signed flow token (`purpose`: `login` or `link`) |
| POST | `/api/v1/auth/oauth/{provider}/callback` | – | Code from the provider → signed in, or a sign-up token for a new account |
| POST | `/api/v1/auth/oauth/signup` | – | Sign-up token + nickname, birth date, area → new account, signed in |
| GET | `/api/v1/auth/identities` | Bearer | Password set? Which LINE/Google accounts are linked |
| POST | `/api/v1/auth/oauth/{provider}/link` | Bearer | Link a LINE/Google account to the signed-in user |
| DELETE | `/api/v1/auth/identities/{provider}` | Bearer | Unlink (refused if it is the only way to log in). Unlinking LINE clears the verification unless a phone is verified ([phone-verification.md](phone-verification.md#what-is-stored)) |
| GET | `/api/v1/users/me` | Bearer | Own profile, including email and birth date |
| PATCH | `/api/v1/users/me` | Bearer | Partial update of nickname, bio, home area |
| DELETE | `/api/v1/users/me` | Bearer | Delete the account (退会); body `{"password"}`, null for LINE/Google-only accounts |
| POST | `/api/v1/users/me/phone` | Bearer | Firebase ID token from an SMS sign-in → phone verified ([phone-verification.md](phone-verification.md)) |
| POST / DELETE | `/api/v1/users/me/avatar` | Bearer | Upload or remove the profile picture ([media.md](media.md)) |
| POST | `/api/v1/users/me/photos` | Bearer | Add a photo to the self-introduction (up to 6) |
| DELETE | `/api/v1/users/me/photos/{id}` | Bearer | Remove one of those photos |
| PUT | `/api/v1/users/me/sports` | Bearer | Replace the list of sports and skill levels |
| GET | `/api/v1/users/{id}` | Bearer | Another player's public profile (no email, no birth date) |
| GET | `/api/v1/sports` | – | Sport master, for pickers |
| GET | `/api/v1/areas` | – | The 41 Okinawa municipalities accepted as a home area |

In Swagger (`/docs`), log in (locally, with a demo account from `scripts.demo_data`),
copy `access_token`, and paste it into **Authorize**.

## Design decisions

**Sign-up is LINE or Google only.** Hardly anyone signs up for a new app with an email
and a password any more, and one less form means one less place for weak or reused
passwords, unverified addresses and a password-reset flow that would have to be built.
LINE also covers the phone check for free ([phone-verification.md](phone-verification.md)).
`POST /auth/signup` is gone. Accounts made by email before that keep working:
`POST /auth/login` stays, and the login screen hides its form behind
「メールアドレスでログイン（以前に登録した方）」. Those users can link LINE or Google under
Profile → ログイン方法 and log in that way from then on. Tests and the local demo data
still make email + password accounts, directly through `AuthService`, so they don't
need a LINE/Google round trip for every player. Sign in with Apple is planned for the
App Store release.

**Stateless JWT access tokens (HS256).** The API reads only the user id from the
token (`sub`), so any instance can verify a request without a session store. The
algorithm is pinned on decode, so a token cannot pick `none` or another algorithm.
Each request still loads the user row, so a deleted account stops working before its
token expires. The app refuses to start outside local/test with the placeholder secret
or one shorter than 32 characters.

**Argon2id password hashes** (via `pwdlib`). Memory-hard, so guessing against a leaked
table is expensive on GPUs. Passwords need 8–128 characters and no composition rules,
following NIST SP 800-63B.

**Hashing off the event loop.** Argon2 costs tens of milliseconds of CPU and memory per
hash. Login, account deletion (password check) and making a password account run it in
a worker thread (`asyncio.to_thread`), so a burst of logins does not stall every other
request of the process.

**No account enumeration.** A wrong password and an unknown email return the same 401
body, and an unknown email is still checked against a dummy hash so both take the same
time.

**Login rate limit.** `POST /auth/login` counts attempts in Redis per client IP
(every attempt, 30 per 15 minutes, `LOGIN_LIMIT_PER_IP`) and per email (failed
attempts only, 10 per 15 minutes, `LOGIN_LIMIT_PER_EMAIL`, keyed by a SHA-256 of the
lowercased address); over either it answers `429` with `Retry-After`, before the
password is checked. Only failures count per email so the owner's own sign-ins never
use it up; concurrent guesses can overshoot it by a few, which is fine for a limit. The client IP is the last `X-Forwarded-For` entry, the one CloudFront
appends (`FORWARDED_PROXY_HOPS=1` in production, `app/api/deps.py:client_ip`): uvicorn's
`--proxy-headers` takes the first entry, which the client can set to anything. Someone
can lock an email out for 15 minutes by guessing at it; the owner can still log in with
LINE/Google if linked.

**Emails are lowercased** before storage and lookup, so login is case-insensitive.

**Profile writes split by meaning.** Profile fields are a `PATCH` (only sent fields
change; `null` clears an optional field). Sports are a `PUT` of the whole list, which
matches the screen (a picker of all sports) and avoids one endpoint per add/remove.
Existing rows are updated in place, not deleted and reinserted.

**Age group is derived, never entered or stored.** `age_group` (中学生 / 高校生 / 成人)
is computed from the birth date on every read, by the Japanese school year: children
born April 2 – April 1 share a grade, and the year starts on April 1. Age 12–14 on that
April 1 is junior high, 15–17 high school, older is adult (Japan's age of majority is
18, and a high-school senior who turns 18 stays 高校生 until March). Nothing needs
updating each year: the badge moves up on April 1 by itself. Asking users to pick
"junior high / high school" duplicated the birth date and could go stale or be wrong
on purpose. See `app/domain/school.py`.

**Home area is a fixed list.** Matching compares a player's area with `venues.area`,
so free text ("那覇", "那覇市", "Naha") would break it. The list lives in
`app/domain/areas.py` and is served by `/areas` so the web app does not duplicate it.

**Public vs. private profile.** Other players see nickname, area, age group and
sports. Email and birth date are only in `/users/me`. Profiles are visible to signed-in
users only. Sign-up is limited to ages 13 and up.

## Deleting an account (退会)

`DELETE /users/me` runs in one transaction, so it happens completely or not at all:

1. **Re-confirm.** An account with a password must send it again (403 if wrong). A
   LINE/Google-only account has no password; the app asks the user to type 「退会する」.
2. **Leave upcoming games.** The user's row is locked first (the same lock every
   application takes, so nobody can add them to a game meanwhile), then each upcoming
   game in id order: seat lock, then the participation row, as in a normal cancel.
   Seats freed go to the waitlist through `SeatHandover`. No late cancellation is
   recorded: there is no account left to judge.
3. **Hosted games are called off.** Status `CANCELLED`, reason `HOST_WITHDREW`, and a
   `GAME_CANCELLED` notification to everyone who was in or waiting.
4. **Anonymise, don't delete.** Games, results, host transfers and chat messages point
   at the user, and other players' history should not change under them. So the row
   stays with `deleted_at` set and nickname 退会したユーザー; email, password, birth date,
   photo, bio, area and sports are wiped. Friendships, the blocks the user made,
   LINE/Google links, push devices, the inbox and read markers are deleted. Blocks
   others made on the user stay, so they hold against a new account of the same person
   ([social.md](social.md#a-block-follows-the-person-to-a-new-account)).
5. **Gone everywhere at once.** `UserRepository.get` treats a deleted row as missing,
   so the token, the WebSocket, profiles, search, friend requests and DMs all stop
   working without checks scattered around the code.

The email and the LINE/Google accounts are free again afterwards, so the same person
can sign up as a new account. Under Japan's APPI, personal data no longer needed for its
purpose should be erased without delay (Art. 22); what is kept (messages, game records)
is no longer tied to an identifiable person.

## Sign up and log in with LINE or Google

Instagram is not offered: Meta shut down the Instagram Basic Display API in December
2024, and Instagram Login now works only for business and creator accounts.

```mermaid
sequenceDiagram
    participant B as Browser (web app)
    participant A as API
    participant P as LINE / Google
    B->>A: POST /oauth/line/start
    A-->>B: authorize_url, flow_token (state, nonce, PKCE verifier; signed, 10 min)
    Note over B: flow_token, state → localStorage
    B->>P: authorize_url (state, nonce, code_challenge)
    P-->>B: /auth/callback/line?code&state
    B->>A: POST /oauth/line/callback {code, state, flow_token}
    A->>P: token endpoint (code, verifier, client secret)
    P-->>A: ID token
    A-->>B: signed_in + access token, or signup_required + signup_token (30 min)
    B->>A: POST /oauth/signup {signup_token, nickname, birth_date, …}
```

**Authorization code flow with PKCE, exchanged by the API.** The client secret stays
on the server. PKCE (S256) means a stolen `code` is useless without the verifier.

**No server-side state for the flow.** `state`, `nonce` and the PKCE verifier travel
in a short-lived JWT signed with the app secret, which the web app keeps in
`localStorage` together with the `state` of the authorize URL. It is not
`sessionStorage`, because on iPhone LINE hands the sign-in to the LINE app, which
sends the browser back in a new tab where the first tab's `sessionStorage` is gone.
The callback page only uses a saved flow whose `state` equals the one in the URL, and
the API checks that `state` against the signed token, so a callback link planted by an
attacker (login CSRF) fails in the victim's browser. A saved flow is removed when it is
used and ignored after 10 minutes, like the token.

**When the callback lands in another browser.** On iPhone the LINE app returns the
user to the browser it chooses (Safari), even when the sign-in started in the
home-screen app, in LINE's own browser or in Chrome, whose saved flow Safari cannot
read. LINE's documentation says to treat a missing or mismatched `state` as a failed
auto login, not to finish it. The callback page then offers to start the sign-in again
in that browser; the LINE app sends the new sign-in back to the same browser, which now
holds the flow. If a retry from that browser also comes back without its flow (private
browsing, where LINE's auto login fails), the next retry adds `disable_auto_login=true`,
as LINE recommends, so the user logs in on LINE's web page instead of looping. Any API instance can finish the
flow, with no Redis entry or sticky session. The flow token's `type`, provider and purpose are checked, so a token for
"log in with Google" cannot finish "link LINE".

**ID token checks.** Issuer, audience (our client id), expiry and the `nonce` from the
flow token are always checked. LINE web-login tokens are HS256 with the channel secret
and their signature is verified. Google's token arrives directly from its token
endpoint over TLS, which OpenID Connect Core 3.1.3.7 allows in place of the RS256
signature check (no JWKS fetch needed).

**Accounts are matched by the provider's `sub`, never by email.** A table
`user_identities (provider, subject)` with two unique constraints: one external account
belongs to one user, and a user links at most one account per provider. Emails change
and can be reused; `sub` does not.

**Same email as an existing account: no automatic merge.** Email sign-up (as it was
before it was removed) did not verify addresses, so an existing account with
`taro@gmail.com` may have been made by someone else, waiting for the real owner to sign in with Google and be merged in
(pre-account takeover). The callback answers 409 `email_in_use` and the app asks the
user to log in with the password (the folded email login) and link Google under Profile → ログイン方法, which
proves control of both.

**New users fill in a short profile.** The provider proves identity but not age, so a
new LINE/Google user gets a 30-minute sign-up token and a form for nickname (prefilled
with the provider's name), birth date (13+ check) and area. Then the profile
screen prompts for sports. The provider's picture becomes
the avatar.

**Which email the account gets.** Google's email is used when `email_verified` is
true. LINE does not say whether an email was verified (and sharing one needs a
separate permission review), so the app does not ask LINE for it and a LINE account is
created without an email (the column is nullable; PostgreSQL treats NULLs as distinct under the
unique constraint). Accounts made this way have no password and cannot log in by
password; unlinking the last login method is refused.

**One LINE account verifies one account.** A LINE account stands in for a phone
check, so it is tied to the account it verified, even after being unlinked, until that
account is deleted. Linking it to (or signing up with it as) another account answers
409 `line_in_use` ([phone-verification.md](phone-verification.md#what-is-stored)).

**Configuration.** A provider is offered only when both its id and secret are set
(`GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET`, `LINE_CHANNEL_ID`/`LINE_CHANNEL_SECRET`).
Providers send the browser to `{WEB_BASE_URL}/auth/callback/{provider}`, which must be
registered in each console.

### Console setup

Callback URLs (register both the local and the deployed one):

- `http://localhost:5173/auth/callback/google`, `https://<web host>/auth/callback/google`
- `http://localhost:5173/auth/callback/line`, `https://<web host>/auth/callback/line`

**Google** (Google Cloud console → APIs & Services): configure the OAuth consent
screen (External, scopes `openid`, `email`, `profile` only, which need no review), add
test users while it is in Testing, then Credentials → Create OAuth client ID → Web
application with the redirect URIs above. Google may refuse a redirect host it treats
as a shared domain; a custom domain avoids that.

**LINE** (LINE Developers console): create a provider, then a LINE Login channel
(app type: Web app). Put the callback URLs in the LINE Login tab, one per line. The
Channel ID and Channel secret are on Basic settings. Switch the channel from
Developing to Published before people other than its admins/testers can sign in.

**Secrets** go in `.env` locally and in SSM on the server, never in the repo or chat:

```bash
aws ssm put-parameter --region ap-southeast-2 --type SecureString \
  --name /sportmate/prod/GOOGLE_CLIENT_SECRET --value '…'
# likewise GOOGLE_CLIENT_ID, LINE_CHANNEL_ID, LINE_CHANNEL_SECRET (SecureString)
# and WEB_BASE_URL=https://<web host> (String); then redeploy.
```

## Web app

The token is kept in `localStorage` so a reload keeps the user signed in, and the API
client adds it as `Authorization: Bearer …`. Any 401 on an authenticated request signs
the user out. `RequireAuth` sends signed-out visitors to the login page and back to
where they were afterwards.

Signed-out visitors start on the login screen, on the website and in the app installed
on the home screen alike. A shared game link (`/games/{id}`) and the game search still
open without an account, so an invitation can be read before signing up.

Trade-off: a script injected into the page (XSS) could read `localStorage`.

## Next steps

- Refresh tokens in an httpOnly, SameSite cookie with a short-lived in-memory access
  token, and server-side revocation (logout everywhere).
- Once the older email accounts have linked LINE/Google (or a deadline passes),
  remove `/auth/login` and the password column.
- Sign in with Apple when the app ships to the App Store (required there when other
  social logins are offered).
