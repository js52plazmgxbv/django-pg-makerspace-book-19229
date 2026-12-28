"""Booking service: baseline version.

Baseline behaviour (the bug the task asks the solver to fix):
  * No badge-certification check at all: any member can book a
    Tier-2 machine, even with a missing or expired badge.
  * Overlap is checked against [start_ts, end_ts) only, so a booking
    that starts inside the machine cooldown window is accepted.
  * blocked_until is stored as end_ts, i.e. the cooldown is ignored.

The reference implementation keeps this module's public surface
(create_booking, BadgeRequiredError, SlotConflictError) and adds the
badge gate plus the cooldown-aware exclusion.
"""
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.utils import timezone

from .models import Badge, Booking, Machine


class BadgeRequiredError(Exception):
    """Raised when the member has no valid badge for the machine tier."""


class SlotConflictError(Exception):
    """Raised when the requested slot overlaps a blocked interval."""


def _charge(machine, start, end):
    seconds = Decimal(str((end - start).total_seconds()))
    hours = seconds / Decimal("3600")
    return (hours * machine.hourly_rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def has_valid_badge(member, required_tier, now=None):
    now = now or timezone.now()
    return Badge.objects.filter(
        member=member,
        tier__gte=required_tier,
        active=True,
        issued_at__lte=now,
        expires_at__gt=now,
    ).exists()


def create_booking(member, machine, start, end):
    """Create a booking. Baseline: naive overlap check, no badge gate."""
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
