import pytest

from app.security import (
    FieldCipher,
    SlidingWindowLimiter,
    create_session_token,
    csrf_matches,
    decode_session_token,
    hash_password,
    last4,
    mask_secret,
    validate_password_strength,
    verify_password,
)
from app.services.student import mask_email


def test_password_hash_roundtrip():
    digest = hash_password("CorrectHorseBattery9")
    assert digest.startswith("$argon2")
    assert verify_password("CorrectHorseBattery9", digest) is True
    assert verify_password("wrong", digest) is False


def test_password_strength_rules():
    assert validate_password_strength("short1A") != []
    assert validate_password_strength("LongEnough123") == []


def test_field_cipher_roundtrip_and_tamper_detection():
    cipher = FieldCipher("MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=")
    token = cipher.encrypt("22070126123")
    assert token and token != "22070126123"
    assert cipher.decrypt(token) == "22070126123"
    with pytest.raises(ValueError):
        cipher.decrypt(token[:-4] + "AAAA")


def test_masking_never_reveals_prefix():
    assert mask_secret("1234567890") == "••••••7890"
    assert last4("1234567890") == "7890"
    assert mask_email("student@example.com").startswith("st")
    assert "student" not in mask_email("student@example.com")


def test_session_token_roundtrip_and_rejection():
    token = create_session_token("user-1", 3)
    payload = decode_session_token(token)
    assert payload["sub"] == "user-1"
    assert payload["sv"] == 3
    assert decode_session_token(token + "x") is None


def test_csrf_comparison():
    assert csrf_matches("abc", "abc") is True
    assert csrf_matches("abc", "abd") is False
    assert csrf_matches(None, "abc") is False


def test_rate_limiter_blocks_after_limit():
    limiter = SlidingWindowLimiter(enabled=True)
    for _ in range(3):
        assert limiter.check("k", 3).allowed is True
    decision = limiter.check("k", 3)
    assert decision.allowed is False
    assert decision.retry_after >= 1
