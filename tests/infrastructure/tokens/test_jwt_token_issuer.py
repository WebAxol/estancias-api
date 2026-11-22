from datetime import timedelta

import jwt
import pytest

from src.domain.errors import InvalidTokenError
from src.infrastructure.tokens.jwt_token_issuer import JwtTokenIssuer
from tests.fakes import NOW, FakeClock

SECRET = "test-secret"


def make_issuer(clock=None, ttl=timedelta(hours=1), secret=SECRET):
    return JwtTokenIssuer(secret, ttl, clock or FakeClock())


def test_issue_then_verify_roundtrip():
    issuer = make_issuer()
    issued = issuer.issue(10, 2)
    session = issuer.verify(issued.access_token)
    assert session.employee_id == 10
    assert session.role_id == 2
    assert session.token_id == issued.session.token_id
    assert session.expires_at == NOW + timedelta(hours=1)


def test_each_token_has_unique_id():
    issuer = make_issuer()
    assert issuer.issue(1, 1).session.token_id != issuer.issue(1, 1).session.token_id


def test_rejects_expired_token_using_injected_clock():
    clock = FakeClock()
    issuer = make_issuer(clock)
    token = issuer.issue(1, 1).access_token
    clock._now = NOW + timedelta(hours=1)
    with pytest.raises(InvalidTokenError):
        issuer.verify(token)


def test_rejects_wrong_signature():
    token = make_issuer(secret="other").issue(1, 1).access_token
    with pytest.raises(InvalidTokenError):
        make_issuer().verify(token)


def test_rejects_garbage_and_missing_claims():
    issuer = make_issuer()
    with pytest.raises(InvalidTokenError):
        issuer.verify("not-a-jwt")
    incomplete = jwt.encode({"sub": "1"}, SECRET, algorithm="HS256")
    with pytest.raises(InvalidTokenError):
        issuer.verify(incomplete)


def test_rejects_alg_none():
    token = jwt.encode({"sub": "1"}, None, algorithm="none")
    with pytest.raises(InvalidTokenError):
        make_issuer().verify(token)


def test_constructor_validates_arguments():
    with pytest.raises(ValueError):
        make_issuer(secret="")
    with pytest.raises(ValueError):
        make_issuer(ttl=timedelta(0))
