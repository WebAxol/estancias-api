from abc import ABC, abstractmethod
from datetime import date
from typing import Iterator

from src.domain.models.access import Scope
from src.domain.models.report import (
    AbsenceReportRow,
    AttendanceReportRow,
    DailyReportRow,
    IncidentReportRow,
    PersonnelChangeReportRow,
    TurnoverCounts,
)


class ReportQuery(ABC):
    """Read model for reports. Every method filters by `scope.subsidiary_id`
    (None means all sites) and by the inclusive range `date_from`..`date_to`.

    The four row methods return lazy iterators that read in chunks, so a caller
    can stream a large result. The iterator holds a database connection until it
    is exhausted or closed.
    """

    @abstractmethod
    def turnover(self, scope: Scope, date_from: date, date_to: date) -> list[TurnoverCounts]:
        """Return one row per site and calendar month from the month of `date_from`
        to the month of `date_to`, ordered by site then month. Sites without
        activity appear with zero counts."""

    @abstractmethod
    def attendance(
        self, scope: Scope, date_from: date, date_to: date
    ) -> Iterator[AttendanceReportRow]:
        """Yield every attendance record whose work date is in the range, ordered by
        work date, site and employee."""

    @abstractmethod
    def absences(
        self, scope: Scope, date_from: date, date_to: date
    ) -> Iterator[AbsenceReportRow]:
        """Yield the ABSENT records whose work date is in the range, ordered by
        work date, site and employee."""

    @abstractmethod
    def incidents(
        self, scope: Scope, date_from: date, date_to: date
    ) -> Iterator[IncidentReportRow]:
        """Yield one row per incident and implicated employee. The incident's day is
        its `occurred_at` in the site's time zone."""

    @abstractmethod
    def personnel_changes(
        self, scope: Scope, date_from: date, date_to: date
    ) -> Iterator[PersonnelChangeReportRow]:
        """Yield the personnel changes whose effective date is in the range. A change
        belongs to the scope when its origin or destination site is in it, so a
        transfer appears for both sites."""

    @abstractmethod
    def daily_counts(
        self, scope: Scope, date_from: date, date_to: date
    ) -> list[DailyReportRow]:
        """Return one row per calendar day in the range that has at least one
        attendance record, hire or termination, ordered by date. Days without data
        are not returned. A hire or termination belongs to the scope when the
        employee's current site is in it."""
