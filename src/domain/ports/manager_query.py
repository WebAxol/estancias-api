from abc import ABC, abstractmethod

from src.domain.models.manager_summary import ManagerSummary


class ManagerQueryPort(ABC):
    """Read model for the Manager of each subsidiary."""

    @abstractmethod
    def find_managers(self, subsidiary_ids: list[int]) -> dict[int, ManagerSummary]:
        """Return the Manager of each requested subsidiary, keyed by subsidiary id.

        The Manager is the active employee (terminated_at IS NULL) with the role named
        'Manager' in that subsidiary. If several qualify, the lowest employee id wins.
        Subsidiaries without a Manager are absent from the result, as are ids that do
        not exist. An empty `subsidiary_ids` returns an empty dict.
        """
