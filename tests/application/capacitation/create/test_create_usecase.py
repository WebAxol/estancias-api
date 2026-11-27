from datetime import date

import pytest

from src.application.capacitation.create.create_command import (
    CreateCapacitationCommand,
)
from src.application.capacitation.create.create_usecase import (
    CreateCapacitationUseCase,
)
from src.application.errors import SubsidiaryNotFoundError
from src.domain.errors import AccessDeniedError
from src.domain.models.role_name import RoleName
from tests.fakes import (
    NOW,
    FakeCapacitationRepository,
    FakeClock,
    FakeSubsidiaryRepository,
    make_principal,
)


@pytest.fixture
def capacitations():
    return FakeCapacitationRepository()


@pytest.fixture
def usecase(capacitations):
    return CreateCapacitationUseCase(
        FakeSubsidiaryRepository(), capacitations, FakeClock()
    )


def create(usecase, role, **fields):
    return usecase.execute(
        CreateCapacitationCommand(
            principal=make_principal(role),
            name="Fire safety",
            description="Annual course",
            **fields,
        )
    )


@pytest.mark.parametrize("role", [RoleName.MANAGER, RoleName.COORDINATOR])
def test_local_caller_creates_in_own_site_with_audit_trail(usecase, capacitations, role):
    result = create(
        usecase, role, starts_at=date(2025, 1, 1), due_at=date(2025, 2, 1)
    )
    assert result.id == 300
    assert result.subsidiary_id == 1
    assert (result.starts_at, result.due_at) == (date(2025, 1, 1), date(2025, 2, 1))
    assert result.metadata.created_by == 10
    assert result.metadata.created_at == NOW
    assert capacitations.saved == [result]


def test_local_caller_may_name_own_site(usecase):
    assert create(usecase, RoleName.MANAGER, subsidiary_id=1).subsidiary_id == 1


@pytest.mark.parametrize("site", [2, 0])
def test_local_caller_denied_for_another_site_or_foundation(usecase, capacitations, site):
    with pytest.raises(AccessDeniedError):
        create(usecase, RoleName.MANAGER, subsidiary_id=site)
    assert capacitations.saved == []


def test_director_without_site_creates_foundation_wide_course(usecase):
    assert create(usecase, RoleName.DIRECTOR).subsidiary_id == 0


def test_director_creates_in_any_site(usecase):
    assert create(usecase, RoleName.DIRECTOR, subsidiary_id=2).subsidiary_id == 2


def test_director_with_unknown_site_is_not_found(usecase, capacitations):
    with pytest.raises(SubsidiaryNotFoundError):
        create(usecase, RoleName.DIRECTOR, subsidiary_id=99)
    assert capacitations.saved == []


def test_employee_role_is_denied(usecase, capacitations):
    with pytest.raises(AccessDeniedError):
        create(usecase, RoleName.EMPLOYEE)
    assert capacitations.saved == []
