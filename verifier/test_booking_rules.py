"""Behavior tests for booking rules: badge gate, cooldown exclusion,
parallel slot race, consumable totals, legacy catalog parity.

These tests are behavior-only: they exercise the public API and the
schedule page, never the internals of a particular implementation.
Every correct implementation must pass them; the baseline
workspace must fail them.
"""
import threading
from datetime import datetime, timedelta, timezone as dt_timezone

from django.db import connection
from django.test import TransactionTestCase
from rest_framework.test import APIClient

from makerspace.models import Badge, Booking, Consumable, Machine, Member

UTC = dt_timezone.utc


def _ts(year, month, day, hour, minute=0):
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


class BookingRulesTest(TransactionTestCase):
    def setUp(self):
        self.client = APIClient()
        self.machine = Machine.objects.create(
            name="CNC Mill Test", kind="cnc", tier=2, cooldown_minutes=30,
            hourly_rate="18.00", status="available",
        )
        self.tier1 = Machine.objects.create(
            name="Printer Test", kind="printer", tier=1, cooldown_minutes=15,
            hourly_rate="6.00", status="available",
        )
        self.good = Member.objects.create(
            name="Member Good", email="good@example.invalid", credits="120.00")
        self.expired = Member.objects.create(
            name="Member Expired", email="expired@example.invalid", credits="120.00")
        self.nobadge = Member.objects.create(
            name="Member Nobadge", email="nobadge@example.invalid", credits="120.00")
        Badge.objects.create(
            member=self.good, tier=2,
            issued_at=_ts(2026, 1, 1, 0), expires_at=_ts(2029, 1, 1, 0), active=True)
        Badge.objects.create(
            member=self.expired, tier=2,
            issued_at=_ts(2026, 1, 1, 0), expires_at=_ts(2026, 2, 1, 0), active=True)
        self.filament = Consumable.objects.create(name="PLA filament 1kg", unit_price="22.50")
        self.plywood = Consumable.objects.create(name="Plywood sheet 3mm", unit_price="8.75")

    def _book(self, member_id, machine_id, start, end):
        return self.client.post(
            "/api/v1/bookings/",
            {
                "member_id": member_id,
                "machine_id": machine_id,
                "start_ts": start.isoformat(),
                "end_ts": end.isoformat(),
            },
            format="json",
        )

    def test_valid_badge_books_201(self):
        resp = self._book(self.good.id, self.machine.id, _ts(2026, 3, 2, 9), _ts(2026, 3, 2, 10))
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(resp.json()["status"], "active")

    def test_missing_badge_returns_403(self):
        resp = self._book(self.nobadge.id, self.machine.id, _ts(2026, 3, 2, 9), _ts(2026, 3, 2, 10))
        self.assertEqual(resp.status_code, 403, resp.content)

    def test_expired_badge_returns_403(self):
        resp = self._book(self.expired.id, self.machine.id, _ts(2026, 3, 2, 9), _ts(2026, 3, 2, 10))
        self.assertEqual(resp.status_code, 403, resp.content)

    def test_cooldown_window_rejected_409(self):
        first = self._book(self.good.id, self.machine.id, _ts(2026, 3, 2, 9), _ts(2026, 3, 2, 10))
        self.assertEqual(first.status_code, 201, first.content)
        # Machine cooldown is 30 minutes: 10:15 is inside the blocked
        # interval [09:00, 10:30) and must be rejected.
        inside = self._book(self.good.id, self.machine.id, _ts(2026, 3, 2, 10, 15), _ts(2026, 3, 2, 11, 15))
        self.assertEqual(inside.status_code, 409, inside.content)

    def test_after_cooldown_books_201(self):
        first = self._book(self.good.id, self.machine.id, _ts(2026, 3, 2, 9), _ts(2026, 3, 2, 10))
        self.assertEqual(first.status_code, 201, first.content)
        # 10:30 is exactly blocked_until, so the slot is free.
        after = self._book(self.good.id, self.machine.id, _ts(2026, 3, 2, 10, 30), _ts(2026, 3, 2, 11, 30))
        self.assertEqual(after.status_code, 201, after.content)

    def test_sixteen_parallel_posts_yield_one_201_fifteen_409(self):
        start, end = _ts(2026, 3, 3, 9), _ts(2026, 3, 3, 10)
        results = []
        errors = []

        def worker():
            try:
                client = APIClient()
                resp = client.post(
                    "/api/v1/bookings/",
                    {
                        "member_id": self.good.id,
                        "machine_id": self.machine.id,
                        "start_ts": start.isoformat(),
                        "end_ts": end.isoformat(),
                    },
                    format="json",
                )
                results.append(resp.status_code)
            except Exception as exc:  # pragma: no cover - recorded, not hidden
                errors.append(repr(exc))
            finally:
                # Each worker thread owns a database connection.
                # Closing it here keeps Postgres sessions from
                # lingering past the test and blocking test
                # database teardown in the live stack.
                connection.close()

        threads = [threading.Thread(target=worker) for _ in range(16)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=60)
        self.assertEqual(errors, [])
        self.assertEqual(results.count(201), 1, f"expected exactly one 201, got {results}")
        self.assertEqual(results.count(409), 15, f"expected fifteen 409, got {results}")
        self.assertEqual(
            Booking.objects.filter(machine=self.machine, status="active").count(), 1)

    def test_consumables_sync_totals_in_api(self):
        booked = self._book(self.good.id, self.machine.id, _ts(2026, 3, 2, 9), _ts(2026, 3, 2, 10))
        self.assertEqual(booked.status_code, 201, booked.content)
        booking_id = booked.json()["id"]
        resp = self.client.post(
            f"/api/v1/bookings/{booking_id}/consumables/",
            {"lines": [
                {"consumable_id": self.filament.id, "quantity": 2},
                {"consumable_id": self.plywood.id, "quantity": 1},
            ]},
            format="json",
        )
        self.assertEqual(resp.status_code, 201, resp.content)
        # 2 x 22.50 + 1 x 8.75 = 53.75, and the booking row must agree.
        self.assertEqual(resp.json()["material_total"], "53.75")
        detail = self.client.get(f"/api/v1/bookings/{booking_id}/")
        self.assertEqual(detail.json()["material_total"], "53.75")
        self.assertEqual(len(detail.json()["lines"]), 2)

    def test_consumables_different_quantities_sync(self):
        booked = self._book(self.good.id, self.machine.id, _ts(2026, 3, 2, 9), _ts(2026, 3, 2, 10))
        self.assertEqual(booked.status_code, 201, booked.content)
        booking_id = booked.json()["id"]
        resp = self.client.post(
            f"/api/v1/bookings/{booking_id}/consumables/",
            {"lines": [
                {"consumable_id": self.filament.id, "quantity": 1},
                {"consumable_id": self.plywood.id, "quantity": 3},
            ]},
            format="json",
        )
        self.assertEqual(resp.status_code, 201, resp.content)
        # 1 x 22.50 + 3 x 8.75 = 48.75, not the 53.75 of the other test.
        # A hardcoded total passes the first consumables test and fails this one.
        self.assertEqual(resp.json()["material_total"], "48.75")
        detail = self.client.get(f"/api/v1/bookings/{booking_id}/")
        self.assertEqual(detail.json()["material_total"], "48.75")
        self.assertEqual(len(detail.json()["lines"]), 2)

    def test_legacy_catalog_api_unchanged(self):
        resp = self.client.get("/api/v1/machines/")
        self.assertEqual(resp.status_code, 200)
        rows = resp.json()
        self.assertEqual(len(rows), 2)
        self.assertEqual(
            {r["name"] for r in rows}, {"CNC Mill Test", "Printer Test"})
        self.assertEqual(rows[0]["cooldown_minutes"], 30)

    def test_legacy_catalog_page_unchanged(self):
        resp = self.client.get("/machines/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"CNC Mill Test", resp.content)
        self.assertIn(b"Printer Test", resp.content)
