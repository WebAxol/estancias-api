"""Report endpoint: JSON envelope or streamed CSV (requirements 13 and 14)."""
from dataclasses import dataclass
from datetime import date
from typing import Any, Callable, Iterable

from fastapi.responses import Response, StreamingResponse

from src.application.errors import InvalidCommandError, NotFoundError
from src.application.report.absences.absences_command import AbsencesReportCommand
from src.application.report.absences.absences_usecase import AbsencesReportUseCase
from src.application.report.attendance.attendance_command import AttendanceReportCommand
from src.application.report.attendance.attendance_usecase import AttendanceReportUseCase
from src.application.report.general.general_command import GeneralReportCommand
from src.application.report.general.general_usecase import GeneralReportUseCase
from src.application.report.incidents.incidents_command import IncidentsReportCommand
from src.application.report.incidents.incidents_usecase import IncidentsReportUseCase
from src.application.report.personnel_changes.personnel_changes_command import (
    PersonnelChangesReportCommand,
)
from src.application.report.personnel_changes.personnel_changes_usecase import (
    PersonnelChangesReportUseCase,
)
from src.application.report.turnover.turnover_command import TurnoverReportCommand
from src.application.report.turnover.turnover_usecase import TurnoverReportUseCase
from src.application.session.authenticate.authenticate_usecase import AuthenticateUseCase
from src.domain.models.principal import Principal
from src.infrastructure.controllers.csv_stream import (
    CSV_MEDIA_TYPE,
    content_disposition,
    encode_rows,
    format_cell,
)
from src.infrastructure.controllers.employee_http import _parse_optional_int
from src.infrastructure.controllers.http_common import (
    authenticate,
    failure,
    map_error,
    success,
)

_ATTENDANCE_COLUMNS = (
    ("work_date", lambda r: r.work_date),
    ("occurred_at", lambda r: r.occurred_at),
    ("status", lambda r: r.status),
    ("reason", lambda r: r.reason),
    ("employee_id", lambda r: r.employee_id),
    ("employee_name", lambda r: r.employee_name),
    ("subsidiary_id", lambda r: r.subsidiary_id),
    ("subsidiary_name", lambda r: r.subsidiary_name),
    ("room_id", lambda r: r.room_id),
    ("room_name", lambda r: r.room_name),
)
_ABSENCES_COLUMNS = (
    ("work_date", lambda r: r.work_date),
    ("reason", lambda r: r.reason),
    ("employee_id", lambda r: r.employee_id),
    ("employee_name", lambda r: r.employee_name),
    ("subsidiary_id", lambda r: r.subsidiary_id),
    ("subsidiary_name", lambda r: r.subsidiary_name),
    ("room_id", lambda r: r.room_id),
    ("room_name", lambda r: r.room_name),
)
_INCIDENTS_COLUMNS = (
    ("incident_id", lambda r: r.incident_id),
    ("occurred_at", lambda r: r.occurred_at),
    ("subsidiary_id", lambda r: r.subsidiary_id),
    ("subsidiary_name", lambda r: r.subsidiary_name),
    ("incident_type", lambda r: r.incident_type),
    ("description", lambda r: r.description),
    ("employee_id", lambda r: r.employee_id),
    ("employee_name", lambda r: r.employee_name),
    ("registered_by_name", lambda r: r.registered_by_name),
)
_PERSONNEL_CHANGES_COLUMNS = (
    ("change_id", lambda r: r.change_id),
    ("effective_date", lambda r: r.effective_date),
    ("change_type", lambda r: r.change_type),
    ("employee_id", lambda r: r.employee_id),
    ("employee_name", lambda r: r.employee_name),
    ("from_subsidiary_id", lambda r: r.from_subsidiary_id),
    ("from_subsidiary_name", lambda r: r.from_subsidiary_name),
    ("to_subsidiary_id", lambda r: r.to_subsidiary_id),
    ("to_subsidiary_name", lambda r: r.to_subsidiary_name),
    ("from_role", lambda r: r.from_role),
    ("to_role", lambda r: r.to_role),
    ("changed_by_name", lambda r: r.changed_by_name),
    ("changed_at", lambda r: r.changed_at),
)
_TURNOVER_COLUMNS = (
    ("subsidiary_id", lambda r: r.counts.subsidiary_id),
    ("subsidiary_name", lambda r: r.counts.subsidiary_name),
    ("month", lambda r: r.counts.month),
    ("hires", lambda r: r.counts.hires),
    ("departures", lambda r: r.counts.departures),
    ("absent_days", lambda r: r.counts.absent_days),
    ("headcount_start", lambda r: r.counts.headcount_start),
    ("headcount_end", lambda r: r.counts.headcount_end),
    ("turnover_rate", lambda r: r.turnover_rate),
)


@dataclass(frozen=True)
class _Kind:
    columns: tuple[tuple[str, Callable[[Any], Any]], ...]
    run: Callable[[Principal, date | None, date | None, int | None], Iterable[Any]]


