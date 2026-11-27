from src.application.attendance.coverage.coverage_command import CoverageCommand
from src.application.errors import SubsidiaryNotFoundError
from src.domain.models.coverage import SiteCoverage
from src.domain.policies.access_policy import resolve_scope
from src.domain.ports.attendance_query import AttendanceQuery
from src.domain.ports.subsidiary_repository import SubsidiaryRepository


class CoverageUseCase:
    def __init__(
        self, attendances: AttendanceQuery, subsidiaries: SubsidiaryRepository
    ) -> None:
        self._attendances = attendances
        self._subsidiaries = subsidiaries

    def execute(self, command: CoverageCommand) -> list[SiteCoverage]:
        """Return one row per site inside the caller's scope, incomplete sites first.

        Sites with the same completeness keep the order of the query (site id).
        A Coordinator or Manager sees their own site and a Director any site.
        Raises AccessDeniedError when the caller lacks `read.attendance.*` or
        asks for another site, and SubsidiaryNotFoundError when the requested
        site does not exist. The data comes from a single query.
        """
        scope = resolve_scope(command.principal, "attendance", command.subsidiary_id)
        if command.subsidiary_id is not None:
            if self._subsidiaries.find_by_id(command.subsidiary_id) is None:
                raise SubsidiaryNotFoundError("subsidiary does not exist")
        sites = self._attendances.coverage(scope, command.date)
        return sorted(sites, key=lambda s: s.complete)
