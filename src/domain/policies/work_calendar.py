from datetime import date, datetime, time
from zoneinfo import ZoneInfo


def _local(moment: datetime, tz: str) -> datetime:
    if moment.tzinfo is None:
        raise ValueError("moment must be timezone-aware")
    return moment.astimezone(ZoneInfo(tz))


def work_date(occurred_at: datetime, tz: str) -> date:
    """Calendar day of `occurred_at` in the site's time zone."""
    return _local(occurred_at, tz).date()


def local_time(occurred_at: datetime, tz: str) -> time:
    """Wall-clock time of `occurred_at` in the site's time zone, without zone."""
    return _local(occurred_at, tz).time().replace(tzinfo=None)


def today(now: datetime, tz: str) -> date:
    return work_date(now, tz)
