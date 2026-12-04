"""Schedule maths (design 4.7). All instants are timezone-aware."""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo


def zone(name: str) -> ZoneInfo:
    return ZoneInfo(name)


def _local_candidate(day: date, at: time, tz: ZoneInfo) -> datetime:
    """Wall-clock ``day at`` in ``tz`` as an aware datetime.

    A time that does not exist (spring-forward gap) moves to the equivalent instant after the gap.
    """
    candidate = datetime.combine(day, at.replace(tzinfo=None), tzinfo=tz)
    normalised = candidate.astimezone(UTC).astimezone(tz)
    return normalised if normalised.replace(tzinfo=None) != candidate.replace(tzinfo=None) else candidate


def latest_occurrence(weekday: int, send_time: time, tz_name: str, now: datetime) -> datetime:
    """Most recent scheduled instant at or before ``now`` (returned in UTC)."""
    tz = zone(tz_name)
    local_now = now.astimezone(tz)
    for back in range(0, 8):
        day = local_now.date() - timedelta(days=back)
        if day.weekday() != weekday:
            continue
        candidate = _local_candidate(day, send_time, tz)
        if candidate <= local_now:
            return candidate.astimezone(UTC)
    raise ValueError("no occurrence found")  # unreachable: every weekday occurs within 8 days


def iso_week_of(instant: datetime, tz_name: str) -> tuple[int, int]:
    iso = instant.astimezone(zone(tz_name)).isocalendar()
    return iso.year, iso.week


def current_iso_week(tz_name: str, now: datetime) -> tuple[int, int]:
    return iso_week_of(now, tz_name)


def valid_iso_week(iso_year: int, iso_week: int) -> bool:
    try:
        date.fromisocalendar(iso_year, iso_week, 1)
    except ValueError:
        return False
    return True
