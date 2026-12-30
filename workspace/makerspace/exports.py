"""CSV and JSON export builders for shop records.

Exports are plain text built in memory. The catalog is small, so a
request can render the whole file at once and staff can open it in a
spreadsheet without a background job or a stored file to manage."""
import csv
import io
import json

from .catalog import machine_card
from .members import member_card
from .models import Booking, Consumable, Machine, Member
from .money import format_money
from .presenters import consumable_row


def _csv_text(fieldnames, rows):
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fieldnames)
    writer.writeheader()
    for row in rows:
        writer.writerow({name: row.get(name, "") for name in fieldnames})
    return buffer.getvalue()


def machines_csv():
    """Machine catalog as CSV with the same fields as the JSON list."""
    fields = [
        "id", "name", "kind", "tier", "cooldown_minutes",
        "hourly_rate", "status",
    ]
    rows = [machine_card(machine) for machine in Machine.objects.all()]
    return _csv_text(fields, rows)


def members_csv():
    """Member directory as CSV, including badge standing columns."""
    fields = [
        "id", "name", "email", "credits", "credit_band",
        "highest_current_tier", "badge_count",
    ]
    rows = [member_card(member) for member in Member.objects.all()]
    return _csv_text(fields, rows)


def bookings_csv(status=None):
    """Booking ledger as CSV, optionally narrowed to one status."""
    bookings = (
        Booking.objects.select_related("machine", "member").order_by("id")
    )
    if status:
        bookings = bookings.filter(status=status)
    fields = [
        "id", "machine", "member", "start_ts", "end_ts", "status",
        "credits_charged", "material_total",
    ]
    rows = [
        {
            "id": booking.id,
            "machine": booking.machine.name,
            "member": booking.member.name,
            "start_ts": booking.start_ts.isoformat(),
            "end_ts": booking.end_ts.isoformat(),
            "status": booking.status,
            "credits_charged": format_money(booking.credits_charged),
            "material_total": format_money(booking.material_total),
        }
        for booking in bookings
    ]
    return _csv_text(fields, rows)


def consumables_csv():
    """Consumable price book as CSV."""
    fields = ["id", "name", "unit_price"]
    rows = [consumable_row(item) for item in Consumable.objects.all()]
    return _csv_text(fields, rows)


def catalog_json():
    """Whole catalog snapshot as one JSON document."""
    payload = {
        "machines": [machine_card(machine) for machine in Machine.objects.all()],
        "consumables": [consumable_row(item) for item in Consumable.objects.all()],
    }
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


EXPORT_BUILDERS = {
    "machines": machines_csv,
    "members": members_csv,
    "bookings": bookings_csv,
    "consumables": consumables_csv,
}


def build_export(name):
    """Return (filename, content type, text) for a named export."""
    if name == "catalog":
        return "catalog.json", "application/json", catalog_json()
    builder = EXPORT_BUILDERS.get(name)
    if builder is None:
        raise ValueError(f"unknown export: {name}")
    return f"{name}.csv", "text/csv", builder()
