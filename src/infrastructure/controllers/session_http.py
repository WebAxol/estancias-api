from typing import Any

from fastapi.responses import JSONResponse

from src.application.session.login.login_command import LoginCommand
from src.application.session.login.login_usecase import LoginUseCase
from src.application.session.logout.logout_command import LogoutCommand
from src.application.session.logout.logout_usecase import LogoutUseCase
from src.domain.ports.token_issuer import TokenIssuer
from src.infrastructure.controllers.http_common import authenticate_session, respond, success


class SessionController:
    def __init__(
        self, login: LoginUseCase, logout: LogoutUseCase, tokens: TokenIssuer
    ) -> None:
        self._login = login
        self._logout = logout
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
                    "profile": {
                        "employee_id": profile.employee_id,
                        "name": profile.name,
                        "email": profile.email,
                        "role_id": profile.role_id,
                        "role_name": profile.role_name.value,
                        "role_alias": profile.role_alias,
                        "subsidiary_id": profile.subsidiary_id,
                        "subsidiary_name": profile.subsidiary_name,
                        "room_id": profile.room_id,
                        "permissions": sorted(profile.permissions),
                        "privacy_notice_accepted": profile.privacy_notice_accepted,
                    },
                },
            )

        return respond(action)

    def logout(self, authorization: str | None) -> JSONResponse:
        def action() -> JSONResponse:
            session = authenticate_session(self._tokens, authorization)
            self._logout.execute(LogoutCommand(session=session))
            return success("logout successful")

        return respond(action)
