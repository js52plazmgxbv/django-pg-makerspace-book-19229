"""Consumable price book and basket quotes for the front desk.

Members often ask what a job will cost in materials before they book
the machine. A quote prices a basket against the current price book
without writing anything, so the number on screen and the number on
the eventual booking lines come from the same unit prices."""
from django.db.models import Count, Sum
from django.shortcuts import get_object_or_404

from .models import Consumable, ConsumableLine
from .money import format_money, line_charge, sum_money
from .presenters import consumable_row

MAX_LINE_QUANTITY = 999


def price_book():
    """Every consumable with its unit price, in catalog order."""
    return [consumable_row(item) for item in Consumable.objects.all().order_by("id")]


def normalize_lines(raw_lines):
    """Validate basket lines and merge repeats of one consumable."""
    if not isinstance(raw_lines, list) or not raw_lines:
        raise ValueError("lines must be a non-empty list")
    merged = {}
    order = []
    for entry in raw_lines:
        if not isinstance(entry, dict):
            raise ValueError("each line must be an object")
        consumable_id = entry.get("consumable_id")
        if consumable_id is None:
            raise ValueError("each line needs a consumable_id")
        try:
            quantity = int(entry.get("quantity", 1))
        except (TypeError, ValueError):
            raise ValueError("quantity must be a whole number") from None
        if quantity <= 0 or quantity > MAX_LINE_QUANTITY:
            raise ValueError("quantity is outside the supported range")
        if consumable_id not in merged:
            merged[consumable_id] = 0
            order.append(consumable_id)
        merged[consumable_id] += quantity
    return [(consumable_id, merged[consumable_id]) for consumable_id in order]


def quote_basket(raw_lines):
    """Price a basket of consumables without recording it."""
    lines = []
    for consumable_id, quantity in normalize_lines(raw_lines):
        item = get_object_or_404(Consumable, pk=consumable_id)
        total = line_charge(item.unit_price, quantity)
        lines.append(
            {
                "consumable_id": item.id,
                "name": item.name,
                "quantity": quantity,
                "unit_price": format_money(item.unit_price),
                "line_total": format_money(total),
            }
        )
    return {
        "lines": lines,
        "total": format_money(sum_money([line["line_total"] for line in lines])),
    }


def booking_materials(booking):
    """Recorded material lines for one booking, oldest first."""
    lines = (
        ConsumableLine.objects.filter(booking=booking)
        .select_related("consumable")
        .order_by("id")
    )
    return [
        {
            "consumable_id": line.consumable_id,
            "name": line.consumable.name,
            "quantity": line.quantity,
            "unit_price": format_money(line.consumable.unit_price),
            "line_total": format_money(line.line_total),
        }
        for line in lines
    ]


def price_book_summary():
    """Price range and recorded usage across the consumable catalog."""
    items = Consumable.objects.all()
    usage = ConsumableLine.objects.aggregate(
        quantity=Sum("quantity"), value=Sum("line_total"), lines=Count("id")
    )
    prices = [item.unit_price for item in items]
    return {
        "consumables": items.count(),
        "cheapest": format_money(min(prices)) if prices else "0.00",
        "priciest": format_money(max(prices)) if prices else "0.00",
        "recorded_lines": usage["lines"] or 0,
        "recorded_quantity": usage["quantity"] or 0,
        "recorded_value": format_money(usage["value"] or 0),
    }


def find_consumable(query):
    """Case insensitive name lookup used by the desk search box."""
    if not query:
        return list(Consumable.objects.all().order_by("id"))
    return list(
        Consumable.objects.filter(name__icontains=query).order_by("name", "id")
    )
