"""Playwright end-to-end test for the schedule page.

Runs against Django's live test server with a real Chromium browser.
All Playwright calls execute inside a dedicated worker thread: the
Playwright sync API touches asyncio state in its calling thread,
and running it on the test runner thread makes Django's teardown
raise SynchronousOnlyOperation. Keeping it in a worker thread keeps
the runner thread clean.

If Chromium is not installed in the sandbox, the test skips itself
and says so instead of failing; the run log records the skip
honestly. The API tests in test_booking_rules.py carry the hard
assertions; this file proves the UI surfaces them.
"""
import threading
from datetime import datetime, timezone as dt_timezone

from django.contrib.staticfiles.testing import StaticLiveServerTestCase

from makerspace.models import Badge, Machine, Member

UTC = dt_timezone.utc


def _run_in_worker(fn, timeout=90):
    """Run fn in a worker thread, return (result, error, skip_reason)."""
    box = {}

    def _target():
        try:
            box["result"] = fn()
        except Exception as exc:  # noqa: BLE001 - re-raised by caller
            text = str(exc)
            if "Executable doesn't exist" in text or "playwright install" in text:
                box["skip"] = f"Chromium unavailable in this sandbox: {exc}"
            else:
                box["error"] = exc

    thread = threading.Thread(target=_target, daemon=True)
    thread.start()
    thread.join(timeout=timeout)
    if thread.is_alive():
        raise AssertionError("Playwright worker thread timed out")
    if "skip" in box:
        return ("skip", box["skip"])
    if "error" in box:
        return ("error", box["error"])
    return ("ok", box.get("result"))


class ScheduleUiTest(StaticLiveServerTestCase):
    def setUp(self):
        self.machine = Machine.objects.create(
            name="CNC Mill UI", kind="cnc", tier=2, cooldown_minutes=30,
            hourly_rate="18.00", status="available",
        )
        self.good = Member.objects.create(
            name="Member UI Good", email="uigood@example.invalid", credits="120.00")
        self.nobadge = Member.objects.create(
            name="Member UI Nobadge", email="uinobadge@example.invalid", credits="120.00")
        Badge.objects.create(
            member=self.good, tier=2,
            issued_at=datetime(2026, 1, 1, tzinfo=UTC),
            expires_at=datetime(2029, 1, 1, tzinfo=UTC), active=True)

    def _ui(self, fn):
        status, payload = _run_in_worker(fn)
        if status == "skip":
            self.skipTest(payload)
        if status == "error":
            raise payload

    def test_legacy_catalog_page_renders(self):
        url = self.live_server_url

        def run():
            from playwright.sync_api import sync_playwright

            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                try:
                    page = browser.new_page()
                    resp = page.goto(f"{url}/machines/")
                    assert resp.status == 200, f"catalog page status {resp.status}"
                    assert "CNC Mill UI" in page.content()
                    page.close()
                finally:
                    browser.close()

        self._ui(run)

    def test_badge_rejection_shows_banner_and_valid_booking_succeeds(self):
        url = self.live_server_url
        machine_id = self.machine.id
        good_id = self.good.id
        nobadge_id = self.nobadge.id

        def run():
            from playwright.sync_api import sync_playwright

            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                try:
                    page = browser.new_page()
                    page.goto(f"{url}/schedule/")
                    page.select_option("#member_id", str(nobadge_id))
                    page.select_option("#machine_id", str(machine_id))
                    page.fill("#start_ts", "2026-03-02T09:00")
                    page.fill("#end_ts", "2026-03-02T10:00")
                    page.click("#book-button")
                    page.wait_for_selector("#badge-banner", timeout=5000)
                    banner = page.text_content("#badge-banner")
                    assert banner and "badge" in banner.lower(), f"banner was: {banner!r}"

                    page.select_option("#member_id", str(good_id))
                    page.click("#book-button")
                    page.wait_for_function(
                        "() => document.getElementById('result')"
                        ".textContent.includes('Booked')",
                        timeout=5000,
                    )
                    assert "Booked" in page.text_content("#result")
                    page.close()
                finally:
                    browser.close()

        self._ui(run)
