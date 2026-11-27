from psycopg_pool import ConnectionPool

from src.domain.models.employee import (
    DayOfWeek,
    RecordMetadata,
    Schedule,
    ScheduleDay,
)
from src.domain.ports.schedule_repository import ScheduleRepository


class PostgresScheduleRepository(ScheduleRepository):
    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def list_all(self) -> list[Schedule]:
        with self._pool.connection() as conn:
            heads = conn.execute(
                """
                SELECT s.id, s.name, m.id, m.created_by, m.lastly_updated_by,
                       m.created_at, m.lastly_updated_at, m.active
                FROM Schedule s
                JOIN RecordMetadata m ON m.id = s.record_meta_id
                WHERE m.active
                ORDER BY s.id
                """
            ).fetchall()
            day_rows = conn.execute(
                "SELECT scheduleId, day::text, entry_time, exit_time FROM ScheduleDay ORDER BY day"
            ).fetchall()
        days: dict[int, list[ScheduleDay]] = {}
        for sid, d, e, x in day_rows:
            days.setdefault(sid, []).append(
                ScheduleDay(day=DayOfWeek(d), entry_time=e, exit_time=x)
            )
        return [
            Schedule(
                id=h[0],
                name=h[1],
                metadata=RecordMetadata(
                    id=h[2],
                    created_by=h[3],
                    lastly_updated_by=h[4],
                    created_at=h[5],
                    lastly_updated_at=h[6],
                    active=h[7],
                ),
                days=tuple(days.get(h[0], ())),
            )
            for h in heads
        ]
    def find_by_id(self, schedule_id: int) -> Schedule | None:
        with self._pool.connection() as conn:
            head = conn.execute(
                """
                SELECT s.id, s.name, m.id, m.created_by, m.lastly_updated_by,
                       m.created_at, m.lastly_updated_at, m.active
                FROM Schedule s
                JOIN RecordMetadata m ON m.id = s.record_meta_id
                WHERE s.id = %s
                """,
                (schedule_id,),
            ).fetchone()
            if head is None:
                return None
            days = conn.execute(
                """
                SELECT day::text, entry_time, exit_time
                FROM ScheduleDay WHERE scheduleId = %s ORDER BY day
                """,
                (schedule_id,),
            ).fetchall()
        return Schedule(
            id=head[0],
            name=head[1],
            metadata=RecordMetadata(
                id=head[2],
                created_by=head[3],
                lastly_updated_by=head[4],
                created_at=head[5],
                lastly_updated_at=head[6],
                active=head[7],
            ),
            days=tuple(
                ScheduleDay(day=DayOfWeek(d), entry_time=e, exit_time=x)
                for d, e, x in days
            ),
        )
