"""Calendar shaping for the schedule page and the day agenda.

The shop opens at eight in the morning and closes at eight in the
evening. These helpers turn booking rows into the day grid staff read
at the desk, and into the plain agenda list the API returns for one
machine on one date."""
from datetime import datetime, time, timedelta, timezone as dt_timezone

from .models import Booking, Lockout, Machine
from .presenters import booking_row_with_names, lockout_row

OPEN_HOUR = 8
CLOSE_HOUR = 20
SLOT_MINUTES = 30


def day_bounds(day):
    """UTC start and end datetimes covering one calendar date."""
    start = datetime.combine(day, time.min, tzinfo=dt_timezone.utc)
    return start, start + timedelta(days=1)


def parse_day(raw):
    """Parse a YYYY-MM-DD query value into a date."""
    try:
        return datetime.strptime(str(raw), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        raise ValueError("date must use YYYY-MM-DD") from None


def agenda_for_machine(machine, day):
    """Active sessions and maintenance windows for one machine day."""
    start, end = day_bounds(day)
    bookings = (
        Booking.objects.filter(
            machine=machine,
            status="active",
            start_ts__lt=end,
            end_ts__gt=start,
        )
        .select_related("member")
        .order_by("start_ts", "id")
    )
    lockouts = Lockout.objects.filter(
        machine=machine, start_ts__lt=end, end_ts__gt=start
    ).order_by("start_ts", "id")
    return {
        "machine_id": machine.id,
        "machine": machine.name,
        "date": day.isoformat(),
        "bookings": [booking_row_with_names(booking) for booking in bookings],
        "lockouts": [lockout_row(lockout) for lockout in lockouts],
    }


def shop_agenda(day):
    """Agenda rows for every machine, in catalog order."""
    return [agenda_for_machine(machine, day) for machine in Machine.objects.all()]


def slot_starts(day):
    """Half hour start times across the shop day."""
    cursor = datetime.combine(day, time(OPEN_HOUR, 0), tzinfo=dt_timezone.utc)
    close = datetime.combine(day, time(CLOSE_HOUR, 0), tzinfo=dt_timezone.utc)
    slots = []
    while cursor < close:
        slots.append(cursor)
        cursor += timedelta(minutes=SLOT_MINUTES)
    return slots


def booked_minutes_on(machine, day):
    """Minutes of active sessions clipped to one calendar day."""
    start, end = day_bounds(day)
    total = 0
    bookings = Booking.objects.filter(
        machine=machine, status="active", start_ts__lt=end, end_ts__gt=start
    )
    for booking in bookings:
        clipped_start = max(booking.start_ts, start)
        clipped_end = min(booking.end_ts, end)
        if clipped_end > clipped_start:
            total += int((clipped_end - clipped_start).total_seconds() // 60)
    return total


def free_gaps(machine, day, minimum_minutes=30):
    """Open stretches between the day sessions on one machine.

    Gaps are measured inside opening hours and only stretches long
    enough for a useful session are returned, which is what staff
    scan when a member asks what is still open today."""
    day_start, day_end = day_bounds(day)
    open_at = day_start + timedelta(hours=OPEN_HOUR)
    close_at = day_start + timedelta(hours=CLOSE_HOUR)
    busy = []
    bookings = Booking.objects.filter(
        machine=machine,
        status="active",
        start_ts__lt=close_at,
        end_ts__gt=open_at,
    ).order_by("start_ts")
    for booking in bookings:
        busy.append((max(booking.start_ts, open_at), min(booking.end_ts, close_at)))
    for lockout in Lockout.objects.filter(
        machine=machine, start_ts__lt=close_at, end_ts__gt=open_at
    ):
        busy.append((max(lockout.start_ts, open_at), min(lockout.end_ts, close_at)))
    busy.sort()
    gaps = []
    cursor = open_at
    for busy_start, busy_end in busy:
        if busy_start > cursor:
            minutes = int((busy_start - cursor).total_seconds() // 60)
            if minutes >= minimum_minutes:
                gaps.append(
                    {
                        "start_ts": cursor.isoformat(),
                        "end_ts": busy_start.isoformat(),
                        "minutes": minutes,
                    }
                )
        cursor = max(cursor, busy_end)
    if close_at > cursor:
        minutes = int((close_at - cursor).total_seconds() // 60)
        if minutes >= minimum_minutes:
            gaps.append(
                {
                    "start_ts": cursor.isoformat(),
                    "end_ts": close_at.isoformat(),
                    "minutes": minutes,
                }
            )
    return gaps


def upcoming_sessions(limit=25, now=None):
    """Next active sessions across the shop, soonest first."""
    from django.utils import timezone

    now = now or timezone.now()
    bookings = (
        Booking.objects.filter(status="active", end_ts__gte=now)
        .select_related("machine", "member")
        .order_by("start_ts", "id")[:limit]
    )
    return [booking_row_with_names(booking) for booking in bookings]
