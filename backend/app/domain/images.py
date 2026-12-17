"""Checking and shrinking uploaded pictures, before anything is stored.

Every upload is decoded and encoded again as WebP. That does three jobs at once:
- only real images get through, whatever the file name or Content-Type claims;
- photos from a phone (several MB, 4000px wide) become a few dozen KB;
- EXIF is dropped, so a photo taken at home doesn't publish its GPS position.
"""

import io
import warnings
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

# What browsers send from a file picker. iPhone Safari converts HEIC to JPEG itself.
ACCEPTED_FORMATS = frozenset({"JPEG", "PNG", "WEBP"})

# Bytes read from the request at most. A larger body is refused before decoding.
MAX_UPLOAD_BYTES = 10 * 1024 * 1024

# A small file can still claim a huge canvas (a "decompression bomb"); anything above
# this is refused before the pixels are allocated. 25 MP decodes to about 75 MB (RGB),
# a few hundred MB with the copies made while resizing: as much as the 2 GB app server
# (t4g.small, two API processes) should spend on one upload. The app shrinks photos
# over 1.5 MB to 2048px before sending, so a 48 MP phone photo arrives far smaller.
MAX_PIXELS = 25_000_000


class InvalidImageError(Exception):
    """The upload is not a picture this service accepts. The message is for the user."""


@dataclass(frozen=True)
class ImageSpec:
    """The size a stored picture is cut to."""

    # Square crop of this side (avatars) or, when False, fit inside this box.
    size: int
    square: bool
    quality: int = 80


AVATAR = ImageSpec(size=400, square=True, quality=82)
PROFILE_PHOTO = ImageSpec(size=1600, square=False, quality=80)
# Shown cropped to fill (square thumbnail, wide card and hero), never larger than a
# phone screen is wide at 3x: 1280px keeps a list of covers light on mobile data.
GAME_COVER = ImageSpec(size=1280, square=False, quality=80)


def process_image(data: bytes, spec: ImageSpec) -> bytes:
    """Decode, check, orient, resize and encode `data` as WebP.

    CPU-bound (tens of ms for a phone photo): call it off the event loop.
    """
    if len(data) > MAX_UPLOAD_BYTES:
        raise InvalidImageError("file is too large")
    try:
        with warnings.catch_warnings():
            # Pillow only warns between MAX_IMAGE_PIXELS and twice that; make it an error.
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            image = Image.open(io.BytesIO(data))
            if image.format not in ACCEPTED_FORMATS:
                raise InvalidImageError("use a JPEG, PNG or WebP image")
            width, height = image.size
            if width * height > MAX_PIXELS:
                raise InvalidImageError("image is too large")
            image.load()
    except (UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise InvalidImageError("not a readable image") from None
    except OSError:
        # Truncated or corrupt data.
        raise InvalidImageError("not a readable image") from None

    # Phones store "rotate 90°" in EXIF instead of rotating the pixels.
    image = ImageOps.exif_transpose(image)
    # An animated WebP or PNG keeps its first frame only.
    image = image.convert("RGBA" if _has_alpha(image) else "RGB")

    if spec.square:
        image = ImageOps.fit(image, (spec.size, spec.size), Image.Resampling.LANCZOS)
    else:
        image.thumbnail((spec.size, spec.size), Image.Resampling.LANCZOS)

    out = io.BytesIO()
    # No exif= argument: the output carries no metadata at all.
    image.save(out, "WEBP", quality=spec.quality, method=4)
    return out.getvalue()


def _has_alpha(image: Image.Image) -> bool:
    return image.mode in {"RGBA", "LA", "PA"} or (
        image.mode == "P" and "transparency" in image.info
    )
