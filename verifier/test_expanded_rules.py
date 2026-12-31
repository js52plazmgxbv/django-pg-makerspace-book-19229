"""Boundary tests for booking, lockout, and consumable behavior.

These sit next to the main behavior tests and press on the edges:
badge validity windows, turnaround boundaries on both tiers,
partial lockout overlap, repeated consumable lines, and the exact
credit arithmetic members see after each operation."""
from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from makerspace.models import Badge, Booking, Consumable, Machine, Member, Outbox

UTC = dt_timezone.utc


def _ts(day, hour, minute=0):
    return datetime(2026, 4, day, hour, minute, tzinfo=UTC)


class ExpandedRulesTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.tier2 = Machine.objects.create(
            name="Laser Boundary", kind="laser", tier=2, cooldown_minutes=30,
            hourly_rate="12.00", status="available",
        )
        self.tier1 = Machine.objects.create(
            name="Printer Boundary", kind="printer", tier=1, cooldown_minutes=15,
            hourly_rate="6.00", status="available",
        )
        self.member = Member.objects.create(
            name="Member Boundary", email="boundary@example.invalid",
            credits="200.00",
        )
        Badge.objects.create(
            member=self.member, tier=2,
            issued_at=datetime(2026, 1, 1, tzinfo=UTC),
            expires_at=datetime(2029, 6, 1, tzinfo=UTC), active=True,
        )
        self.inactive = Member.objects.create(
            name="Member Inactive", email="inactive@example.invalid",
            credits="200.00",
        )
        Badge.objects.create(
            member=self.inactive, tier=2,
            issued_at=datetime(2026, 1, 1, tzinfo=UTC),
            expires_at=datetime(2029, 6, 1, tzinfo=UTC), active=False,
        )
        self.future = Member.objects.create(
            name="Member Future", email="future@example.invalid",
            credits="200.00",
        )
        Badge.objects.create(
            member=self.future, tier=2,
            issued_at=datetime(2028, 1, 1, tzinfo=UTC),
            expires_at=datetime(2029, 1, 1, tzinfo=UTC), active=True,
        )
        self.filament = Consumable.objects.create(
            name="PLA filament 1kg", unit_price="22.50"
        )
        self.acrylic = Consumable.objects.create(
            name="Acrylic sheet 3mm", unit_price="11.20"
        )

    def _book(self, member, machine, start, end):
        return self.client.post(
            "/api/v1/bookings/",
            {"member_id": member.id, "machine_id": machine.id,
             "start_ts": start.isoformat(), "end_ts": end.isoformat()},
            format="json",
        )

    def test_inactive_badge_is_rejected(self):
        resp = self._book(self.inactive, self.tier2, _ts(6, 9), _ts(6, 10))
        self.assertEqual(resp.status_code, 403, resp.content)
        self.assertEqual(Booking.objects.count(), 0)
        self.inactive.refresh_from_db()
        self.assertEqual(self.inactive.credits, Decimal("200.00"))

    def test_future_badge_is_rejected(self):
        resp = self._book(self.future, self.tier2, _ts(6, 9), _ts(6, 10))
        self.assertEqual(resp.status_code, 403, resp.content)
        self.assertEqual(Booking.objects.count(), 0)

    def test_tier1_turnaround_boundary(self):
        first = self._book(self.member, self.tier1, _ts(6, 9), _ts(6, 10))
        self.assertEqual(first.status_code, 201, first.content)
        self.assertEqual(first.json()["blocked_until"], "2026-04-06T10:15:00+00:00")
        inside = self._book(self.member, self.tier1, _ts(6, 10, 14), _ts(6, 11))
        self.assertEqual(inside.status_code, 409, inside.content)
        at_edge = self._book(self.member, self.tier1, _ts(6, 10, 15), _ts(6, 11, 15))
        self.assertEqual(at_edge.status_code, 201, at_edge.content)

    def test_booking_ending_into_next_blocked_interval(self):
        first = self._book(self.member, self.tier2, _ts(7, 11), _ts(7, 12))
        self.assertEqual(first.status_code, 201, first.content)
        # A session ending at 11:00 still occupies its turnaround
        # until 11:30, which collides with the 11:00 session.
        before = self._book(self.member, self.tier2, _ts(7, 10), _ts(7, 11))
        self.assertEqual(before.status_code, 409, before.content)
        clear = self._book(self.member, self.tier2, _ts(7, 9), _ts(7, 10, 30))
        self.assertEqual(clear.status_code, 201, clear.content)
        self.assertEqual(clear.json()["blocked_until"], "2026-04-07T11:00:00+00:00")

    def test_charge_and_balance_arithmetic(self):
        resp = self._book(self.member, self.tier2, _ts(8, 9), _ts(8, 10, 30))
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(resp.json()["credits_charged"], "18.00")
        self.member.refresh_from_db()
        self.assertEqual(self.member.credits, Decimal("182.00"))
        short = self._book(self.member, self.tier1, _ts(8, 12), _ts(8, 12, 20))
        self.assertEqual(short.status_code, 201, short.content)
        self.assertEqual(short.json()["credits_charged"], "2.00")
        self.member.refresh_from_db()
        self.assertEqual(self.member.credits, Decimal("180.00"))

    def test_invalid_window_is_a_client_error(self):
        resp = self._book(self.member, self.tier2, _ts(9, 10), _ts(9, 9))
        self.assertEqual(resp.status_code, 400, resp.content)
        same = self._book(self.member, self.tier2, _ts(9, 10), _ts(9, 10))
        self.assertEqual(same.status_code, 400, same.content)
        self.assertEqual(Booking.objects.count(), 0)

    def test_consumable_lines_accumulate_across_requests(self):
        booked = self._book(self.member, self.tier2, _ts(10, 9), _ts(10, 10))
        booking_id = booked.json()["id"]
        first = self.client.post(
            f"/api/v1/bookings/{booking_id}/consumables/",
            {"lines": [{"consumable_id": self.filament.id, "quantity": 1}]},
            format="json",
        )
        self.assertEqual(first.json()["material_total"], "22.50")
        second = self.client.post(
            f"/api/v1/bookings/{booking_id}/consumables/",
            {"lines": [{"consumable_id": self.acrylic.id, "quantity": 2}]},
            format="json",
        )
        self.assertEqual(second.json()["material_total"], "44.90")
        detail = self.client.get(f"/api/v1/bookings/{booking_id}/")
        self.assertEqual(detail.json()["material_total"], "44.90")
        self.assertEqual(len(detail.json()["lines"]), 2)
        schedule = self.client.get("/schedule/")
        self.assertIn(b"44.90", schedule.content)

    def test_lockout_partial_overlap_and_survivors(self):
        rows = []
        for hour in (9, 11, 13):
            rows.append(Booking.objects.create(
                machine=self.tier2, member=self.member,
                start_ts=_ts(11, hour), end_ts=_ts(11, hour + 1),
                blocked_until=_ts(11, hour + 1, 30), status="active",
                credits_charged=Decimal("12.00"),
            ))
        resp = self.client.post(
            "/api/v1/lockouts/",
            {"machine_id": self.tier2.id,
             "start_ts": _ts(11, 10, 30).isoformat(),
             "end_ts": _ts(11, 12, 30).isoformat(),
             "reason": "Lens cleaning", "supervisor": "Supervisor Two"},
            format="json",
        )
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(resp.json()["cancelled_booking_ids"], [rows[1].id])
        self.assertEqual(resp.json()["total_refund"], "12.00")
        rows[0].refresh_from_db()
        rows[2].refresh_from_db()
        self.assertEqual(rows[0].status, "active")
        self.assertEqual(rows[2].status, "active")
        notices = Outbox.objects.filter(kind="lockout_refund")
        self.assertEqual(notices.count(), 1)
        self.assertEqual(notices.first().payload["refund"], "12.00")
        self.member.refresh_from_db()
        self.assertEqual(self.member.credits, Decimal("212.00"))

    def test_lockout_refund_uses_recorded_charge_per_booking(self):
        charges = [Decimal("7.25"), Decimal("12.00"), Decimal("19.99")]
        for index, charge in enumerate(charges):
            Booking.objects.create(
                machine=self.tier2, member=self.member,
                start_ts=_ts(12, 9 + index * 2), end_ts=_ts(12, 10 + index * 2),
                blocked_until=_ts(12, 10 + index * 2, 30), status="active",
                credits_charged=charge,
            )
        resp = self.client.post(
            "/api/v1/lockouts/",
            {"machine_id": self.tier2.id,
             "start_ts": _ts(12, 8).isoformat(), "end_ts": _ts(12, 16).isoformat(),
             "reason": "Tube swap", "supervisor": "Supervisor Three"},
            format="json",
        )
        self.assertEqual(resp.json()["total_refund"], "39.24")
        refunds = [
            Decimal(row.payload["refund"])
            for row in Outbox.objects.filter(kind="lockout_refund").order_by("id")
        ]
        self.assertEqual(refunds, charges)
        self.member.refresh_from_db()
        self.assertEqual(self.member.credits, Decimal("239.24"))

    def test_schedule_page_has_badge_banner_element(self):
        resp = self.client.get("/schedule/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b'id="badge-banner"', resp.content)
        rejected = self._book(self.inactive, self.tier2, _ts(14, 9), _ts(14, 10))
        self.assertEqual(rejected.status_code, 403, rejected.content)

    def test_cancelled_booking_frees_the_slot(self):
        booked = self._book(self.member, self.tier2, _ts(13, 9), _ts(13, 10))
        self.assertEqual(booked.status_code, 201, booked.content)
        Booking.objects.filter(pk=booked.json()["id"]).update(status="cancelled")
        again = self._book(self.member, self.tier2, _ts(13, 9), _ts(13, 10))
        self.assertEqual(again.status_code, 201, again.content)
        self.assertEqual(
            Booking.objects.filter(machine=self.tier2, status="active").count(), 1
        )

    def test_other_machine_same_time_is_fine(self):
        first = self._book(self.member, self.tier2, _ts(14, 9), _ts(14, 10))
        second = self._book(self.member, self.tier1, _ts(14, 9), _ts(14, 10))
        self.assertEqual(first.status_code, 201, first.content)
        self.assertEqual(second.status_code, 201, second.content)
        self.assertNotEqual(first.json()["id"], second.json()["id"])
        self.assertEqual(
            Booking.objects.filter(status="active").count(), 2
        )
        self.assertEqual(
            Booking.objects.filter(
                start_ts__gte=_ts(14, 0), start_ts__lt=_ts(15, 0)
            ).count(),
            2,
        )
        self.assertEqual(timedelta(minutes=30), timedelta(seconds=1800))
