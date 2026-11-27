from datetime import date, datetime, timezone

import pytest

from src.application.errors import InvalidCommandError, SubsidiaryNotFoundError
from src.application.report.turnover.turnover_command import TurnoverReportCommand
from src.application.report.turnover.turnover_usecase import TurnoverReportUseCase
from src.domain.errors import AccessDeniedError
from src.domain.models.access import Scope
from src.domain.models.report import TurnoverCounts, TurnoverRow
from src.domain.models.role_name import RoleName
from tests.fakes import FakeClock, FakeReportQuery, FakeSubsidiaryRepository, make_principal


def counts(departures=1, start=10, end=8, subsidiary_id=1):
    return TurnoverCounts(
        subsidiary_id=subsidiary_id, subsidiary_name=f"S{subsidiary_id}",
        month=date(2025, 1, 1), hires=0, departures=departures, absent_days=0,
        headcount_start=start, headcount_end=end,
    )


def build(rows=(), now=datetime(2025, 3, 15, 9, 0, tzinfo=timezone.utc)):
    query = FakeReportQuery(turnover=rows)
    return TurnoverReportUseCase(query, FakeSubsidiaryRepository(), FakeClock(now)), query


def test_defaults_to_the_previous_calendar_month():
    use_case, query = build([counts()])
    use_case.execute(TurnoverReportCommand(principal=make_principal(RoleName.DIRECTOR)))
    assert query.calls[0] == ("turnover", Scope(subsidiary_id=None), date(2025, 2, 1), date(2025, 2, 28))


def test_previous_month_across_a_year_boundary():
    use_case, query = build(now=datetime(2025, 1, 1, 0, 0, tzinfo=timezone.utc))
    use_case.execute(TurnoverReportCommand(principal=make_principal(RoleName.DIRECTOR)))
    assert query.calls[0][2:] == (date(2024, 12, 1), date(2024, 12, 31))


def test_rows_carry_the_turnover_rate():
    use_case, _ = build([counts(departures=2, start=10, end=8), counts(departures=0, start=0, end=0)])
    rows = use_case.execute(TurnoverReportCommand(principal=make_principal(RoleName.DIRECTOR)))
    assert all(isinstance(r, TurnoverRow) for r in rows)
    assert rows[0].turnover_rate == pytest.approx(2 / 9)
    assert rows[1].turnover_rate is None


def test_manager_is_limited_to_own_site_and_range_reaches_the_query():
    use_case, query = build()
    use_case.execute(
        TurnoverReportCommand(
            principal=make_principal(RoleName.MANAGER, subsidiary_id=1),
            date_from=date(2024, 1, 1), date_to=date(2024, 3, 31),
        )
    )
    assert query.calls[0] == ("turnover", Scope(subsidiary_id=1), date(2024, 1, 1), date(2024, 3, 31))


def test_director_can_pick_a_site():
    use_case, query = build()
    use_case.execute(TurnoverReportCommand(principal=make_principal(RoleName.DIRECTOR), subsidiary_id=2))
    assert query.calls[0][1] == Scope(subsidiary_id=2)


@pytest.mark.parametrize("role", [RoleName.COORDINATOR, RoleName.EMPLOYEE])
def test_denied_roles_get_403(role):
    use_case, query = build()
    with pytest.raises(AccessDeniedError):
        use_case.execute(TurnoverReportCommand(principal=make_principal(role)))
    assert query.calls == []


def test_manager_cannot_ask_for_another_site():
    use_case, _ = build()
    with pytest.raises(AccessDeniedError):
        use_case.execute(
            TurnoverReportCommand(principal=make_principal(RoleName.MANAGER, subsidiary_id=1), subsidiary_id=2)
        )


def test_unknown_site_is_not_found():
    use_case, _ = build()
    with pytest.raises(SubsidiaryNotFoundError):
        use_case.execute(TurnoverReportCommand(principal=make_principal(RoleName.DIRECTOR), subsidiary_id=99))


def test_command_accepts_24_months_and_rejects_25():
    p = make_principal(RoleName.DIRECTOR)
    TurnoverReportCommand(principal=p, date_from=date(2023, 1, 31), date_to=date(2024, 12, 1))
    with pytest.raises(InvalidCommandError, match="24 months"):
        TurnoverReportCommand(principal=p, date_from=date(2023, 1, 1), date_to=date(2025, 1, 1))


def test_command_rejects_bad_input():
    p = make_principal(RoleName.DIRECTOR)
    with pytest.raises(InvalidCommandError):
        TurnoverReportCommand(principal=None)
    with pytest.raises(InvalidCommandError, match="together"):
        TurnoverReportCommand(principal=p, date_from=date(2025, 1, 1))
    with pytest.raises(InvalidCommandError, match="date_to"):
        TurnoverReportCommand(principal=p, date_from=date(2025, 2, 1), date_to=date(2025, 1, 1))
    with pytest.raises(InvalidCommandError, match="subsidiary_id"):
        TurnoverReportCommand(principal=p, subsidiary_id=0)


def test_turnover_rate_is_departures_over_average_headcount():
    assert TurnoverRow.from_counts(counts(departures=3, start=6, end=6)).turnover_rate == 0.5
    assert TurnoverRow.from_counts(counts(departures=0, start=0, end=0)).turnover_rate is None
