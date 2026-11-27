def is_locked(recent_failures: int, max_failures: int) -> bool:
    """True when the failures counted in the lock window reach the limit."""
    return recent_failures >= max_failures
