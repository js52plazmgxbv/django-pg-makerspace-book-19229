"""Catalog queries for the machine listing and the shop dashboard.

The catalog is small enough to shape in Python after one query, which
keeps the grouping and summary rules easy to read and identical for
the HTML page, the JSON listing, and the export command."""
from collections import OrderedDict

from django.db.models import Count, Q

from .models import Booking, Machine
from .money import format_money, percentage

KIND_LABELS = OrderedDict(
    [
        ("cnc", "CNC mills"),
        ("laser", "Laser cutters"),
        ("printer", "3D printers"),
        ("saw", "Saws"),
        ("lathe", "Lathes"),
        ("welder", "Welders"),
    ]
)

STATUS_LABELS = {
    "available": "Available",
    "maintenance": "In maintenance",
    "retired": "Retired",
}


def machine_queryset(kind=None, tier=None, status=None, query=None):
    """Return machines filtered by the catalog controls."""
    machines = Machine.objects.all().order_by("id")
    if kind:
        machines = machines.filter(kind=kind)
    if tier is not None:
        machines = machines.filter(tier=tier)
    if status:
        machines = machines.filter(status=status)
    if query:
        machines = machines.filter(
            Q(name__icontains=query) | Q(kind__icontains=query)
        )
    return machines


def machine_card(machine, active_bookings=None):
    """Serialize one machine for catalog style responses."""
    card = {
        "id": machine.id,
        "name": machine.name,
        "kind": machine.kind,
        "kind_label": KIND_LABELS.get(machine.kind, machine.kind),
        "tier": machine.tier,
        "cooldown_minutes": machine.cooldown_minutes,
        "hourly_rate": format_money(machine.hourly_rate),
        "status": machine.status,
        "status_label": STATUS_LABELS.get(machine.status, machine.status),
    }
    if active_bookings is not None:
        card["active_bookings"] = active_bookings
    return card


def grouped_catalog(machines):
    """Group machine cards by kind, keeping the shop display order."""
    groups = OrderedDict((kind, []) for kind in KIND_LABELS)
    for machine in machines:
        groups.setdefault(machine.kind, []).append(machine_card(machine))
    return [
        {"kind": kind, "label": KIND_LABELS.get(kind, kind), "machines": cards}
        for kind, cards in groups.items()
        if cards
    ]


def catalog_summary():
    """Headline counts for the dashboard header."""
    machines = Machine.objects.all()
    total = machines.count()
    available = machines.filter(status="available").count()
    by_tier = {
        row["tier"]: row["count"]
        for row in machines.values("tier").annotate(count=Count("id"))
    }
    by_kind = {
        row["kind"]: row["count"]
        for row in machines.values("kind").annotate(count=Count("id"))
    }
    return {
        "machines": total,
        "available": available,
        "in_maintenance": machines.filter(status="maintenance").count(),
        "available_share": str(percentage(available, total)),
        "by_tier": by_tier,
        "by_kind": by_kind,
        "active_bookings": Booking.objects.filter(status="active").count(),
    }


def busiest_machines(limit=5):
    """Machines with the most active bookings, busiest first."""
    rows = (
        Machine.objects.annotate(
            active_count=Count(
                "bookings", filter=Q(bookings__status="active")
            )
        )
        .order_by("-active_count", "id")[:limit]
    )
    return [
        {
            "id": machine.id,
            "name": machine.name,
            "kind": machine.kind,
            "active_bookings": machine.active_count,
        }
        for machine in rows
    ]


def rate_table():
    """Hourly rate and turnaround time for every machine in the shop."""
    return [
        {
            "machine": machine.name,
            "kind": machine.kind,
            "tier": machine.tier,
            "hourly_rate": format_money(machine.hourly_rate),
            "cooldown_minutes": machine.cooldown_minutes,
        }
        for machine in Machine.objects.all().order_by("tier", "kind", "id")
    ]


def kind_options():
    """Select options for the catalog filter form."""
    present = set(Machine.objects.values_list("kind", flat=True).distinct())
    return [
        {"value": kind, "label": label}
        for kind, label in KIND_LABELS.items()
        if kind in present
    ]
