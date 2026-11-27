from src.application.capacitation.create.create_command import (
    CreateCapacitationCommand,
)
from src.application.errors import SubsidiaryNotFoundError
from src.domain.models.access import Permission
from src.domain.models.capacitation import Capacitation
from src.domain.models.employee import RecordMetadata
from src.domain.policies.access_policy import FOUNDATION_SUBSIDIARY_ID, require_site
from src.domain.ports.capacitation_repository import CapacitationRepository
from src.domain.ports.clock import Clock
from src.domain.ports.subsidiary_repository import SubsidiaryRepository


class CreateCapacitationUseCase:
    def __init__(
        self,
        subsidiaries: SubsidiaryRepository,
        capacitations: CapacitationRepository,
        clock: Clock,
    ) -> None:
        self._subsidiaries = subsidiaries
        self._capacitations = capacitations
        self._clock = clock

    def execute(self, command: CreateCapacitationCommand) -> Capacitation:
        """Create a capacitation and return it with its generated id.

        Without `subsidiary_id`, a caller with `write.capacitation.global`
        creates a Foundation-wide course (site 0) and a local caller creates it
        in their own site.

        Raises AccessDeniedError without a write.capacitation permission, or
        when a local caller names another site (or Foundation-wide), and
        SubsidiaryNotFoundError when the named site does not exist.
        """
        principal = command.principal
        target = command.subsidiary_id
        if target is None:
            target = (
                FOUNDATION_SUBSIDIARY_ID
                if principal.has(Permission.WRITE_CAPACITATION_GLOBAL)
                else principal.subsidiary_id
            )
        require_site(principal, "capacitation", "write", target)
        if target != FOUNDATION_SUBSIDIARY_ID:
            if self._subsidiaries.find_by_id(target) is None:
                raise SubsidiaryNotFoundError("subsidiary does not exist")
        now = self._clock.now()
        metadata = RecordMetadata(
            created_by=principal.employee_id,
            lastly_updated_by=principal.employee_id,
            created_at=now,
            lastly_updated_at=now,
        )
        return self._capacitations.save(
            Capacitation(
                name=command.name,
                description=command.description,
                metadata=metadata,
                subsidiary_id=target,
                starts_at=command.starts_at,
                due_at=command.due_at,
            )
        )
