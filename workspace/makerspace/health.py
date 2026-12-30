"""Readiness checks for the shop service.

The health endpoint answers whether the process can reach its
database, whether the cache answers a round trip, and whether the
catalog has been seeded. Container tooling and the staff dashboard
read the same payload, so the checks stay small and fast."""
from django.core.cache import cache
from django.db import connection
from django.utils import timezone

from . import seed_shop
from .models import Booking, Consumable, Machine, Member


def database_check():
    """Run a trivial query and report the database vendor."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            row = cursor.fetchone()
        ok = bool(row and row[0] == 1)
        return {"ok": ok, "vendor": connection.vendor}
    except Exception as exc:  # reported to the caller, never hidden
        return {"ok": False, "vendor": connection.vendor, "error": str(exc)}


def cache_check():
    """Round trip a short lived key through the configured cache.

    In the compose stack the cache backend is Redis, so a passing
    probe proves the api container can reach the cache container.
    Offline the same code runs against the local memory backend.
    """
    key = "health:probe"
    try:
        cache.set(key, "ok", timeout=10)
        value = cache.get(key)
        cache.delete(key)
        return {"ok": value == "ok", "backend": cache.__class__.__name__}
    except Exception as exc:  # reported to the caller, never hidden
        return {"ok": False, "backend": cache.__class__.__name__, "error": str(exc)}


def catalog_check():
    """Counts that show whether the seed data is in place."""
    counts = {
        "machines": Machine.objects.count(),
        "members": Member.objects.count(),
        "bookings": Booking.objects.count(),
        "consumables": Consumable.objects.count(),
    }
    counts["seed"] = seed_shop.seed_value()
    counts["seeded"] = counts["machines"] > 0 and counts["members"] > 0
    return counts


def readiness():
    """Combined payload for the health endpoint."""
    database = database_check()
    cache_state = cache_check()
    catalog = catalog_check() if database["ok"] else {"seeded": False}
    ready = bool(database["ok"] and cache_state["ok"] and catalog.get("seeded"))
    return {
        "status": "ready" if ready else "degraded",
        "checked_at": timezone.now().isoformat(),
        "database": database,
        "cache": cache_state,
        "catalog": catalog,
    }


def liveness():
    """Process level answer that does not touch the database."""
    return {"status": "alive", "checked_at": timezone.now().isoformat()}
