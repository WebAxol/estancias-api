from dataclasses import dataclass
from datetime import date

from src.application.errors import InvalidCommandError
from src.application.report.range_rules import (
    MAX_TURNOVER_MONTHS,
    check_date,
    check_order,
    check_principal,
    check_subsidiary_id,
)
from src.domain.models.principal import Principal


@dataclass(frozen=True)
class TurnoverReportCommand:
    """Filters of the turnover report, plus the caller asking.

    `date_from` and `date_to` are both given or both absent. When absent the
    use case uses the previous calendar month. The range covers at most
    `MAX_TURNOVER_MONTHS` calendar months.
    """

    principal: Principal
    date_from: date | None = None
    date_to: date | None = None
    subsidiary_id: int | None = None

    def __post_init__(self) -> None:
        check_principal(self.principal)
        check_subsidiary_id(self.subsidiary_id)
        if (self.date_from is None) != (self.date_to is None):
            raise InvalidCommandError("date_from and date_to must be given together")
        if self.date_from is not None and self.date_to is not None:
            check_date("date_from", self.date_from)
            check_date("date_to", self.date_to)
            check_order(self.date_from, self.date_to)
            months = (
                (self.date_to.year - self.date_from.year) * 12
                + self.date_to.month
                - self.date_from.month
                + 1
            )
            if months > MAX_TURNOVER_MONTHS:
                raise InvalidCommandError(
                    f"the range must be at most {MAX_TURNOVER_MONTHS} months"
                )
