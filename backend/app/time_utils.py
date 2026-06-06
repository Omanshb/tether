"""Practice calendar in APP_TIMEZONE; store/compare instants as naive UTC."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.config import settings


def app_tz() -> ZoneInfo:
    return ZoneInfo(settings.APP_TIMEZONE)


def naive_utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def et_calendar_day_bounds_utc(
    now_naive_utc: datetime | None = None,
) -> tuple[datetime, datetime]:
    """
    Start of "today" in the app timezone and start of the next local day,
    both as naive UTC (for Mongo queries: scheduled_for >= start AND < next).
    """
    now_naive_utc = now_naive_utc or naive_utc_now()
    aware_utc = now_naive_utc.replace(tzinfo=timezone.utc)
    local = aware_utc.astimezone(app_tz())
    start_local = local.replace(hour=0, minute=0, second=0, microsecond=0)
    next_local = start_local + timedelta(days=1)
    return (
        start_local.astimezone(timezone.utc).replace(tzinfo=None),
        next_local.astimezone(timezone.utc).replace(tzinfo=None),
    )


def et_week_sunday_bounds_utc(
    now_naive_utc: datetime | None = None,
) -> tuple[datetime, datetime]:
    """
    Sunday 00:00 through next Sunday 00:00 in the app timezone, as naive UTC.
    Matches a Sunday-start week in US Eastern wall time.
    """
    now_naive_utc = now_naive_utc or naive_utc_now()
    aware_utc = now_naive_utc.replace(tzinfo=timezone.utc)
    local = aware_utc.astimezone(app_tz())
    wd = local.weekday()  # Monday=0 .. Sunday=6
    days_since_sunday = (wd + 1) % 7
    week_start_local = (local - timedelta(days=days_since_sunday)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    week_end_local = week_start_local + timedelta(days=7)
    return (
        week_start_local.astimezone(timezone.utc).replace(tzinfo=None),
        week_end_local.astimezone(timezone.utc).replace(tzinfo=None),
    )
