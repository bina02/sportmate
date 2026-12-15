import pytest
from botocore.stub import Stubber

from app.services.media_storage import CACHE_CONTROL, LocalMediaStorage, S3MediaStorage


async def test_s3_keys_sit_under_the_path_cloudfront_serves():
    storage = S3MediaStorage("media-bucket", "ap-southeast-2")
    with Stubber(storage._s3) as s3:
        s3.add_response(
            "put_object",
            {},
            {
                "Bucket": "media-bucket",
                "Key": "media/avatars/1/a.webp",
                "Body": b"webp",
                "ContentType": "image/webp",
                "CacheControl": CACHE_CONTROL,
            },
        )
        s3.add_response(
            "delete_object", {}, {"Bucket": "media-bucket", "Key": "media/avatars/1/a.webp"}
        )
        await storage.put("avatars/1/a.webp", b"webp")
        await storage.delete("avatars/1/a.webp")
        s3.assert_no_pending_responses()


async def test_local_storage_stays_in_its_folder(tmp_path):
    storage = LocalMediaStorage(tmp_path)
    await storage.put("photos/1/a.webp", b"webp")
    assert (tmp_path / "photos/1/a.webp").read_bytes() == b"webp"
    await storage.delete("photos/1/a.webp")
    await storage.delete("photos/1/a.webp")  # already gone: no error
    with pytest.raises(ValueError):
        await storage.put("../escape.webp", b"x")
