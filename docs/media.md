# Profile pictures

Players can set a profile picture (avatar) and add up to six photos to their
self-introduction, and hosts can give their game a cover photo
([games.md](games.md#cover-photo)). All of them go through one pipeline.

![Editing the profile](img/profile-photos-edit.png)

## Flow

```
browser ──multipart──▶ API ──check, resize, WebP──▶ S3 media/ ◀── CloudFront /media/*
  (shrinks >1.5 MB                                      (private,       (same origin as
   to 2048px JPEG)                                       OAC only)       the app)
```

1. The browser checks the type (JPEG, PNG, WebP) and shrinks a large phone photo to
   2048px before sending it, so an upload over mobile data takes a moment, not minutes.
2. `BodySizeLimitMiddleware` (`app/api/middleware.py`, pure ASGI, in front of FastAPI)
   refuses a multipart body over 10 MB (+16 KB for the multipart framing) with `413`:
   from its `Content-Length` before a byte is read, or, for a chunked body without one,
   as soon as the bytes received pass the limit. It has to sit in front: FastAPI reads
   and parses the whole form (spooling the file to disk) before it resolves a route's
   dependencies, so a check there would come after an anonymous client had already
   streamed everything. Other bodies (JSON) are capped at 1 MB the same way. Next,
   `UploadAuthMiddleware` answers `401` to a multipart request without a valid access
   token (signature and expiry only, no database), also before the body is read, so an
   anonymous client cannot make the server receive even a 10 MB file. The route then
   loads the user (turning away deleted accounts) and counts the upload against a
   limit of 20 per user per hour (Redis).
3. `app/domain/images.py` decodes the file with Pillow and encodes it again as WebP:
   - avatar: cropped to a 400px square; photo: fitted inside 1600px; game cover:
     fitted inside 1280px;
   - the EXIF rotation is applied to the pixels, then **all metadata is dropped**, so a
     photo taken at home doesn't publish its GPS position;
   - the decoding runs in a worker thread so the event loop keeps serving others.
4. The result is written under a new random key (`avatars/{user}/{uuid}.webp`) and
   the URL saved in the database. The old picture is deleted after the commit.

## Safeguards

| Risk | What stops it |
| --- | --- |
| A file that isn't an image (HTML, SVG with script, an executable named .jpg) | Only what Pillow decodes as JPEG/PNG/WebP is accepted, and it is re-encoded, so no uploaded bytes are ever served. SVG and GIF are refused. |
| Decompression bomb (a small file that decodes to a huge canvas) | Refused above 25 megapixels, checked from the header before the pixels are decoded. 25 MP is about 75 MB decoded, a few hundred MB while resizing: as much as one upload should take on the 2 GB app server. The app shrinks photos over 1.5 MB to 2048px first, so a 48 MP phone photo is not refused. |
| Huge uploads | 10 MB, refused before the body is read (`Content-Length`) or while it streams (chunked), signed in or not; an upload without a valid token is refused with `401` before the body is read too; the file read stops at 10 MB too. |
| Many uploads | 20 an hour per user; at most 6 photos, counted under a row lock so two uploads at once can't both take the last place. |
| Location leaks | Metadata is not written to the WebP. |
| Pointing the avatar at any URL (tracking pixel, `javascript:`) | `PATCH /users/me` no longer sets `avatar_url`; only an upload does. The Google picture copied at sign-up stays until replaced. |
| Stale caches | Objects are never overwritten, so CloudFront and browsers cache them for a year (`immutable`). |

## Storage

`MediaStorage` (`app/services/media_storage.py`) has two implementations, picked by
`MEDIA_STORAGE`:

- `local` (default): files under `MEDIA_DIR`, served by the API at `/media`. Docker
  Compose, `npm run dev` (Vite proxies `/media`) and the tests use this.
- `s3`: the media bucket. Keys get a `media/` prefix because CloudFront passes the
  path through: `/media/avatars/1/x.webp` reads the object `media/avatars/1/x.webp`.
  Credentials come from the EC2 instance role; the role may only put and delete
  objects under `media/`.

## Infrastructure (`infra/terraform/media.tf`)

- A private bucket with public access blocked; its policy lets only this
  CloudFront distribution read `media/*` (Origin Access Control, like the web bucket).
- A `/media/*` cache behavior with the managed CachingOptimized policy.
- An S3 gateway VPC endpoint, so the app server reaches S3 without leaving AWS (free).
- `MEDIA_STORAGE=s3` and `MEDIA_BUCKET` in SSM Parameter Store.

Cost on the free plan: a picture is 20–150 KB, so a thousand players with a full
profile come to well under 1 GB of S3 (a few cents a month); transfer goes through
CloudFront's free tier.

## Account deletion

退会 keeps the user row (anonymised), so the photo rows can't go by cascade.
`AccountService.delete` clears the avatar and the photo rows in the same commit as
the rest of the anonymising, then deletes the stored objects.

## Not done yet

- Moderation (reporting an inappropriate picture). The block feature hides a player's
  profile, pictures included.
- If the API dies between writing an object and committing the row, the object is
  orphaned. Cheap to keep; a sweep of keys with no row could clean them up.
