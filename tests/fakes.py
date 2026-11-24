"""In-memory fakes of the domain ports, shared by use case tests."""
from datetime import datetime, timedelta, timezone

from dataclasses import replace

from src.domain.models.capacitation import Capacitation
from src.domain.models.employee import Employee, RecordMetadata
from src.domain.models.employee_capacitation import EmployeeCapacitation
from src.domain.models.employee_attendance import AttendanceStatus, EmployeeAttendance
from src.domain.models.incident import Incident
from src.domain.models.incident_type import IncidentType
from src.domain.models.session import IssuedSession, Session
from src.domain.ports.attendance_repository import AttendanceRepository
from src.domain.ports.capacitation_repository import CapacitationRepository
from src.domain.ports.clock import Clock
from src.domain.ports.employee_capacitation_repository import (
    EmployeeCapacitationRepository,
)
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.incident_repository import IncidentRepository
from src.domain.ports.incident_type_repository import IncidentTypeRepository
from src.domain.ports.password_hasher import PasswordHasher
from src.domain.ports.revoked_token_cache import RevokedTokenCache
from src.domain.ports.token_issuer import TokenIssuer

NOW = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)


class FakeEmployeeRepository(EmployeeRepository):
    def __init__(self, *employees: Employee) -> None:
        self._by_email = {e.email: e for e in employees}
        self.saved: list[Employee] = []

    def find_by_email(self, email: str) -> Employee | None:
        return self._by_email.get(email)

    def find_by_id(self, employee_id: int) -> Employee | None:
        return next(
            (e for e in self._by_email.values() if e.id == employee_id), None
        )

    def list_by_subsidiary(self, subsidiary_id: int) -> list[Employee]:
        return [
            e for e in self._by_email.values() if e.subsidiary_id == subsidiary_id
        ]

    def list_by_room(self, room_id: int) -> list[Employee]:
        return [e for e in self._by_email.values() if e.room_id == room_id]

    def save(self, employee: Employee) -> Employee:
        employee.id = 100 + len(self.saved)
        self._by_email[employee.email] = employee
        self.saved.append(employee)
        return employee


class FakeAttendanceRepository(AttendanceRepository):
    def __init__(self, *attendances: EmployeeAttendance) -> None:
        self.items: list[EmployeeAttendance] = list(attendances)
        self.save_calls = 0

    def list_by_employees_on_day(self, employee_ids, day):
        return [
            a
            for a in self.items
            if a.employee_id in set(employee_ids) and a.registered_at.date() == day
        ]

    def save_all(self, attendances):
        self.save_calls += 1
        stored = [
            replace(a, id=500 + len(self.items) + i) for i, a in enumerate(attendances)
        ]
        self.items.extend(stored)
        return stored


class FakeCapacitationRepository(CapacitationRepository):
    def __init__(self, *existing: Capacitation) -> None:
        self.existing = {c.id: c for c in existing}
        self.saved: list[Capacitation] = []

    def find_by_id(self, capacitation_id: int) -> Capacitation | None:
        return self.existing.get(capacitation_id)

    def save(self, capacitation: Capacitation) -> Capacitation:
        stored = replace(capacitation, id=300 + len(self.saved))
        self.saved.append(stored)
        return stored

    def list_all(self) -> list[Capacitation]:
        return list(self.existing.values()) + self.saved


class FakeEmployeeCapacitationRepository(EmployeeCapacitationRepository):
    def __init__(self, *assignments: EmployeeCapacitation) -> None:
        self.items: list[EmployeeCapacitation] = list(assignments)
        self.saved: list[EmployeeCapacitation] = []

    def find_pending(self, employee_id, capacitation_id):
        return next(
            (
                a
                for a in self.items
                if a.employee_id == employee_id
                and a.capacitation_id == capacitation_id
                and a.is_pending
            ),
            None,
        )

    def save(self, assignment: EmployeeCapacitation) -> EmployeeCapacitation:
        stored = replace(assignment, id=700 + len(self.items))
        self.items.append(stored)
        self.saved.append(stored)
        return stored


