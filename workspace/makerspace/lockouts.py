"""Supervisor maintenance lockouts: baseline version.

Baseline behaviour (the bug the task asks the solver to fix):
  * Overlapping bookings are cancelled, but no credit is refunded
    and no outbox notice row is written. Members lose the money
    they paid for a slot the shop took away.

The reference implementation makes the cascade atomic, refunds the
exact Decimal(8, 2) charge (0.00 drift) and writes one deterministic
outbox row per cancelled booking.
"""
from decimal import Decimal

from django.db import transaction

from .models import Booking, Lockout


def apply_lockout(machine, start, end, reason, supervisor):
    """Cancel overlapping bookings. Baseline: no refunds, no outbox."""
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
