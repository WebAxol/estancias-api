from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class RoomCoverage:
    """Staffing of one room on one work date, computed from counts.

    `assigned` is the number of active employees of the room, `absent` those
    marked ABSENT and `present` those marked ON_TIME or LATE.
    """

    required: int
    assigned: int
    absent: int
    present: int

    @property
    def available(self) -> int:
        return self.assigned - self.absent

    @property
    def below_minimum(self) -> bool:
        return self.required > 0 and self.available < self.required


@dataclass(frozen=True)
class SiteCoverage:
    """Staffing of one site on one work date: the sum of its rooms.

    `work_date` is the date the counts belong to. It is None only in values built
    without a date.
    """

    subsidiary_id: int
    name: str
    rooms: tuple[RoomCoverage, ...]
    work_date: date | None = None

    @property
    def required(self) -> int:
        return sum(r.required for r in self.rooms)

    @property
    def assigned(self) -> int:
        return sum(r.assigned for r in self.rooms)

    @property
    def absent(self) -> int:
        return sum(r.absent for r in self.rooms)

    @property
    def present(self) -> int:
        return sum(r.present for r in self.rooms)

    @property
    def rooms_below_minimum(self) -> int:
        return sum(1 for r in self.rooms if r.below_minimum)

    @property
    def complete(self) -> bool:
        return self.rooms_below_minimum == 0
