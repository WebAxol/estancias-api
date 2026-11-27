from dataclasses import dataclass
from datetime import date

from src.application.report.range_rules import (
    check_date,
    check_order,
    check_principal,
    check_subsidiary_id,
)
from src.domain.models.principal import Principal


@dataclass(frozen=True)
class PersonnelChangesReportCommand:
    """Range and site filter of the personnel changes report, plus the caller asking.

    `date_from` and `date_to` are required and both included.
    """

    principal: Principal
    date_from: date
    date_to: date
    subsidiary_id: int | None = None

    def __post_init__(self) -> None:
        check_principal(self.principal)
        check_date("date_from", self.date_from)
        check_date("date_to", self.date_to)
        check_order(self.date_from, self.date_to)
        check_subsidiary_id(self.subsidiary_id)
