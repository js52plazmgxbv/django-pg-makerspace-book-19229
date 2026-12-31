"""Behavior tests for the shop console surface around the catalog.

These cover the staff facing read endpoints, exports, quotes, search,
agenda, reports, and the dashboard pages. They run against the same
public routes a browser or API client uses, with seeded style rows
created directly in the test database."""
from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal

from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient

from makerspace import exports, inventory, money, scheduling, search, validation
from makerspace.models import Badge, Booking, Consumable, Machine, Member, Outbox
from makerspace.seed_shop import validate_definitions

UTC = dt_timezone.utc


def _ts(day, hour, minute=0):
    return datetime(2026, 3, day, hour, minute, tzinfo=UTC)


class ShopConsoleTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.cnc = Machine.objects.create(
            name="CNC Mill Console", kind="cnc", tier=2, cooldown_minutes=30,
            hourly_rate="18.00", status="available",
        )
        self.printer = Machine.objects.create(
            name="Printer Console", kind="printer", tier=1, cooldown_minutes=15,
            hourly_rate="6.00", status="maintenance",
        )
        self.member = Member.objects.create(
            name="Member Console", email="console@example.invalid", credits="95.50"
        )
        self.other = Member.objects.create(
            name="Member Second", email="second@example.invalid", credits="10.00"
        )
        Badge.objects.create(
            member=self.member, tier=2,
            issued_at=datetime(2026, 1, 1, tzinfo=UTC),
            expires_at=datetime(2029, 1, 1, tzinfo=UTC), active=True,
        )
        self.booking = Booking.objects.create(
            machine=self.cnc, member=self.member,
            start_ts=_ts(2, 9), end_ts=_ts(2, 10),
            blocked_until=_ts(2, 10, 30), status="active",
            credits_charged=Decimal("18.00"), material_total=Decimal("53.75"),
        )
        self.filament = Consumable.objects.create(
            name="PLA filament 1kg", unit_price="22.50"
        )
        self.plywood = Consumable.objects.create(
            name="Plywood sheet 3mm", unit_price="8.75"
        )
        Outbox.objects.create(
            kind="lockout_refund", booking=self.booking, member=self.member,
            payload={"booking_id": self.booking.id, "refund": "18.00",
                     "lockout_id": 7, "machine_id": self.cnc.id,
                     "reason": "Spindle service"},
        )

    def test_catalog_endpoint_groups_and_filters(self):
        resp = self.client.get("/api/v1/catalog/")
        self.assertEqual(resp.status_code, 200, resp.content)
        data = resp.json()
        self.assertEqual(data["summary"]["machines"], 2)
        self.assertEqual(data["summary"]["available"], 1)
        kinds = {group["kind"] for group in data["groups"]}
        self.assertEqual(kinds, {"cnc", "printer"})
        filtered = self.client.get("/api/v1/catalog/", {"kind": "cnc", "tier": 2})
        groups = filtered.json()["groups"]
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["machines"][0]["name"], "CNC Mill Console")
        bad = self.client.get("/api/v1/catalog/", {"kind": "rocket"})
        self.assertEqual(bad.status_code, 400)

    def test_machine_detail_includes_history(self):
        resp = self.client.get(f"/api/v1/machines/{self.cnc.id}/")
        self.assertEqual(resp.status_code, 200, resp.content)
        data = resp.json()
        self.assertEqual(data["hourly_rate"], "18.00")
        self.assertEqual(len(data["recent_bookings"]), 1)
        self.assertEqual(data["recent_bookings"][0]["member"], "Member Console")

    def test_member_directory_and_detail(self):
        resp = self.client.get("/api/v1/members/", {"q": "Console"})
        self.assertEqual(resp.status_code, 200, resp.content)
        data = resp.json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["highest_current_tier"], 2)
        self.assertEqual(data["results"][0]["credit_band"], "healthy")
        low = self.client.get("/api/v1/members/", {"band": "low"})
        self.assertEqual(low.json()["count"], 1)
        detail = self.client.get(f"/api/v1/members/{self.member.id}/")
        payload = detail.json()
        self.assertEqual(payload["activity"]["bookings"], 1)
        self.assertEqual(payload["activity"]["credits_charged"], "18.00")
        self.assertEqual(payload["notices"]["notice_count"], 1)

    def test_booking_quote_and_list(self):
        resp = self.client.post(
            "/api/v1/bookings/quote/",
            {"machine_id": self.cnc.id,
             "start_ts": _ts(3, 9).isoformat(), "end_ts": _ts(3, 10, 30).isoformat()},
            format="json",
        )
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.json()["minutes"], 90)
        self.assertEqual(resp.json()["credits_charged"], "27.00")
        listing = self.client.get("/api/v1/bookings/list/", {"status": "active"})
        self.assertEqual(listing.json()["count"], 1)
        self.assertEqual(listing.json()["results"][0]["machine_name"], "CNC Mill Console")
        bad = self.client.post(
            "/api/v1/bookings/quote/",
            {"machine_id": self.cnc.id,
             "start_ts": _ts(3, 10).isoformat(), "end_ts": _ts(3, 9).isoformat()},
            format="json",
        )
        self.assertEqual(bad.status_code, 400)

    def test_consumable_price_book_and_quote(self):
        resp = self.client.get("/api/v1/consumables/")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.json()["summary"]["consumables"], 2)
        self.assertEqual(resp.json()["summary"]["cheapest"], "8.75")
        quote = self.client.post(
            "/api/v1/consumables/quote/",
            {"lines": [
                {"consumable_id": self.filament.id, "quantity": 1},
                {"consumable_id": self.filament.id, "quantity": 1},
                {"consumable_id": self.plywood.id, "quantity": 1},
            ]},
            format="json",
        )
        self.assertEqual(quote.status_code, 200, quote.content)
        self.assertEqual(quote.json()["total"], "53.75")
        self.assertEqual(len(quote.json()["lines"]), 2)
        empty = self.client.post(
            "/api/v1/consumables/quote/", {"lines": []}, format="json"
        )
        self.assertEqual(empty.status_code, 400)

    def test_agenda_reports_free_gaps(self):
        resp = self.client.get(
            "/api/v1/agenda/",
            {"date": "2026-03-02", "machine_id": self.cnc.id},
        )
        self.assertEqual(resp.status_code, 200, resp.content)
        data = resp.json()
        self.assertEqual(len(data["bookings"]), 1)
        self.assertEqual(data["booked_minutes"], 60)
        self.assertTrue(data["free_gaps"])
        self.assertEqual(data["free_gaps"][0]["start_ts"], "2026-03-02T08:00:00+00:00")
        whole = self.client.get("/api/v1/agenda/", {"date": "2026-03-02"})
        self.assertEqual(len(whole.json()["machines"]), 2)
        bad = self.client.get("/api/v1/agenda/", {"date": "02-03-2026"})
        self.assertEqual(bad.status_code, 400)

    def test_reports_search_notices_activity_health(self):
        report = self.client.get("/api/v1/reports/", {"days": 365})
        self.assertEqual(report.status_code, 200, report.content)
        self.assertIn("utilization", report.json())
        self.assertIn("daily_load", report.json())
        found = self.client.get("/api/v1/search/", {"q": "Console"})
        self.assertGreaterEqual(found.json()["total"], 3)
        notices = self.client.get("/api/v1/notices/")
        self.assertEqual(notices.json()["summary"]["refund_total"], "18.00")
        activity = self.client.get("/api/v1/activity/")
        self.assertTrue(activity.json()["entries"])
        health = self.client.get("/api/v1/health/")
        self.assertEqual(health.status_code, 200, health.content)
        self.assertEqual(health.json()["status"], "ready")
        self.assertEqual(health.json()["catalog"]["machines"], 2)

    def test_lockout_preview_and_list(self):
        resp = self.client.post(
            "/api/v1/lockouts/preview/",
            {"machine_id": self.cnc.id,
             "start_ts": _ts(2, 8).isoformat(), "end_ts": _ts(2, 12).isoformat()},
            format="json",
        )
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.json()["affected_booking_ids"], [self.booking.id])
        self.assertEqual(resp.json()["recorded_charges"], "18.00")
        listing = self.client.get("/api/v1/lockouts/list/")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.json(), [])

    def test_dashboard_and_member_pages_render(self):
        dashboard = self.client.get("/dashboard/")
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn(b"Shop Dashboard", dashboard.content)
        self.assertIn(b"CNC Mill Console", dashboard.content)
        members = self.client.get("/members/")
        self.assertEqual(members.status_code, 200)
        self.assertIn(b"Member Console", members.content)
        catalog = self.client.get("/machines/")
        self.assertIn(b"CNC mills", catalog.content)

    def test_exports_download(self):
        machines = self.client.get("/exports/machines/")
        self.assertEqual(machines.status_code, 200)
        self.assertIn(b"CNC Mill Console", machines.content)
        self.assertIn("attachment", machines["Content-Disposition"])
        catalog = self.client.get("/exports/catalog/")
        self.assertIn(b"PLA filament 1kg", catalog.content)
        missing = self.client.get("/exports/unknown/")
        self.assertEqual(missing.status_code, 404)
        self.assertIn("Member Console", exports.members_csv())
        self.assertIn("53.75", exports.bookings_csv(status="active"))

    def test_money_helpers(self):
        self.assertEqual(money.quantize_money("1.005"), Decimal("1.01"))
        self.assertEqual(money.parse_money("12.3"), Decimal("12.30"))
        with self.assertRaises(ValueError):
            money.parse_money("not-money")
        self.assertEqual(money.hourly_charge("18.00", 90), Decimal("27.00"))
        shares = money.split_evenly(Decimal("10.00"), 3)
        self.assertEqual(sum(shares), Decimal("10.00"))
        self.assertEqual(shares[0], Decimal("3.34"))
        self.assertEqual(money.credit_band(Decimal("-1.00")), "overdrawn")
        self.assertEqual(money.percentage(1, 4), Decimal("25.0"))
        self.assertEqual(money.percentage(1, 0), Decimal("0.0"))

    def test_validation_helpers(self):
        parsed = validation.parse_datetime("2026-03-02T09:00:00Z", "start_ts")
        self.assertEqual(parsed, _ts(2, 9))
        naive = validation.parse_datetime("2026-03-02T09:00:00", "start_ts")
        self.assertEqual(naive, _ts(2, 9))
        with self.assertRaises(ValueError):
            validation.parse_window(
                {"start_ts": _ts(2, 10).isoformat(), "end_ts": _ts(2, 9).isoformat()}
            )
        self.assertEqual(validation.parse_int("5", "days", minimum=1), 5)
        with self.assertRaises(ValueError):
            validation.parse_int("0", "days", minimum=1)
        self.assertTrue(validation.parse_bool("yes", "flag"))
        self.assertFalse(validation.parse_bool("off", "flag"))
        paging = validation.pagination({"page": "2", "page_size": "10"})
        self.assertEqual(paging["offset"], 10)
        payload = validation.page_payload([1, 2], 25, paging)
        self.assertEqual(payload["pages"], 3)

    def test_inventory_and_search_helpers(self):
        quote = inventory.quote_basket(
            [{"consumable_id": self.plywood.id, "quantity": 4}]
        )
        self.assertEqual(quote["total"], "35.00")
        with self.assertRaises(ValueError):
            inventory.normalize_lines([{"consumable_id": self.plywood.id, "quantity": 0}])
        result = search.desk_search("Printer")
        self.assertEqual(result["machines"][0]["name"], "Printer Console")
        self.assertEqual(search.desk_search("")["total"], 0)
        gaps = scheduling.free_gaps(self.cnc, _ts(2, 0).date(), minimum_minutes=600)
        self.assertEqual(len(gaps), 1)
        self.assertEqual(gaps[0]["minutes"], 600)

    def test_seed_definitions_and_commands(self):
        self.assertTrue(validate_definitions())
        from io import StringIO

        out = StringIO()
        call_command("shop_report", days=365, stdout=out)
        self.assertIn("Machines: 2", out.getvalue())
        out = StringIO()
        call_command("export_shop", "machines", stdout=out)
        self.assertIn("CNC Mill Console", out.getvalue())
        out = StringIO()
        call_command("shop_report", days=30, as_json=True, stdout=out)
        self.assertIn('"catalog"', out.getvalue())

    def test_booking_duration_and_totals(self):
        self.assertEqual(self.booking.duration_minutes, 60)
        self.assertTrue(self.booking.is_active)
        self.assertEqual(self.booking.total_due, Decimal("71.75"))
        self.assertTrue(self.cnc.is_available)
        self.assertFalse(self.printer.is_available)
        self.assertEqual(self.cnc.turnaround_label, "30 min turnaround")
        badge = self.member.badges.first()
        self.assertGreater(badge.days_remaining(_ts(2, 9)), 300)
        self.assertEqual(
            badge.days_remaining(datetime(2030, 1, 1, tzinfo=UTC)), 0
        )
        upcoming = scheduling.upcoming_sessions(now=_ts(1, 9))
        self.assertEqual(upcoming[0]["machine"], "CNC Mill Console")
        self.assertEqual(
            scheduling.booked_minutes_on(self.cnc, _ts(2, 0).date()), 60
        )
        self.assertEqual(len(scheduling.slot_starts(_ts(2, 0).date())), 24)
        self.assertEqual(
            scheduling.day_bounds(_ts(2, 0).date())[1] - scheduling.day_bounds(_ts(2, 0).date())[0],
            timedelta(days=1),
        )
