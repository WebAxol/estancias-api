from datetime import timedelta

import jwt
import pytest

from src.domain.errors import InvalidTokenError
from src.domain.models.role_name import RoleName
from src.domain.models.token_claims import TokenClaims
from src.infrastructure.tokens.jwt_token_issuer import JwtTokenIssuer
from tests.fakes import NOW, FakeClock

SECRET = "test-secret"


def make_issuer(clock=None, ttl=timedelta(hours=1), secret=SECRET):
    return JwtTokenIssuer(secret, ttl, clock or FakeClock())


def claims(employee_id=1, role_id=1, role=RoleName.EMPLOYEE, subsidiary_id=1, permissions=()):
    return TokenClaims(employee_id, role_id, role, subsidiary_id, frozenset(permissions))


def full_payload(**overrides):
    data = {
        "sub": "1", "role": 1, "role_name": "Employee", "permissions": [],
        "jti": "j", "iat": int(NOW.timestamp()), "exp": int((NOW + timedelta(hours=1)).timestamp()),
    }
    data.update(overrides)
    return {k: v for k, v in data.items() if v is not None}


def test_issue_then_verify_roundtrip():
    issuer = make_issuer()
    issued = issuer.issue(
        claims(10, 2, RoleName.COORDINATOR, 7, {"read.attendance.local", "write.incident.local"})
    )
    session = issuer.verify(issued.access_token)
    assert session.employee_id == 10
    assert session.role_id == 2
    assert session.role_name is RoleName.COORDINATOR
    assert session.subsidiary_id == 7
    assert session.permissions == {"read.attendance.local", "write.incident.local"}
    assert session.token_id == issued.session.token_id
    assert session.expires_at == NOW + timedelta(hours=1)


def test_each_token_has_unique_id():
    issuer = make_issuer()
    assert issuer.issue(claims()).session.token_id != issuer.issue(claims()).session.token_id


def test_rejects_expired_token_using_injected_clock():
    clock = FakeClock()
    issuer = make_issuer(clock)
    token = issuer.issue(claims()).access_token
    clock._now = NOW + timedelta(hours=1)
    with pytest.raises(InvalidTokenError):
        issuer.verify(token)


def test_rejects_wrong_signature():
    token = make_issuer(secret="other").issue(claims()).access_token
    with pytest.raises(InvalidTokenError):
        make_issuer().verify(token)


def test_rejects_garbage_and_missing_claims():
    issuer = make_issuer()
    with pytest.raises(InvalidTokenError):
        issuer.verify("not-a-jwt")
    incomplete = jwt.encode({"sub": "1"}, SECRET, algorithm="HS256")
    with pytest.raises(InvalidTokenError):
        issuer.verify(incomplete)


def test_director_token_omits_subsidiary_claim():
    issuer = make_issuer()
    issued = issuer.issue(claims(4, 4, RoleName.DIRECTOR, None, {"read.report.global"}))
    payload = jwt.decode(issued.access_token, SECRET, algorithms=["HS256"], options={"verify_exp": False})
    assert "subsidiary" not in payload
    assert payload["role_name"] == "Director"
    assert payload["role"] == 4
    assert issuer.verify(issued.access_token).subsidiary_id is None


@pytest.mark.parametrize("missing", ["permissions", "role_name"])
def test_rejects_token_missing_claim(missing):
    token = jwt.encode(full_payload(**{missing: None}), SECRET, algorithm="HS256")
    with pytest.raises(InvalidTokenError):
        make_issuer().verify(token)


def test_accepts_complete_payload_and_rejects_bad_values():
    issuer = make_issuer()
    assert issuer.verify(jwt.encode(full_payload(), SECRET, algorithm="HS256")).permissions == frozenset()
    for bad in ({"role_name": "Root"}, {"permissions": "read.x"}, {"permissions": [1]}):
        token = jwt.encode(full_payload(**bad), SECRET, algorithm="HS256")
        with pytest.raises(InvalidTokenError):
            issuer.verify(token)


def test_rejects_alg_none():
    token = jwt.encode({"sub": "1"}, None, algorithm="none")
    with pytest.raises(InvalidTokenError):
        make_issuer().verify(token)


def test_constructor_validates_arguments():
    with pytest.raises(ValueError):
        make_issuer(secret="")
    with pytest.raises(ValueError):
        make_issuer(ttl=timedelta(0))
