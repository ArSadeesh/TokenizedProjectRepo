"""UTC helpers. Everything is keyed on UTC so the November clock change
does not matter."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from .config import EXPIRY_HOUR_UTC, TWAP_MINUTES, WINDOW_MINUTES

UTC = timezone.utc


def expiry(day: date) -> datetime:
    """08:00 UTC on the given day."""
    return datetime(day.year, day.month, day.day, EXPIRY_HOUR_UTC, tzinfo=UTC)


def window(day: date) -> tuple[datetime, datetime]:
    """The hour we record: 07:00 to 08:00 UTC."""
    end = expiry(day)
    return end - timedelta(minutes=WINDOW_MINUTES), end


def twap_start(day: date) -> datetime:
    return expiry(day) - timedelta(minutes=TWAP_MINUTES)


def to_ms(ts: datetime) -> int:
    return int(ts.timestamp() * 1000)


def from_ms(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=UTC)


def parse_iso(text: str) -> datetime:
    """Parse Kalshi's ISO timestamps ('2026-10-16T08:00:00Z')."""
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(UTC)


def now_ms() -> int:
    return to_ms(datetime.now(tz=UTC))


def seconds_to_expiry(ts: datetime) -> float:
    day = ts.astimezone(UTC).date()
    return (expiry(day) - ts).total_seconds()
