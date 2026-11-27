from datetime import date, timedelta

from src.application.errors import SubsidiaryNotFoundError
from src.application.report.turnover.turnover_command import TurnoverReportCommand
from src.domain.models.report import TurnoverRow
from src.domain.policies.access_policy import resolve_scope
from src.domain.ports.clock import Clock
from src.domain.ports.report_query import ReportQuery
from src.domain.ports.subsidiary_repository import SubsidiaryRepository


class TurnoverReportUseCase:
    def __init__(
        self, reports: ReportQuery, subsidiaries: SubsidiaryRepository, clock: Clock
    ) -> None:
        self._reports = reports
        self._subsidiaries = subsidiaries
        self._clock = clock

    def execute(self, command: TurnoverReportCommand) -> list[TurnoverRow]:
        """Return one row per site and month with the turnover rate.

        Without a range, the previous calendar month in UTC. A Manager sees
        their own site and a Director every site. Raises AccessDeniedError when
        the caller lacks `read.report.*` or asks for another site, and
        SubsidiaryNotFoundError when the requested site does not exist.
        """
        scope = resolve_scope(command.principal, "report", command.subsidiary_id)
        if command.subsidiary_id is not None:
            if self._subsidiaries.find_by_id(command.subsidiary_id) is None:
                raise SubsidiaryNotFoundError("subsidiary does not exist")
        date_from, date_to = command.date_from, command.date_to
        if date_from is None or date_to is None:
            date_from, date_to = self._previous_month()
        counts = self._reports.turnover(scope, date_from, date_to)
        return [TurnoverRow.from_counts(c) for c in counts]

    def _previous_month(self) -> tuple[date, date]:
        first_of_this_month = self._clock.now().date().replace(day=1)
        last_of_previous = first_of_this_month - timedelta(days=1)
        return last_of_previous.replace(day=1), last_of_previous
