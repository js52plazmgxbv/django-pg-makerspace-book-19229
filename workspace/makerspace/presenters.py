"""Shared row shapes for booking and maintenance records.

Several endpoints describe the same booking from different angles:
the member history, the machine agenda, and the activity feed. The
field names stay identical across those views because they are built
here once and then extended with view specific detail."""
from .money import format_money


def booking_row(booking):
    """Core booking fields used by history and agenda responses."""
    return {
        "id": booking.id,
        "machine_id": booking.machine_id,
        "member_id": booking.member_id,
        "start_ts": booking.start_ts.isoformat(),
        "end_ts": booking.end_ts.isoformat(),
        "status": booking.status,
        "credits_charged": format_money(booking.credits_charged),
        "material_total": format_money(booking.material_total),
    }


def booking_row_with_names(booking):
    """Booking row with machine and member names for staff lists."""
    row = booking_row(booking)
    row["machine"] = booking.machine.name
    row["member"] = booking.member.name
    return row


def lockout_row(lockout):
    """Core maintenance window fields for history responses."""
    return {
        "id": lockout.id,
        "machine_id": lockout.machine_id,
        "machine": lockout.machine.name,
        "start_ts": lockout.start_ts.isoformat(),
        "end_ts": lockout.end_ts.isoformat(),
        "reason": lockout.reason,
        "supervisor": lockout.supervisor,
    }


def consumable_row(item):
    """Price book row for one consumable."""
    return {
        "id": item.id,
        "name": item.name,
        "unit_price": format_money(item.unit_price),
    }
