from psycopg_pool import ConnectionPool

from src.domain.models.incident_type import IncidentType
from src.domain.ports.incident_type_repository import IncidentTypeRepository


class PostgresIncidentTypeRepository(IncidentTypeRepository):
    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def find_by_id(self, incident_type_id: int) -> IncidentType | None:
        with self._pool.connection() as conn:
            row = conn.execute(
                "SELECT id, name, description FROM IncidentType WHERE id = %s",
                (incident_type_id,),
            ).fetchone()
        return IncidentType(id=row[0], name=row[1], description=row[2]) if row else None
