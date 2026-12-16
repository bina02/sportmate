# Phone verification, and why 退会 does not clear no-shows

A player who skipped three games could delete the account and sign up again with a
clean record. To stop that, an account must be tied to a phone number before its first
game, and the record follows the number, not the account.

| Signed up with | Before joining or hosting |
| --- | --- |
| LINE | Nothing. LINE only registers people with a phone number, so the LINE account stands in |
| Google, or an older email + password account | One SMS code, once |

The app asks right after a Google or email sign-in (a sheet over the first screen after
sign-in), and once more on the first join or host if the user closed it. The code is
accepted for 3 minutes in the app, with a countdown; a new one can be asked for after 30
seconds, or once it has run out. Firebase's error code is shown with the message (for
example `auth/too-many-requests`), so a report from a user says which step failed.

Browsing, profiles, friends and chat need nothing. The gate is on exactly the three
actions a no-show can follow from: applying (`POST /games/{id}/participations`),
hosting (`POST /games`) and saying yes to a friend's application (`.../me/confirm`).
Before that, they answer `403 Phone verification required`; the app opens the
verification sheet first, so users normally never see the error.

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
- **One active account per LINE account, too.** Linking LINE (or signing up with it)
  is refused with `409 line_in_use` while another account that is not deleted holds its
  key, checked under the same advisory lock. Unlinking LINE leaves the key with the
  account, so the LINE account stays tied to it until it is deleted: otherwise one LINE
  account could verify a series of fresh accounts (link, unlink, link to the next). The
  account itself may link it again. Unlinking clears the account's verification unless
  it has verified a phone. An account keeps its first LINE key; a different LINE account
  linked later is a way to log in but does not verify it.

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
