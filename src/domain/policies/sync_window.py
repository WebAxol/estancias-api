from datetime import datetime, timedelta

MAX_AGE = timedelta(days=7)
MAX_SKEW = timedelta(minutes=5)


def accepts_occurred_at(
    occurred_at: datetime,
    now: datetime,
    max_age: timedelta = MAX_AGE,
    max_skew: timedelta = MAX_SKEW,
) -> bool:
    """True when `occurred_at` is at most `max_age` in the past and `max_skew` ahead of `now`."""
    return now - max_age <= occurred_at <= now + max_skew
