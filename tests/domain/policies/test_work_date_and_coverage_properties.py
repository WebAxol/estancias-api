"""Properties 4 and 5 (design: Correctness Properties)."""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from hypothesis import given, strategies as st

from src.domain.models.coverage import RoomCoverage, SiteCoverage
from src.domain.policies import work_calendar

ZONES = ["America/Mexico_City", "America/Tijuana", "America/Cancun", "UTC", "Asia/Tokyo"]
zones = st.sampled_from(ZONES)
days = st.dates(min_value=date(2020, 1, 1), max_value=date(2035, 12, 31))


@given(
    zones,
    st.datetimes(
        min_value=datetime(2020, 1, 2),
        max_value=datetime(2035, 12, 30),
        timezones=st.sampled_from([timezone.utc, timezone(timedelta(hours=-6)), timezone(timedelta(hours=9))]),
    ),
)
def test_work_date_is_local_calendar_date(tz, instant):
    """**Validates: Requirements 6.7, 12.7**"""
    expected = instant.astimezone(ZoneInfo(tz)).date()
    assert work_calendar.work_date(instant, tz) == expected


@given(days, st.times(min_value=time(18, 0), max_value=time(23, 59, 59)))
def test_evening_in_mexico_city_keeps_the_local_date(day, evening):
    """**Validates: Requirements 6.7, 12.7**"""
    tz = ZoneInfo("America/Mexico_City")
    late = datetime.combine(day, evening, tzinfo=tz)
    morning = datetime.combine(day, time(8, 0), tzinfo=tz)
    assert work_calendar.work_date(late, "America/Mexico_City") == work_calendar.work_date(
        morning, "America/Mexico_City"
    ) == day


counts = st.integers(min_value=0, max_value=30)


@st.composite
def rooms(draw):
    assigned = draw(counts)
    absent = draw(st.integers(min_value=0, max_value=assigned))
    present = draw(st.integers(min_value=0, max_value=assigned - absent))
    return RoomCoverage(required=draw(counts), assigned=assigned, absent=absent, present=present)


@given(rooms())
def test_below_minimum_definition(room):
    """**Validates: Requirements 8.3, 8.4, 11.2**"""
    assert room.below_minimum == (room.required > 0 and room.assigned - room.absent < room.required)


@given(st.lists(rooms(), max_size=8))
def test_site_complete_iff_no_room_below_minimum(room_list):
    """**Validates: Requirements 8.3, 8.4, 11.2**"""
    site = SiteCoverage(subsidiary_id=1, name="S", rooms=tuple(room_list))
    assert site.complete == (not any(r.below_minimum for r in room_list))
    assert site.rooms_below_minimum == sum(r.below_minimum for r in room_list)
