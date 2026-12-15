from datetime import date

import pytest

from app.core.config import Settings
from app.core.security import (
    InvalidTokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.services.auth_service import age_on


def test_password_hash_round_trip():
    hashed = hash_password("correct-horse-battery")
    assert hashed.startswith("$argon2id$")
    assert hashed != hash_password("correct-horse-battery")  # salted
    assert verify_password("correct-horse-battery", hashed)
    assert not verify_password("wrong", hashed)
    assert not verify_password("anything", None)


def test_token_round_trip():
    token, _ = create_access_token(42)
    assert decode_access_token(token) == 42
    with pytest.raises(InvalidTokenError):
        decode_access_token(token + "x")


def test_default_secret_is_refused_outside_local():
    with pytest.raises(ValueError, match="JWT_SECRET"):
        Settings(app_env="production", jwt_secret="change-me")
    with pytest.raises(ValueError, match="JWT_SECRET"):
        Settings(app_env="production", jwt_secret="too-short")
    ok = Settings(app_env="production", jwt_secret="a" * 64, account_key_secret="b" * 64)
    assert ok.jwt_secret == "a" * 64


def test_default_account_key_secret_is_refused_outside_local():
    with pytest.raises(ValueError, match="ACCOUNT_KEY_SECRET"):
        Settings(app_env="production", jwt_secret="a" * 64)
    with pytest.raises(ValueError, match="ACCOUNT_KEY_SECRET"):
        Settings(app_env="production", jwt_secret="a" * 64, account_key_secret="short")


def test_age_counts_birthday():
    assert age_on(date(2010, 6, 15), date(2023, 6, 14)) == 12
    assert age_on(date(2010, 6, 15), date(2023, 6, 15)) == 13
