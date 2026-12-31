"""Behavior tests for the supervisor lockout cascade.

A lockout must atomically cancel every overlapping booking, refund
each exact Decimal(8, 2) charge (0.00 drift), and write exactly one
deterministic outbox row per cancelled booking.
"""
from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from makerspace.models import Badge, Booking, Machine, Member, Outbox

UTC = dt_timezone.utc


def _ts(year, month, day, hour, minute=0):
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


class LockoutApiTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.machine = Machine.objects.create(
            name="Laser Cutter Test", kind="laser", tier=2, cooldown_minutes=30,
            hourly_rate="12.00", status="available",
        )
        self.other = Machine.objects.create(
            name="Printer Other", kind="printer", tier=1, cooldown_minutes=15,
            hourly_rate="6.00", status="available",
        )
        self.member = Member.objects.create(
            name="Member Lock", email="lock@example.invalid", credits="120.00")
        Badge.objects.create(
            member=self.member, tier=2,
            issued_at=_ts(2026, 1, 1, 0), expires_at=_ts(2029, 1, 1, 0), active=True)
        self.bookings = []
        for day_hour in [(9, 10), (11, 12), (13, 14)]:
            start = _ts(2026, 3, 4, day_hour[0])
            end = _ts(2026, 3, 4, day_hour[1])
            booking = Booking.objects.create(
                machine=self.machine, member=self.member,
                start_ts=start, end_ts=end,
                blocked_until=end + timedelta(minutes=30),
                status="active", credits_charged=Decimal("12.00"),
            )
            self.bookings.append(booking)
        # A booking on another machine must survive the lockout.
        self.survivor = Booking.objects.create(
            machine=self.other, member=self.member,
            start_ts=_ts(2026, 3, 4, 10), end_ts=_ts(2026, 3, 4, 11),
            blocked_until=_ts(2026, 3, 4, 11, 15),
            status="active", credits_charged=Decimal("6.00"),
        )
        self.member.refresh_from_db()

    def test_lockout_refunds_exact_and_writes_one_outbox_row_each(self):
        before = self.member.credits
        resp = self.client.post(
            "/api/v1/lockouts/",
            {
                "machine_id": self.machine.id,
                "start_ts": _ts(2026, 3, 4, 8).isoformat(),
                "end_ts": _ts(2026, 3, 4, 15).isoformat(),
                "reason": "Laser tube replacement",
                "supervisor": "Supervisor One",
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 201, resp.content)
        data = resp.json()
        self.assertEqual(len(data["cancelled_booking_ids"]), 3)
        self.assertEqual(data["total_refund"], "36.00")

        for booking in self.bookings:
            booking.refresh_from_db()
            self.assertEqual(booking.status, "cancelled")
        self.survivor.refresh_from_db()
        self.assertEqual(self.survivor.status, "active")

        # Exact refund: 3 x 12.00 returned, zero drift.
        self.member.refresh_from_db()
        self.assertEqual(self.member.credits, before + Decimal("36.00"))
        refunded = Outbox.objects.filter(kind="lockout_refund")
        self.assertEqual(refunded.count(), 3)
        total = sum(
            (Decimal(str(row.payload["refund"])) for row in refunded),
            Decimal("0.00"),
        )
        self.assertEqual(total, Decimal("36.00"))
        # Deterministic 1:1 rows, ordered by booking id.
        self.assertEqual(
            [row.booking_id for row in refunded.order_by("id")],
            sorted(b.id for b in self.bookings),
        )
        self.assertEqual(
            {row.payload["lockout_id"] for row in refunded}, {data["id"]})

    def test_lockout_atomic_rollback_on_outbox_failure(self):
        # Fault injection stays at the documented surface: the HTTP
        # lockout endpoint plus the Outbox model layer. Where the
        # implementation keeps its logic is its own business.
        from unittest.mock import patch

        from django.db.models.signals import pre_save

        from makerspace.models import Lockout

        before = self.member.credits
        saves = {"n": 0}

        def fail_second_outbox_save(sender, instance, **kwargs):
            saves["n"] += 1
            if saves["n"] >= 2:
                raise RuntimeError("outbox write failed")

        def fail_bulk_create(*args, **kwargs):
            raise RuntimeError("outbox write failed")

        self.client.raise_request_exception = False
        pre_save.connect(fail_second_outbox_save, sender=Outbox,
                         dispatch_uid="lockout-rollback-probe")
        try:
            with patch.object(Outbox.objects, "bulk_create",
                              side_effect=fail_bulk_create):
                resp = self.client.post(
                    "/api/v1/lockouts/",
                    {
                        "machine_id": self.machine.id,
                        "start_ts": _ts(2026, 3, 4, 8).isoformat(),
                        "end_ts": _ts(2026, 3, 4, 15).isoformat(),
                        "reason": "Laser tube replacement",
                        "supervisor": "Supervisor One",
                    },
                    format="json",
                )
        finally:
            pre_save.disconnect(fail_second_outbox_save, sender=Outbox,
                                dispatch_uid="lockout-rollback-probe")
        self.assertEqual(resp.status_code, 500, resp.content)
        for booking in self.bookings:
            booking.refresh_from_db()
            self.assertEqual(booking.status, "active")
        self.survivor.refresh_from_db()
        self.assertEqual(self.survivor.status, "active")
        self.member.refresh_from_db()
        self.assertEqual(self.member.credits, before)
        self.assertEqual(Outbox.objects.filter(kind="lockout_refund").count(), 0)
        self.assertEqual(Lockout.objects.count(), 0)

    def test_lockout_with_no_overlap_cancels_nothing(self):
        resp = self.client.post(
            "/api/v1/lockouts/",
            {
                "machine_id": self.machine.id,
                "start_ts": _ts(2026, 3, 5, 8).isoformat(),
                "end_ts": _ts(2026, 3, 5, 9).isoformat(),
                "reason": "Cleaning",
                "supervisor": "Supervisor One",
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(resp.json()["cancelled_booking_ids"], [])
        self.assertEqual(resp.json()["total_refund"], "0.00")
        self.assertEqual(Outbox.objects.filter(kind="lockout_refund").count(), 0)
