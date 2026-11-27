from typing import Iterator

from src.application.errors import SubsidiaryNotFoundError
from src.application.report.incidents.incidents_command import IncidentsReportCommand
from src.domain.models.report import IncidentReportRow
from src.domain.policies.access_policy import resolve_scope
from src.domain.ports.report_query import ReportQuery
from src.domain.ports.subsidiary_repository import SubsidiaryRepository


class IncidentsReportUseCase:
    def __init__(self, reports: ReportQuery, subsidiaries: SubsidiaryRepository) -> None:
        self._reports = reports
        self._subsidiaries = subsidiaries

    def execute(self, command: IncidentsReportCommand) -> Iterator[IncidentReportRow]:
        """Return a lazy iterator over one row per incident and implicated employee in the range.

        A Manager sees their own site and a Director every site. The caller must
        close or exhaust the iterator, which holds a database connection. Raises
        AccessDeniedError when the caller lacks `read.report.*` or asks for
        another site, and SubsidiaryNotFoundError when the requested site does
        not exist. Both are raised before any row is read.
        """
        scope = resolve_scope(command.principal, "report", command.subsidiary_id)
        if command.subsidiary_id is not None:
            if self._subsidiaries.find_by_id(command.subsidiary_id) is None:
                raise SubsidiaryNotFoundError("subsidiary does not exist")
        return self._reports.incidents(scope, command.date_from, command.date_to)
