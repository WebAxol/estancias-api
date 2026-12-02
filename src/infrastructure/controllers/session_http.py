from typing import Any

from fastapi.responses import JSONResponse

from src.application.session.login.login_command import LoginCommand
from src.application.session.login.login_usecase import LoginUseCase
from src.application.session.logout.logout_command import LogoutCommand
from src.application.session.logout.logout_usecase import LogoutUseCase
from src.application.session.profile.profile_command import ProfileCommand
from src.application.session.profile.profile_usecase import ProfileUseCase
from src.application.session.authenticate.authenticate_usecase import AuthenticateUseCase
from src.domain.models.profile import Profile
from src.domain.models.subsidiary import Subsidiary
from src.domain.ports.token_issuer import TokenIssuer
from src.infrastructure.controllers.http_common import (
    authenticate,
    respond,
    success,
)


def _subsidiary_body(site: Subsidiary | None) -> dict[str, Any] | None:
    if site is None:
        return None
    return {
        "id": site.id,
        "name": site.name,
        "timezone": site.timezone,
        "latitude": site.latitude,
        "longitude": site.longitude,
        "direction": site.direction,
    }


def _profile_body(profile: Profile) -> dict[str, Any]:
    return {
        "employee_id": profile.employee_id,
        "name": profile.name,
        "email": profile.email,
        "role_id": profile.role_id,
        "role_name": profile.role_name.value,
        "subsidiary_id": profile.subsidiary_id,
        "subsidiary": _subsidiary_body(profile.subsidiary),
        "role_alias": profile.role_alias,
        "room_id": profile.room_id,
        "permissions": sorted(profile.permissions),
        "privacy_notice_accepted": profile.privacy_notice_accepted,
    }


class SessionController:
    def __init__(
        self,
        login: LoginUseCase,
        logout: LogoutUseCase,
        profile: ProfileUseCase,
        authenticator: AuthenticateUseCase,
        tokens: TokenIssuer,
    ) -> None:
        self._login = login
        self._logout = logout
        self._profile = profile
        self._authenticator = authenticator
        self._tokens = tokens

    def login(self, body: dict[str, Any]) -> JSONResponse:
        def action() -> JSONResponse:
            
            command = LoginCommand(
                email=body.get("email"), password=body.get("password")
            )
            result = self._login.execute(command)

            issued, profile = result.issued, result.profile
            return success(
                "login successful",
                {
                    "access_token": issued.access_token,
                    "token_type": "bearer",
                    "expires_at": issued.session.expires_at.isoformat(),
                    "profile": _profile_body(profile),
                },
            )

        return respond(action)

    def profile(self, authorization: str | None) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            profile = self._profile.execute(ProfileCommand(principal=principal))
            return success("profile retrieved", _profile_body(profile))

        return respond(action)

    def logout(self, authorization: str | None) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            self._logout.execute(LogoutCommand(session=principal.session))
            return success("logout successful")

        return respond(action)
