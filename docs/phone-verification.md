# Phone verification, and why 退会 does not clear no-shows

A player who skipped three games could delete the account and sign up again with a
clean record. To stop that, an account must be tied to a phone number before its first
game, and the record follows the number, not the account.

Every account verifies a phone by SMS once before joining or hosting, however it
signed up (LINE, Google, or an older email + password account).

LINE used to stand in for a phone (LINE only registers people with one). It cannot:
the LINE id says nothing about *which* phone, so one person could make a Google account
with their phone and a LINE account with the same phone, and move to the clean one when
the first collected no-shows. Migration 0023 clears the verification of LINE accounts
that never verified a phone; they are asked on their next sign-in. The LINE id is still
kept as a key, so deleting a LINE account and signing up again with it brings the
record back even before the phone is verified.

The app asks right after sign-in, on a screen of its own (`/verify-phone`, before
the welcome steps for a new account). That screen has no way to put it off. Someone who
leaves it anyway (the browser's back, another link) is asked once more on the first join
or host. That second ask is a sheet over the game
screen, so a game being made is not lost and the join or host goes on once verified. The code is
accepted for 3 minutes in the app, with a countdown; a new one can be asked for after 30
seconds, or once it has run out. The code is typed into six cells and checked as soon
as the sixth digit is in (typed, pasted, or filled in from the SMS); there is no button. Firebase's error code is shown with the message (for
example `auth/too-many-requests`), so a report from a user says which step failed.

Browsing, profiles, friends and chat need nothing. The gate is on exactly the three
actions a no-show can follow from: applying (`POST /games/{id}/participations`),
hosting (`POST /games`) and saying yes to a friend's application (`.../me/confirm`).
Before that, they answer `403 Phone verification required`; the app opens the
verification sheet first, so users normally never see the error.

## A second account with the same phone

When a new account verifies a phone that an existing account already has, it gets
`409` with `detail.code = PHONE_ON_ANOTHER_ACCOUNT` and the existing account's nickname
and picture, if all of these hold:

- the new account logs in only with LINE or Google (no password),
- it has nothing of its own yet: no games played or hosted, no friends, no messages,
- the existing account has no login of the same kind (one LINE and one Google each).

The app then offers 「このアカウントでログインする」. `POST /users/me/phone/merge` with
the same Firebase token moves the LINE/Google login to the existing account, retires
the empty new one (as 退会, nothing to leave), and returns a session for the existing
account. The app then goes home, or to the welcome steps (sports, then profile) when
that account has no sports yet; the same holds for any account whose phone screen would
end at home. One person, one account, one record.

The SMS code is the proof: it is the same proof the existing account gave. Because a
phone number can change hands, the existing account is told
(`LOGIN_METHOD_ADDED`, 「…ログインが追加されました。心当たりがない場合は…」) and can
unlink it in settings. Otherwise (an account in use, or a second LINE) the answer stays
`409 Phone number in use`.

## Flow

```
App                         Firebase Authentication           API
 | signInWithPhoneNumber -->  | invisible reCAPTCHA, SMS
 | <-- code typed by user     |
 | confirm(code) ------------> | ID token (phone_number claim)
 | POST /users/me/phone {id_token} -------------------------->  | check signature, aud, iss,
 |                                                              | sign-in < 10 min ago,
 |                                                              | provider = phone, +81 mobile / +1
 |                                                              | HMAC(number) -> account_keys
 | <------------------------------------------------ MyProfile (identity_verified: true)
 | deleteUser() -------------> | the number is not kept at Firebase either
```

- **Why Firebase.** The AWS account is on the free plan, where AWS End User Messaging
  is a paid-plan service, and SNS SMS stays in a sandbox that only reaches 10
  pre-registered numbers (USD 1 a month). Firebase (Identity Platform) sends to any
  number: USD 0.03 per SMS to Japan (US is listed separately on the pricing page), first
  10 a day free. It also runs the reCAPTCHA
  that keeps bots from using the form to send SMS on our bill (SMS pumping).
- **No Admin SDK.** The token is a JWT signed by Google; the API checks it with Google's
  published keys (cached as long as their `Cache-Control` says) and PyJWT. One HTTPS
  GET every few hours instead of a service-account key to store and rotate.
