"""Activity feed assembled from bookings, lockouts, and notices.

Staff use the feed at shift change to see what moved in the shop:
sessions booked, sessions cancelled by maintenance, and refund
notices written. Each entry carries a plain summary sentence so the
feed reads well without opening the underlying records."""
from .models import Booking, Lockout, Outbox
from .money import format_money


def _booking_entry(booking):
    verb = "booked" if booking.status == "active" else "cancelled"
    return {
        "at": booking.created_at.isoformat() if booking.created_at else None,
        "type": f"booking_{verb}",
        "summary": (
            f"{booking.member.name} {verb} {booking.machine.name} "
            f"for {booking.start_ts:%Y-%m-%d %H:%M} UTC"
        ),
        "booking_id": booking.id,
        "machine_id": booking.machine_id,
        "member_id": booking.member_id,
    }


def _lockout_entry(lockout):
    return {
        "at": lockout.created_at.isoformat() if lockout.created_at else None,
        "type": "lockout_created",
        "summary": (
            f"{lockout.supervisor} scheduled maintenance on "
            f"{lockout.machine.name}: {lockout.reason}"
        ),
        "lockout_id": lockout.id,
        "machine_id": lockout.machine_id,
    }


def _notice_entry(row):
    payload = row.payload or {}
    refund = payload.get("refund")
    detail = f" of {format_money(refund)} credits" if refund else ""
    return {
        "at": row.created_at.isoformat() if row.created_at else None,
        "type": f"notice_{row.kind}",
        "summary": f"Notice {row.kind}{detail} for member {row.member_id}",
        "notice_id": row.id,
        "booking_id": row.booking_id,
        "member_id": row.member_id,
    }


def activity_feed(limit=50):
    """Merged recent activity, newest first."""
    entries = []
    bookings = (
        Booking.objects.select_related("machine", "member")
        .order_by("-id")[:limit]
    )
    entries.extend(_booking_entry(booking) for booking in bookings)
    lockouts = Lockout.objects.select_related("machine").order_by("-id")[:limit]
    entries.extend(_lockout_entry(lockout) for lockout in lockouts)
    notices = Outbox.objects.all().order_by("-id")[:limit]
    entries.extend(_notice_entry(row) for row in notices)
    entries.sort(key=lambda entry: entry["at"] or "", reverse=True)
    return entries[:limit]


def activity_summary(limit=200):
    """Counts by entry type across the recent feed window."""
    counts = {}
    for entry in activity_feed(limit=limit):
        counts[entry["type"]] = counts.get(entry["type"], 0) + 1
    return {"window": limit, "by_type": dict(sorted(counts.items()))}
