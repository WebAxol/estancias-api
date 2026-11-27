from psycopg_pool import ConnectionPool
from src.domain.models.catalog import CatalogItem, CatalogKind
from src.domain.models.role_name import RoleName
from src.domain.ports.catalog_query import CatalogQuery
class PostgresCatalogQuery(CatalogQuery):
    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool
    def list(self, kind: CatalogKind) -> list[CatalogItem]:
        if kind is CatalogKind.ROLES:
            sql = "SELECT id, name, description FROM Role WHERE name = ANY(%s) ORDER BY id"
            params: tuple = ([r.value for r in RoleName],)
        elif kind is CatalogKind.PERSONNEL_TYPES:
            sql = "SELECT id, name, description FROM PersonnelType ORDER BY id"
            params = ()
        elif kind is CatalogKind.INCIDENT_TYPES:
            sql = "SELECT id, name, description FROM IncidentType ORDER BY id"
            params = ()
        else:
            raise ValueError(f"unsupported catalog kind: {kind}")
        with self._pool.connection() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [CatalogItem(id=r[0], name=r[1], description=r[2]) for r in rows]