- **Fresh sign-in only.** A token whose sign-in is older than 10 minutes is refused, so
  a token that leaked from a browser cannot be used to claim the number later.
- **Rate limit.** 5 attempts per account per hour on our side; Firebase limits SMS per
  number and per IP on its side.

## What is stored

`account_keys(user_id, kind, key_hash)` with `kind` `PHONE` or `LINE` and
`key_hash = HMAC-SHA256(ACCOUNT_KEY_SECRET, "<kind>:<value>")`.

- **Never the number.** Japanese mobile numbers fit in about 10^9 values, so a plain
  SHA-256 could be reversed by trying them all in minutes. Without the server-side key,
  an HMAC cannot. The app shows only whether the account is verified.
- **The secret must never change.** A new key makes every kept hash unrecognisable and
  every record resettable. Terraform creates it once (`random_password.account_key`,
  SSM `/sportmate/<env>/ACCOUNT_KEY_SECRET`) and keeps it in state.
- **The row outlives the account.** 退会 wipes the email, profile and LINE/Google links
  ([auth.md](auth.md)) but leaves `account_keys`, like it leaves past games. A LINE
  account linked before this existed gets its key written at deletion.
- **One active account per number.** The hash is not unique (a deleted account and its
  successor share it), so the check "no other account that is not deleted has it" runs
  under a transaction-scoped advisory lock on the hash: two accounts verifying the same
  number at once cannot both pass. `409 Phone number in use`.
- **No swapping numbers.** An account that verified one number cannot verify another
  (`409 Another phone number is already verified`). Otherwise: verify a fresh SIM, then
  delete, and the old record would no longer be linked.

## How the record follows

Nothing is copied. Attendance is counted from `participations`, and the queries count
the rows of every account that shares a key with the user:

```sql
-- same_person(:user): the user, plus every account (deleted ones too) with a shared key
SELECT theirs.user_id FROM account_keys mine
JOIN account_keys theirs ON theirs.kind = mine.kind AND theirs.key_hash = mine.key_hash
WHERE mine.user_id = :user
UNION SELECT :user
```

Used for the profile's attendance record (attended / no-show / late cancellations), and
for the two allowances that reset over 90 days: vouched-for check-ins and late
cancellations waived because of a blocked player. So "100 no-shows, 退会, sign up again
with the same number" shows 100 no-shows on the new profile the moment the number is
verified, and the allowances already used stay used. `test_phone_verification.py`
checks this for phone (twice in a row) and for LINE.

A fresh account that has not verified starts at 0, but it cannot join or host until it
verifies, and verifying is what brings the record back.

## Limits

- Someone with two phone numbers (or a LINE account and a different phone) can be two
  people. The cost of that is a second SIM, which is the point of using phones.
- Only Japanese mobile numbers (`+81 60/70/80/90`, leading 0 dropped) and US numbers
  (`+1`) are accepted: players in Okinawa, many of them Americans who keep a US number.
  The app has a country picker (日本 by default). Set the Firebase SMS region policy to
  allow only Japan and the United States as well, so the form cannot be used to send
  expensive SMS elsewhere.

## Setup

1. Firebase console: add Firebase to the Google Cloud project, Authentication → Sign-in
   method → Phone. Phone sign-in needs the Blaze (pay as you go) plan.
2. Authentication → Settings: add the CloudFront domain to **Authorized domains**, and
   set **SMS region policy** to allow only Japan and the United States.
3. Authentication → Sign-in method → Phone → *Phone numbers for testing*: add a demo
   number with a fixed code, for trying the flow without an SMS (and without charges).
4. Project settings → Your apps → Web app: copy `apiKey`, `authDomain`, `projectId` into
   `frontend/.env.local` as `VITE_FIREBASE_*`.
5. `firebase_project_id` in `infra/terraform/terraform.tfvars`, `terraform apply`
   (writes `FIREBASE_PROJECT_ID` and `ACCOUNT_KEY_SECRET` to SSM), then
   `infra/scripts/deploy.sh`.

With `FIREBASE_PROJECT_ID` unset (local development, CI), nobody is asked to verify and
`POST /users/me/phone` answers 404.
