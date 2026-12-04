from datetime import timedelta
from src.application.errors import SubsidiaryNotFoundError
from src.application.report.general.general_command import GeneralReportCommand
from src.domain.models.report import DailyReportRow
from src.domain.policies.access_policy import resolve_scope
from src.domain.ports.report_query import ReportQuery
from src.domain.ports.subsidiary_repository import SubsidiaryRepository
class GeneralReportUseCase:
    def __init__(self, reports: ReportQuery, subsidiaries: SubsidiaryRepository) -> None:
        self._reports = reports
        self._subsidiaries = subsidiaries
    def execute(self, command: GeneralReportCommand) -> list[DailyReportRow]:
        """Return one row for every calendar day of the range, in date order.
        Days without any data have all four counts at 0. A Manager sees their own
        site and a Director every site. Raises AccessDeniedError when the caller
        lacks `read.report.*` or asks for another site, and SubsidiaryNotFoundError
        when the requested site does not exist.
        """
        scope = resolve_scope(command.principal, "report", command.subsidiary_id)
        if command.subsidiary_id is not None:
            if self._subsidiaries.find_by_id(command.subsidiary_id) is None:
                raise SubsidiaryNotFoundError("subsidiary does not exist")
        found = {
            row.work_date: row
            for row in self._reports.daily_counts(scope, command.date_from, command.date_to)
        }
        days = (command.date_to - command.date_from).days + 1
        return [
            found.get(day) or DailyReportRow(day, 0, 0, 0, 0)
            for day in (command.date_from + timedelta(n) for n in range(days))
        ]
