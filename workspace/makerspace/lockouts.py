"""Supervisor maintenance windows for shop machines.

A maintenance window takes a machine out of service for a stretch of
time. Sessions that overlap the window are cancelled when the window
is recorded, and the window itself stays on the calendar so staff can
see why the machine was unavailable."""
from decimal import Decimal

from django.db import transaction

from .models import Booking, Lockout
from .money import format_money
from .presenters import lockout_row


def overlapping_bookings(machine, start, end):
    """Active sessions on a machine that overlap a time window."""
    return list(
        Booking.objects.filter(
            machine=machine,
            status="active",
            start_ts__lt=end,
            end_ts__gt=start,
        )
        .select_related("member")
        .order_by("id")
    )


def preview_lockout(machine, start, end):
    """Sessions a maintenance window would displace, without writing."""
    affected = overlapping_bookings(machine, start, end)
    return {
        "machine_id": machine.id,
        "machine": machine.name,
        "start_ts": start.isoformat(),
        "end_ts": end.isoformat(),
        "affected_booking_ids": [booking.id for booking in affected],
        "affected_members": sorted({booking.member.name for booking in affected}),
        "recorded_charges": format_money(
            sum((booking.credits_charged for booking in affected), Decimal("0.00"))
        ),
    }


def lockout_history(machine=None, limit=25):
    """Recorded maintenance windows, most recent first."""
    rows = Lockout.objects.select_related("machine").order_by("-start_ts", "-id")
    if machine is not None:
        rows = rows.filter(machine=machine)
    return [lockout_row(lockout) for lockout in rows[:limit]]


def apply_lockout(machine, start, end, reason, supervisor):
    """Record a maintenance window and cancel overlapping sessions."""
    with transaction.atomic():
        lockout = Lockout.objects.create(
            machine=machine,
            start_ts=start,
            end_ts=end,
            reason=reason,
            supervisor=supervisor,
        )
        affected = list(
            Booking.objects.filter(
                machine=machine,
                status="active",
                start_ts__lt=end,
                end_ts__gt=start,
            ).order_by("id")
        )
        for booking in affected:
            booking.status = "cancelled"
            booking.save(update_fields=["status"])
        return lockout, affected, Decimal("0.00")
