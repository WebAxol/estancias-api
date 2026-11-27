from datetime import time
import pytest
from src.application.employee.schedule.read.read_command import ReadMyScheduleCommand
from src.application.employee.schedule.read.read_usecase import ReadMyScheduleUseCase
from src.application.errors import EmployeeNotFoundError, InvalidCommandError
from src.domain.models.employee import DayOfWeek, Schedule, ScheduleDay
from src.domain.models.role_name import RoleName
from tests.fakes import (
    NOW,
    FakeEmployeeRepository,
    FakeScheduleRepository,
    make_employee,
    make_principal,
)
from src.domain.models.employee import RecordMetadata
def make_schedule(id=4) -> Schedule:
    return Schedule(
        id=id,
        name="Morning",
        days=(ScheduleDay(DayOfWeek.MONDAY, time(6), time(14)),),
        metadata=RecordMetadata(0, 0, NOW, NOW),
    )
def run(employee, schedules=()):
    usecase = ReadMyScheduleUseCase(
        FakeEmployeeRepository(*([employee] if employee else [])),
        FakeScheduleRepository(*schedules),
    )
    return usecase.execute(ReadMyScheduleCommand(make_principal(RoleName.EMPLOYEE)))
def test_returns_own_schedule():
    assert run(make_employee(schedule_id=4), [make_schedule()]).name == "Morning"
def test_returns_none_without_schedule():
    assert run(make_employee(schedule_id=None)) is None
def test_missing_caller_raises():
    with pytest.raises(EmployeeNotFoundError):
        run(None)
def test_command_requires_principal():
    with pytest.raises(InvalidCommandError, match="principal"):
        ReadMyScheduleCommand(None)
