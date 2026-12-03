from dataclasses import dataclass


@dataclass(frozen=True)
class ManagerSummary:
    """The Manager of a subsidiary: id, name and email."""

    id: int
    name: str
    email: str
