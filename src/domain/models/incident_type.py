from dataclasses import dataclass


@dataclass(frozen=True)
class IncidentType:
    """A category of incident (`IncidentType` table), such as a late arrival.

    `id` is None until the type is persisted.
    """

    name: str
    description: str | None = None
    id: int | None = None
