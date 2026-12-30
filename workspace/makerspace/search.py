"""Desk search across machines, members, and consumables.

One search box serves the front desk. Results are grouped by record
type and ranked so exact name matches come before partial matches,
which matches how staff type: a machine name, a member surname, or a
material they need to price."""
from django.db.models import Q

from .catalog import machine_card
from .members import member_card
from .models import Consumable, Machine, Member
from .presenters import consumable_row

MAX_RESULTS_PER_GROUP = 10


def _rank(name, query):
    lowered = name.lower()
    needle = query.lower()
    if lowered == needle:
        return 0
    if lowered.startswith(needle):
        return 1
    if needle in lowered:
        return 2
    return 3


def search_machines(query):
    rows = Machine.objects.filter(
        Q(name__icontains=query) | Q(kind__icontains=query) | Q(status__icontains=query)
    )
    cards = [machine_card(machine) for machine in rows]
    cards.sort(key=lambda card: (_rank(card["name"], query), card["id"]))
    return cards[:MAX_RESULTS_PER_GROUP]


def search_members(query):
    rows = Member.objects.filter(
        Q(name__icontains=query) | Q(email__icontains=query)
    ).prefetch_related("badges")
    cards = [member_card(member) for member in rows]
    cards.sort(key=lambda card: (_rank(card["name"], query), card["id"]))
    return cards[:MAX_RESULTS_PER_GROUP]


def search_consumables(query):
    rows = Consumable.objects.filter(name__icontains=query)
    cards = [consumable_row(item) for item in rows]
    cards.sort(key=lambda card: (_rank(card["name"], query), card["id"]))
    return cards[:MAX_RESULTS_PER_GROUP]


def desk_search(query):
    """Grouped search payload for the desk console."""
    text = (query or "").strip()
    if not text:
        return {
            "query": "",
            "machines": [],
            "members": [],
            "consumables": [],
            "total": 0,
        }
    machines = search_machines(text)
    members = search_members(text)
    consumables = search_consumables(text)
    return {
        "query": text,
        "machines": machines,
        "members": members,
        "consumables": consumables,
        "total": len(machines) + len(members) + len(consumables),
    }
