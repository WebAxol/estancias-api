from datetime import date

import pytest

from src.application.attendance.coverage.coverage_command import CoverageCommand
from src.application.attendance.coverage.coverage_usecase import CoverageUseCase
from src.application.errors import SubsidiaryNotFoundError
from src.domain.errors import AccessDeniedError
from src.domain.models.access import Scope
from src.domain.models.coverage import RoomCoverage, SiteCoverage
from src.domain.models.role_name import RoleName
from tests.fakes import FakeAttendanceQuery, FakeSubsidiaryRepository, make_principal

DAY = date(2025, 1, 1)
OK = RoomCoverage(required=2, assigned=3, absent=0, present=3)
LOW = RoomCoverage(required=3, assigned=3, absent=2, present=1)
S1 = SiteCoverage(1, "A", (OK,), DAY)
S2 = SiteCoverage(2, "B", (LOW,), DAY)
S3 = SiteCoverage(3, "C", (OK,), DAY)
S4 = SiteCoverage(4, "D", (LOW, OK), DAY)


def build(sites=(S1, S2, S3, S4)):
    query = FakeAttendanceQuery(coverage=sites)
    return CoverageUseCase(query, FakeSubsidiaryRepository()), query


def run(use_case, principal, **fields):
    return use_case.execute(CoverageCommand(principal, **fields))


def test_director_gets_incomplete_sites_first_with_one_query():
    use_case, query = build()
    result = run(use_case, make_principal(RoleName.DIRECTOR), date=DAY)
    assert result == [S2, S4, S1, S3]
    assert query.calls == [("coverage", Scope(subsidiary_id=None), DAY)]


def test_director_can_ask_for_one_site():
    use_case, query = build()
    run(use_case, make_principal(RoleName.DIRECTOR), subsidiary_id=2)
    assert query.calls[0][1] == Scope(subsidiary_id=2)


@pytest.mark.parametrize("role", [RoleName.MANAGER, RoleName.COORDINATOR])
def test_local_roles_are_scoped_to_own_site(role):
    use_case, query = build()
    run(use_case, make_principal(role, subsidiary_id=1, room_id=1))
    assert query.calls == [("coverage", Scope(subsidiary_id=1), None)]


@pytest.mark.parametrize("role", [RoleName.MANAGER, RoleName.COORDINATOR])
def test_local_roles_cannot_ask_for_another_site(role):
    use_case, query = build()
    with pytest.raises(AccessDeniedError):
        run(use_case, make_principal(role, subsidiary_id=1, room_id=1), subsidiary_id=2)
    assert query.calls == []


def test_employee_gets_403():
    use_case, query = build()
    with pytest.raises(AccessDeniedError):
        run(use_case, make_principal(RoleName.EMPLOYEE))
    assert query.calls == []


def test_unknown_site_gets_404():
    use_case, _ = build()
    with pytest.raises(SubsidiaryNotFoundError):
        run(use_case, make_principal(RoleName.DIRECTOR), subsidiary_id=99)