class FakeIncidentTypeRepository(IncidentTypeRepository):
    def __init__(self, *existing: IncidentType) -> None:
        self.existing = {t.id: t for t in existing}

    def find_by_id(self, incident_type_id: int) -> IncidentType | None:
        return self.existing.get(incident_type_id)


class FakeIncidentRepository(IncidentRepository):
    def __init__(
        self,
        *existing: Incident,
        subsidiary_by_employee: dict[int, int] | None = None,
    ) -> None:
        """`subsidiary_by_employee` maps an employee id to their subsidiary id."""
        self.existing: list[Incident] = list(existing)
        self.saved: list[Incident] = []
        self._subsidiaries = subsidiary_by_employee or {}

    def list_by_subsidiary(self, subsidiary_id: int) -> list[Incident]:
        return [
            i
            for i in self.existing + self.saved
            if self._subsidiaries.get(i.metadata.created_by) == subsidiary_id
        ]

    def save(self, incident: Incident) -> Incident:
        stored = replace(incident, id=900 + len(self.saved))
        self.saved.append(stored)
        return stored


class FakePasswordHasher(PasswordHasher):
    """Treats `hashed:<plain>` as the hash of `<plain>`."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def verify(self, plain_password: str, password_hash: str) -> bool:
        self.calls.append((plain_password, password_hash))
        return password_hash == f"hashed:{plain_password}"

    def hash(self, plain_password: str) -> str:
        return f"hashed:{plain_password}"


class FakeClock(Clock):
    def __init__(self, now: datetime = NOW) -> None:
        self._now = now

    def now(self) -> datetime:
        return self._now


class FakeTokenIssuer(TokenIssuer):
    def __init__(self) -> None:
        self.calls: list[tuple[int, int]] = []

    def issue(self, employee_id: int, role_id: int) -> IssuedSession:
        self.calls.append((employee_id, role_id))
        session = Session(
            employee_id=employee_id,
            role_id=role_id,
            token_id=f"token-{len(self.calls)}",
            issued_at=NOW,
            expires_at=NOW + timedelta(hours=1),
        )
        return IssuedSession(session=session, access_token=f"jwt-{session.token_id}")

    def verify(self, access_token: str) -> Session:
        raise NotImplementedError


class FakeRevokedTokenCache(RevokedTokenCache):
    def __init__(self) -> None:
        self.revoked: dict[str, datetime] = {}

    def revoke(self, token_id: str, expires_at: datetime) -> None:
        self.revoked[token_id] = expires_at

    def is_revoked(self, token_id: str) -> bool:
        return token_id in self.revoked


def make_employee(**overrides) -> Employee:
    data = dict(
        subsidiary_id=1,
        role_id=2,
        name="Ana",
        email="ana@example.com",
        password_hash="hashed:secret",
        id=10,
    )
    data.update(overrides)
    return Employee(**data)


def make_session(**overrides) -> Session:
    data = dict(
        employee_id=10,
        role_id=2,
        token_id="token-1",
        issued_at=NOW,
        expires_at=NOW + timedelta(hours=1),
    )
    data.update(overrides)
    return Session(**data)


def make_attendance(
    employee_id=11, status=AttendanceStatus.ON_TIME, at=NOW, **overrides
) -> EmployeeAttendance:
    metadata = RecordMetadata(
        created_by=10, lastly_updated_by=10, created_at=at, lastly_updated_at=at
    )
    return EmployeeAttendance(
        employee_id=employee_id, status=status, metadata=metadata, **overrides
    )


def make_capacitation(id=3, **overrides) -> Capacitation:
    metadata = RecordMetadata(
        created_by=10, lastly_updated_by=10, created_at=NOW, lastly_updated_at=NOW
    )
    data = dict(
        name="Fire safety", description="Annual course", metadata=metadata, id=id
    )
    data.update(overrides)
    return Capacitation(**data)


def make_incident(id=1, created_by=10, employee_ids=(11,), incident_type_id=2) -> Incident:
    metadata = RecordMetadata(
        created_by=created_by,
        lastly_updated_by=created_by,
        created_at=NOW,
        lastly_updated_at=NOW,
    )
    return Incident(
        incident_type_id=incident_type_id,
        employee_ids=tuple(employee_ids),
        metadata=metadata,
        id=id,
    )
