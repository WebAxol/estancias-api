from src.application.errors import SubsidiaryNotFoundError
from src.application.incident.list.list_command import ListIncidentsCommand
from src.domain.models.incident_view import IncidentFilter, IncidentView
from src.domain.models.paging import PageResult
from src.domain.policies.access_policy import resolve_scope
from src.domain.ports.incident_query import IncidentQuery
from src.domain.ports.subsidiary_repository import SubsidiaryRepository


class ListIncidentsUseCase:
    def __init__(
        self, incidents: IncidentQuery, subsidiaries: SubsidiaryRepository
    ) -> None:
        self._incidents = incidents
        self._subsidiaries = subsidiaries

    def execute(self, command: ListIncidentsCommand) -> PageResult[IncidentView]:
        """Return one page of incidents inside the caller's scope, newest first.

        A Coordinator or Manager sees their own site and a Director every site.
        Raises AccessDeniedError when the caller lacks `read.incident.*` or asks
        for another site than their own, and SubsidiaryNotFoundError when a
        requested site does not exist.
        """
        scope = resolve_scope(command.principal, "incident", command.subsidiary_id)
        if command.subsidiary_id is not None:
            if self._subsidiaries.find_by_id(command.subsidiary_id) is None:
                raise SubsidiaryNotFoundError("subsidiary does not exist")
        return self._incidents.list(
            IncidentFilter(
                scope=scope,
                subsidiary_id=command.subsidiary_id,
                registered_by=command.registered_by,
                employee_id=command.employee_id,
                incident_type_id=command.incident_type_id,
                date_from=command.date_from,
                date_to=command.date_to,
            ),
            command.page,
        )
