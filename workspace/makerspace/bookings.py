"""Booking service for machine sessions.

A booking charges the member credit balance at creation time and
records the interval the machine is spoken for. Staff read the same
rows back through the schedule page, the agenda endpoint, and the
member activity report, so creation keeps its bookkeeping in this
one module."""
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.utils import timezone

from .models import Badge, Booking, Machine
from .money import format_money, session_charge
from .presenters import booking_row_with_names


class BadgeRequiredError(Exception):
    """Raised when the member has no valid badge for the machine tier."""


class SlotConflictError(Exception):
    """Raised when the requested slot overlaps a blocked interval."""


def _charge(machine, start, end):
    seconds = Decimal(str((end - start).total_seconds()))
    hours = seconds / Decimal("3600")
    return (hours * machine.hourly_rate).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


def quote_booking(machine, start, end):
    """Price a session without recording it, for the booking form."""
    if end <= start:
        raise ValueError("end_ts must be after start_ts")
    minutes = int((end - start).total_seconds() // 60)
    return {
        "machine_id": machine.id,
        "machine": machine.name,
        "start_ts": start.isoformat(),
        "end_ts": end.isoformat(),
        "minutes": minutes,
        "hourly_rate": format_money(machine.hourly_rate),
        "credits_charged": format_money(
            session_charge(machine.hourly_rate, start, end)
        ),
    }


def has_valid_badge(member, required_tier, now=None):
    """Whether the member holds a current badge at the required tier."""
    now = now or timezone.now()
    return Badge.objects.filter(
        member=member,
        tier__gte=required_tier,
        active=True,
        issued_at__lte=now,
        expires_at__gt=now,
    ).exists()


def member_bookings(member, status=None, limit=50):
    """Recent bookings for one member, newest session first."""
    rows = (
        Booking.objects.filter(member=member)
        .select_related("machine")
        .order_by("-start_ts", "-id")
    )
    if status:
        rows = rows.filter(status=status)
    return [booking_row_with_names(booking) for booking in rows[:limit]]


def machine_bookings(machine, status="active", limit=50):
    """Sessions recorded against one machine, soonest first."""
    rows = (
        Booking.objects.filter(machine=machine)
        .select_related("member")
        .order_by("start_ts", "id")
    )
    if status:
        rows = rows.filter(status=status)
    return [booking_row_with_names(booking) for booking in rows[:limit]]


def create_booking(member, machine, start, end):
    """Record a booking and charge the member credit balance."""
    if end <= start:
        raise ValueError("end_ts must be after start_ts")
    with transaction.atomic():
        overlap = Booking.objects.filter(
            machine=machine,
            status="active",
            start_ts__lt=end,
            end_ts__gt=start,
        ).exists()
        if overlap:
            raise SlotConflictError("requested slot overlaps an existing booking")
        charge = _charge(machine, start, end)
        booking = Booking.objects.create(
            machine=machine,
            member=member,
            start_ts=start,
            end_ts=end,
            blocked_until=end,
            credits_charged=charge,
        )
        member.credits = (member.credits - charge).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        member.save(update_fields=["credits"])
        return booking


def cancel_booking(booking):
    """Mark one booking cancelled and return its recorded charge."""
    if booking.status == "cancelled":
        return booking.credits_charged
    booking.status = "cancelled"
    booking.save(update_fields=["status"])
    return booking.credits_charged
