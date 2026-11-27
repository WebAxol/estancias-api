from abc import ABC, abstractmethod

from src.domain.models.employee import Schedule


class ScheduleRepository(ABC):
    @abstractmethod
    def find_by_id(self, schedule_id: int) -> Schedule | None:
        """Return the schedule with its days, or None when it does not exist."""
    @abstractmethod
    def list_all(self) -> list[Schedule]:
        """Return every active schedule with its days, ordered by id."""
