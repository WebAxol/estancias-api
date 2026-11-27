from abc import ABC, abstractmethod
from datetime import date

from src.domain.models.access import Scope
from src.domain.models.attendance_view import (
    AttendanceHistoryFilter,
    AttendanceView,
    RoomSheet,
)
from src.domain.models.coverage import SiteCoverage
from src.domain.models.paging import Page, PageResult


class AttendanceQuery(ABC):
    """Read models for attendance lists. Each method answers with one database statement."""

    @abstractmethod
    def day_sheet(self, scope: Scope, work_date: date | None) -> list[RoomSheet]:
        """Return the rooms inside the scope ordered by id, each with its active employees,
        their entries on `work_date` and its coverage.

        When `work_date` is None, each site uses today in its own time zone.
        Room 0 (Null) and site 0 are never returned.
        """

    @abstractmethod
    def history(
        self, filter: AttendanceHistoryFilter, page: Page
    ) -> PageResult[AttendanceView]:
        """Return one page of entries matching the filter, newest work date first,
        and the total number of matches."""

    @abstractmethod
    def coverage(self, scope: Scope, work_date: date | None) -> list[SiteCoverage]:
        """Return one SiteCoverage per site inside the scope, ordered by site id,
        with all its rooms (a site without rooms has an empty tuple).

        When `work_date` is None, each site uses today in its own time zone.
        Assigned counts use the employees' current rooms.
        """
