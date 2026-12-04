from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True)
class TurnoverCounts:
    """Raw counts of one site in one calendar month.

    `month` is the first day of the month. `headcount_start` counts employees who
    were hired before the month and not yet terminated on its first day.
    `headcount_end` counts those active after its last day. Both use the
    employee's current site. `absent_days` counts ABSENT attendance records.
    """

    subsidiary_id: int
    subsidiary_name: str
    month: date
    hires: int
    departures: int
    absent_days: int
    headcount_start: int
    headcount_end: int


@dataclass(frozen=True)
class TurnoverRow:
    """A TurnoverCounts plus its turnover rate."""

    counts: TurnoverCounts
    turnover_rate: float | None

    @staticmethod
    def from_counts(counts: TurnoverCounts) -> "TurnoverRow":
        """`turnover_rate` is departures divided by the average of the start and end
        headcount, or None when that average is 0."""
        return TurnoverRow(counts=counts, turnover_rate=turnover_rate(counts))


def turnover_rate(counts: TurnoverCounts) -> float | None:
    average = (counts.headcount_start + counts.headcount_end) / 2
    if average == 0:
        return None
    return counts.departures / average


@dataclass(frozen=True)
class AttendanceReportRow:
    work_date: date
    occurred_at: datetime
    status: str
    reason: str | None
    employee_id: int
    employee_name: str
    subsidiary_id: int
    subsidiary_name: str
    room_id: int | None
    room_name: str | None


@dataclass(frozen=True)
class AbsenceReportRow:
    work_date: date
    reason: str | None
    employee_id: int
    employee_name: str
    subsidiary_id: int
    subsidiary_name: str
    room_id: int | None
    room_name: str | None


@dataclass(frozen=True)
class IncidentReportRow:
    """One row per employee implicated in an incident."""

    incident_id: int
    occurred_at: datetime
    subsidiary_id: int
    subsidiary_name: str
    incident_type: str
    description: str | None
    employee_id: int
    employee_name: str
    registered_by_name: str


@dataclass(frozen=True)
class PersonnelChangeReportRow:
    """One personnel change. Sites are None when the change does not involve one
    (a hire has no origin, a termination has no destination)."""

    change_id: int
    effective_date: date
    change_type: str
    employee_id: int
    employee_name: str
    from_subsidiary_id: int | None
    from_subsidiary_name: str | None
    to_subsidiary_id: int | None
    to_subsidiary_name: str | None
    from_role: str | None
    to_role: str | None
    changed_by_name: str | None
    changed_at: datetime
@dataclass(frozen=True)
class DailyReportRow:
    """Aggregated counts of one calendar day.
    `present` counts distinct employees with an ON_TIME or LATE record. `absences`
    counts ABSENT records. `additions` counts employees whose `hired_at` is the day
    and `departures` those whose `terminated_at` is the day.
    """
    work_date: date
    present: int
    absences: int
    additions: int
    departures: int
