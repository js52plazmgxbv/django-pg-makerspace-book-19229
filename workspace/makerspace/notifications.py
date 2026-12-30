"""Outbox reading helpers for member notices.

Notice rows are written by the services that change a booking and
read back here for the staff console. Keeping the reading shape in
one module means the console, the export command, and any future
mail sender all describe a notice the same way."""
from collections import Counter

from .models import Outbox

KIND_LABELS = {
    "lockout_refund": "Maintenance refund",
    "booking_confirmation": "Booking confirmation",
    "badge_expiry": "Badge expiry reminder",
}


def notice_card(row):
    """Serialize one outbox row for console style responses."""
    payload = row.payload or {}
    return {
        "id": row.id,
        "kind": row.kind,
        "kind_label": KIND_LABELS.get(row.kind, row.kind),
        "booking_id": row.booking_id,
        "member_id": row.member_id,
        "refund": payload.get("refund"),
        "lockout_id": payload.get("lockout_id"),
        "machine_id": payload.get("machine_id"),
        "reason": payload.get("reason"),
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def recent_notices(limit=50, kind=None, member_id=None):
    """Latest notices first, optionally narrowed to one member."""
    rows = Outbox.objects.all().order_by("-id")
    if kind:
        rows = rows.filter(kind=kind)
    if member_id is not None:
        rows = rows.filter(member_id=member_id)
    return [notice_card(row) for row in rows[:limit]]


def notices_for_booking(booking_id):
    """Every notice tied to one booking, in writing order."""
    rows = Outbox.objects.filter(booking_id=booking_id).order_by("id")
    return [notice_card(row) for row in rows]


def outbox_summary():
    """Counts by kind plus the refund value waiting in the outbox."""
    kinds = Counter(Outbox.objects.values_list("kind", flat=True))
    refund_total = 0
    refund_rows = 0
    for payload in Outbox.objects.filter(kind="lockout_refund").values_list(
        "payload", flat=True
    ):
        refund_rows += 1
        try:
            refund_total += float((payload or {}).get("refund", 0))
        except (TypeError, ValueError):
            continue
    return {
        "rows": sum(kinds.values()),
        "by_kind": dict(sorted(kinds.items())),
        "refund_rows": refund_rows,
        "refund_total": f"{refund_total:.2f}",
    }


def member_digest(member_id, limit=20):
    """One member notice history grouped for the desk console."""
    cards = recent_notices(limit=limit, member_id=member_id)
    grouped = {}
    for card in cards:
        grouped.setdefault(card["kind"], []).append(card)
    return {
        "member_id": member_id,
        "notice_count": len(cards),
        "kinds": {kind: len(rows) for kind, rows in sorted(grouped.items())},
        "notices": cards,
    }


def replay_order(lockout_id):
    """Refund notices for one maintenance window in booking order.

    Staff replay these rows when a member questions a refund, so the
    order matches the order the bookings were cancelled in."""
    rows = Outbox.objects.filter(kind="lockout_refund").order_by(
        "booking_id", "id"
    )
    return [
        notice_card(row)
        for row in rows
        if (row.payload or {}).get("lockout_id") == lockout_id
    ]
