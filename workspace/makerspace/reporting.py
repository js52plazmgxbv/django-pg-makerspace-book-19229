"""Shop reporting: utilization, revenue, and material usage.

Reports read the booking ledger as it stands. Cancelled bookings are
counted separately from active ones everywhere, because a cancelled
session tells staff about demand that the shop could not serve while
an active session tells them about load the shop actually carried."""
from datetime import timedelta

from django.db.models import Count, Sum
from django.utils import timezone

from .models import Booking, ConsumableLine, Lockout, Machine, Outbox
from .money import format_money, percentage, sum_money
from .presenters import lockout_row


def _window(days, now=None):
    now = now or timezone.now()
    return now - timedelta(days=days), now


def utilization_report(days=30, now=None):
    """Booked minutes and session counts per machine over a window."""
    start, end = _window(days, now)
    bookings = Booking.objects.filter(
        status="active", start_ts__gte=start, start_ts__lt=end
    ).select_related("machine")
    per_machine = {}
    for booking in bookings:
        row = per_machine.setdefault(
            booking.machine_id,
            {
                "machine_id": booking.machine_id,
                "machine": booking.machine.name,
                "kind": booking.machine.kind,
                "sessions": 0,
                "booked_minutes": 0,
                "credits_charged": [],
            },
        )
        row["sessions"] += 1
        row["booked_minutes"] += int(
            (booking.end_ts - booking.start_ts).total_seconds() // 60
        )
        row["credits_charged"].append(booking.credits_charged)
    open_minutes = max(days, 1) * 12 * 60
    report = []
    for row in per_machine.values():
        report.append(
            {
                "machine_id": row["machine_id"],
                "machine": row["machine"],
                "kind": row["kind"],
                "sessions": row["sessions"],
                "booked_minutes": row["booked_minutes"],
                "utilization_share": str(
                    percentage(row["booked_minutes"], open_minutes)
                ),
                "credits_charged": format_money(sum_money(row["credits_charged"])),
            }
        )
    report.sort(key=lambda item: (-item["booked_minutes"], item["machine_id"]))
    return {
        "window_days": days,
        "window_start": start.isoformat(),
        "window_end": end.isoformat(),
        "machines": report,
    }


def revenue_report(days=30, now=None):
    """Credit and material totals for sessions starting in a window."""
    start, end = _window(days, now)
    bookings = Booking.objects.filter(start_ts__gte=start, start_ts__lt=end)
    active = bookings.filter(status="active")
    cancelled = bookings.filter(status="cancelled")
    active_totals = active.aggregate(
        charged=Sum("credits_charged"), materials=Sum("material_total")
    )
    return {
        "window_days": days,
        "active_sessions": active.count(),
        "cancelled_sessions": cancelled.count(),
        "credits_charged": format_money(active_totals["charged"] or 0),
        "material_total": format_money(active_totals["materials"] or 0),
        "cancelled_credits": format_money(
            cancelled.aggregate(total=Sum("credits_charged"))["total"] or 0
        ),
    }


def material_usage(limit=20):
    """Consumable quantities and value recorded against bookings."""
    rows = (
        ConsumableLine.objects.values("consumable_id", "consumable__name")
        .annotate(quantity=Sum("quantity"), value=Sum("line_total"), lines=Count("id"))
        .order_by("-quantity", "consumable_id")[:limit]
    )
    return [
        {
            "consumable_id": row["consumable_id"],
            "name": row["consumable__name"],
            "quantity": row["quantity"] or 0,
            "lines": row["lines"],
            "value": format_money(row["value"] or 0),
        }
        for row in rows
    ]


def lockout_report(limit=20):
    """Recent maintenance windows with the sessions each one displaced."""
    rows = []
    lockouts = (
        Lockout.objects.select_related("machine").order_by("-start_ts", "-id")[:limit]
    )
    for lockout in lockouts:
        notices = sum(
            1
            for row in Outbox.objects.filter(kind="lockout_refund")
            if (row.payload or {}).get("lockout_id") == lockout.id
        )
        row = lockout_row(lockout)
        row["refund_notices"] = notices
        rows.append(row)
    return rows


def daily_load(days=14, now=None):
    """Active sessions per calendar day, oldest first."""
    start, end = _window(days, now)
    counts = {}
    bookings = Booking.objects.filter(
        status="active", start_ts__gte=start, start_ts__lt=end
    )
    for start_ts in bookings.values_list("start_ts", flat=True):
        key = start_ts.date().isoformat()
        counts[key] = counts.get(key, 0) + 1
    series = []
    cursor = start.date()
    while cursor <= end.date():
        series.append({"date": cursor.isoformat(), "sessions": counts.get(cursor.isoformat(), 0)})
        cursor += timedelta(days=1)
    return series


def shop_overview(now=None):
    """One payload for the dashboard: load, revenue, and notices."""
    return {
        "machines": Machine.objects.count(),
        "active_bookings": Booking.objects.filter(status="active").count(),
        "revenue_30d": revenue_report(days=30, now=now),
        "top_materials": material_usage(limit=5),
        "recent_lockouts": lockout_report(limit=5),
        "outbox_rows": Outbox.objects.count(),
    }