def _parse_date(raw: str | None, name: str, required: bool) -> date | None:
    if raw is None:
        if required:
            raise InvalidCommandError(f"{name} is required")
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise InvalidCommandError(f"{name} must be YYYY-MM-DD") from None


def _json_value(value: Any) -> Any:
    # `format_cell` guards text for spreadsheets, so JSON keeps text as it is.
    if value is None or isinstance(value, str):
        return value
    return format_cell(value)


class ReportController:
    def __init__(
        self,
        turnover: TurnoverReportUseCase,
        attendance: AttendanceReportUseCase,
        absences: AbsencesReportUseCase,
        incidents: IncidentsReportUseCase,
        personnel_changes: PersonnelChangesReportUseCase,
        general: GeneralReportUseCase,
        authenticator: AuthenticateUseCase,
    ) -> None:
        self._authenticator = authenticator
        self._general = general
        self._kinds: dict[str, _Kind] = {
            "turnover": _Kind(
                _TURNOVER_COLUMNS,
                lambda p, f, t, s: turnover.execute(
                    TurnoverReportCommand(
                        principal=p, date_from=f, date_to=t, subsidiary_id=s
                    )
                ),
            ),
            "attendance": _Kind(
                _ATTENDANCE_COLUMNS,
                lambda p, f, t, s: attendance.execute(
                    AttendanceReportCommand(
                        principal=p, date_from=f, date_to=t, subsidiary_id=s
                    )
                ),
            ),
            "absences": _Kind(
                _ABSENCES_COLUMNS,
                lambda p, f, t, s: absences.execute(
                    AbsencesReportCommand(
                        principal=p, date_from=f, date_to=t, subsidiary_id=s
                    )
                ),
            ),
            "incidents": _Kind(
                _INCIDENTS_COLUMNS,
                lambda p, f, t, s: incidents.execute(
                    IncidentsReportCommand(
                        principal=p, date_from=f, date_to=t, subsidiary_id=s
                    )
                ),
            ),
            "personnel-changes": _Kind(
                _PERSONNEL_CHANGES_COLUMNS,
                lambda p, f, t, s: personnel_changes.execute(
                    PersonnelChangesReportCommand(
                        principal=p, date_from=f, date_to=t, subsidiary_id=s
                    )
                ),
            ),
        }

    def general(
        self,
        authorization: str | None,
        date_from: str | None,
        date_to: str | None,
        subsidiary_id: str | None,
    ) -> Response:
        """Daily counts for every calendar day of the range."""
        try:
            principal = authenticate(self._authenticator, authorization)
            days = self._general.execute(
                GeneralReportCommand(
                    principal=principal,
                    date_from=_parse_date(date_from, "from", True),
                    date_to=_parse_date(date_to, "to", True),
                    subsidiary_id=_parse_optional_int(subsidiary_id),
                )
            )
            return success(
                "report generated",
                {
                    "days": [
                        {
                            "date": day.work_date.isoformat(),
                            "present": day.present,
                            "absences": day.absences,
                            "additions": day.additions,
                            "departures": day.departures,
                        }
                        for day in days
                    ],
                    "total": {
                        "present": sum(day.present for day in days),
                        "absences": sum(day.absences for day in days),
                        "additions": sum(day.additions for day in days),
                        "departures": sum(day.departures for day in days),
                    },
                },
            )
        except Exception as exc:
            return failure(*map_error(exc))
    def report(
        self,
        authorization: str | None,
        kind: str,
        output_format: str | None,
        date_from: str | None,
        date_to: str | None,
        subsidiary_id: str | None,
    ) -> Response:
        """Authorization, parameters and scope are all checked before this returns a
        response, so an error is a normal JSON error and never a broken stream."""
        try:
            principal = authenticate(self._authenticator, authorization)
            definition = self._kinds.get(kind)
            if definition is None:
                raise NotFoundError("unknown report")
            if output_format not in (None, "json", "csv"):
                raise InvalidCommandError("format must be json or csv")
            required = kind != "turnover"
            parsed_from = _parse_date(date_from, "from", required)
            parsed_to = _parse_date(date_to, "to", required)
            rows = definition.run(
                principal, parsed_from, parsed_to, _parse_optional_int(subsidiary_id)
            )
            names = [name for name, _ in definition.columns]
            getters = [get for _, get in definition.columns]
            if output_format == "csv":
                stream = encode_rows(names, ((g(row) for g in getters) for row in rows))
                filename = f"{kind}_{parsed_from}_{parsed_to}.csv" if parsed_from else f"{kind}.csv"
                return StreamingResponse(
                    stream,
                    media_type=CSV_MEDIA_TYPE,
                    headers={"Content-Disposition": content_disposition(filename)},
                )
            items = [
                {name: _json_value(get(row)) for name, get in definition.columns}
                for row in rows
            ]
            return success("report generated", {"rows": items})
        except Exception as exc:
            return failure(*map_error(exc))
