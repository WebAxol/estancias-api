import pytest
from src.application.catalog.list.list_command import ListCatalogCommand
from src.application.catalog.list.list_usecase import ListCatalogUseCase
from src.application.errors import InvalidCommandError
from src.domain.models.catalog import CatalogItem, CatalogKind
from src.domain.models.role_name import RoleName
from tests.fakes import FakeCatalogQuery, FakeScheduleRepository, make_principal
from tests.application.employee.schedule.read.test_read_usecase import make_schedule
ITEMS = {
    CatalogKind.ROLES: [CatalogItem(1, "Employee")],
    CatalogKind.PERSONNEL_TYPES: [CatalogItem(0, "Unspecified"), CatalogItem(1, "Assistant")],
}
@pytest.fixture
def usecase():
    return ListCatalogUseCase(FakeCatalogQuery(ITEMS), FakeScheduleRepository(make_schedule(4)))
@pytest.mark.parametrize("role", list(RoleName))
def test_every_role_reads_every_catalog(usecase, role):
    principal = make_principal(role)
    assert usecase.execute(ListCatalogCommand(principal, CatalogKind.ROLES)) == ITEMS[CatalogKind.ROLES]
    assert len(usecase.execute(ListCatalogCommand(principal, CatalogKind.PERSONNEL_TYPES))) == 2
    assert [s.id for s in usecase.execute(ListCatalogCommand(principal, CatalogKind.SCHEDULES))] == [4]
def test_command_validates_fields():
    with pytest.raises(InvalidCommandError, match="principal"):
        ListCatalogCommand(None, CatalogKind.ROLES)
    with pytest.raises(InvalidCommandError, match="kind"):
        ListCatalogCommand(make_principal(RoleName.EMPLOYEE), "roles")
