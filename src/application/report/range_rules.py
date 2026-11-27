"""Precondition checks shared by the report commands."""

from datetime import date, datetime

from src.application.errors import InvalidCommandError
from src.domain.models.principal import Principal

MAX_DAILY_RANGE_DAYS = 92
MAX_TURNOVER_MONTHS = 24


def check_principal(principal: object) -> None:
    if not isinstance(principal, Principal):
        raise InvalidCommandError("principal is required")


def check_date(name: str, value: object) -> None:
    if not isinstance(value, date) or isinstance(value, datetime):
        raise InvalidCommandError(f"{name} is required and must be a date")


def check_subsidiary_id(value: object) -> None:
    if value is not None and (
        not isinstance(value, int) or isinstance(value, bool) or value < 1
    ):
        raise InvalidCommandError("subsidiary_id must be a positive integer")


def check_order(date_from: date, date_to: date) -> None:
    if date_to < date_from:
        raise InvalidCommandError("date_to must not be before date_from")


def check_max_days(date_from: date, date_to: date, max_days: int) -> None:
    if (date_to - date_from).days > max_days:
        raise InvalidCommandError(f"the range must be at most {max_days} days")
