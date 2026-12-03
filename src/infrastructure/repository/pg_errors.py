"""Translate PostgreSQL integrity errors into application errors.

Adapters wrap their writes as:

    except psycopg.errors.IntegrityError as exc:
        raise translate(exc) from exc

Errors are matched by constraint name. The SQL text and the database message are
never forwarded to the caller (R18.2).
"""
import psycopg
from psycopg import errors as pg

from src.application.errors import (
    AttendanceAlreadyRecordedError,
    CapacitationAlreadyAssignedError,
    ClientUuidConflictError,
    ConflictError,
    EmailAlreadyRegisteredError,
    IntegrityRuleError,
    RoomNameTakenError,
)

_UNIQUE_ERRORS: dict[str, type[Exception]] = {
    "ux_employee_email_lower": EmailAlreadyRegisteredError,
    "employee_email_key": EmailAlreadyRegisteredError,
    "ux_assistance_employee_day": AttendanceAlreadyRecordedError,
    "ux_assistance_employee_day_exit": AttendanceAlreadyRecordedError,
    "ux_assistance_client_uuid": ClientUuidConflictError,
    "ux_incident_client_uuid": ClientUuidConflictError,
    "ux_employee_capacitation_pending": CapacitationAlreadyAssignedError,
    "uq_room_name_per_subsidiary": RoomNameTakenError,
}

_UNIQUE_MESSAGES = {
    "uq_employee_incident": "An employee can appear only once in an incident.",
}

_RULE_MESSAGES = {
    "ck_employee_termination": "The termination date cannot be before the hire date.",
    "ck_capacitation_dates": "The due date cannot be before the start date.",
    "ck_employee_capacitation_state": "The pending flag and the completion date disagree.",
    "ck_arco_resolution": "The status and the resolution date disagree.",
    "ck_room_required_personal": "The required personnel cannot be negative.",
    "ck_schedule_day_times": "The exit time must be after the entry time.",
}

# trg_employee_room and trg_employee_denied_permission_check raise a
# check_violation without a constraint name.
_TRIGGER_MESSAGES = (
    ("does not belong to subsidiary", "The room does not belong to the site."),
    ("aliases cannot be set", "Role aliases cannot be set on this site."),
    ("does not accept aliases", "This role does not accept aliases."),
    ("is not a Coordinator", "The employee is not a Coordinator."),
    ("cannot be denied", "This permission cannot be denied."),
    (
        "is not in the Coordinator role permissions",
        "The permission is not part of the Coordinator role's permissions.",
    ),
)

_DEFAULT_RULE_MESSAGE = "The data violates an integrity rule."
_FOREIGN_KEY_MESSAGE = "A referenced record does not exist."


def translate(exc: psycopg.Error) -> Exception:
    """Return the application error that matches a database error."""
    name = getattr(exc.diag, "constraint_name", None) or ""
    if isinstance(exc, pg.UniqueViolation):
        error_class = _UNIQUE_ERRORS.get(name)
        if error_class is not None:
            return error_class()
        if name in _UNIQUE_MESSAGES:
            return IntegrityRuleError(_UNIQUE_MESSAGES[name])
        return ConflictError("The request conflicts with existing data.")
    if isinstance(exc, pg.ForeignKeyViolation):
        return IntegrityRuleError(_FOREIGN_KEY_MESSAGE)
    if isinstance(exc, pg.CheckViolation):
        if name in _RULE_MESSAGES:
            return IntegrityRuleError(_RULE_MESSAGES[name])
        primary = getattr(exc.diag, "message_primary", None) or ""
        for fragment, message in _TRIGGER_MESSAGES:
            if fragment in primary:
                return IntegrityRuleError(message)
    return IntegrityRuleError(_DEFAULT_RULE_MESSAGE)
