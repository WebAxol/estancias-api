import uuid
from datetime import datetime, timedelta, timezone

import jwt

from src.domain.errors import InvalidSessionError, InvalidTokenError
from src.domain.models.session import IssuedSession, Session
from src.domain.ports.clock import Clock
from src.domain.ports.token_issuer import TokenIssuer

_ALGORITHM = "HS256"


class JwtTokenIssuer(TokenIssuer):
    """Signs HS256 JWTs. Claims: sub (employee id), role, jti (token id), iat, exp."""

    def __init__(self, secret: str, ttl: timedelta, clock: Clock) -> None:
        if not secret:
            raise ValueError("secret must not be empty")
        if ttl <= timedelta(0):
            raise ValueError("ttl must be positive")
        self._secret = secret
        self._ttl = ttl
        self._clock = clock

    def issue(self, employee_id: int, role_id: int) -> IssuedSession:
        issued_at = self._clock.now()
        session = Session(
            employee_id=employee_id,
            role_id=role_id,
            token_id=uuid.uuid4().hex,
            issued_at=issued_at,
            expires_at=issued_at + self._ttl,
        )
        claims = {
            "sub": str(employee_id),
            "role": role_id,
            "jti": session.token_id,
            "iat": int(session.issued_at.timestamp()),
            "exp": int(session.expires_at.timestamp()),
        }
        token = jwt.encode(claims, self._secret, algorithm=_ALGORITHM)
        return IssuedSession(session=session, access_token=token)

    def verify(self, access_token: str) -> Session:
        try:
            # Expiry is checked below against the injected clock, not the wall clock.
            claims = jwt.decode(
                access_token,
                self._secret,
                algorithms=[_ALGORITHM],
                options={"verify_exp": False, "verify_iat": False},
            )
            session = Session(
                employee_id=int(claims["sub"]),
                role_id=int(claims["role"]),
                token_id=str(claims["jti"]),
                issued_at=datetime.fromtimestamp(claims["iat"], tz=timezone.utc),
                expires_at=datetime.fromtimestamp(claims["exp"], tz=timezone.utc),
            )
        except (jwt.PyJWTError, KeyError, TypeError, ValueError, InvalidSessionError):
            raise InvalidTokenError("invalid token") from None
        if session.is_expired(self._clock.now()):
            raise InvalidTokenError("token expired")
        return session
