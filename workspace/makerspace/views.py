"""Views for the makerspace catalog.

Legacy routes that must stay byte-compatible in shape and keep
returning HTTP 200 after the reference patch:
  * GET /api/v1/machines/  (JSON catalog)
  * GET /machines/         (HTML catalog)

New routes added by the task:
  * POST /api/v1/bookings/                 (badge gate 403, slot 409)
  * POST /api/v1/lockouts/                 (atomic refund cascade)
  * POST /api/v1/bookings/{id}/consumables/ (material totals sync)
  * GET  /api/v1/bookings/{id}/            (booking detail)
  * GET  /schedule/                        (booking UI)
"""
from decimal import Decimal

from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import bookings as booking_service
from . import lockouts as lockout_service
from .models import Booking, Consumable, ConsumableLine, Machine, Member


def _machine_json(machine):
    return {
        "id": machine.id,
        "name": machine.name,
        "kind": machine.kind,
        "tier": machine.tier,
        "cooldown_minutes": machine.cooldown_minutes,
        "hourly_rate": str(machine.hourly_rate),
        "status": machine.status,
    }


def _booking_json(booking):
    return {
        "id": booking.id,
        "machine_id": booking.machine_id,
        "member_id": booking.member_id,
        "start_ts": booking.start_ts.isoformat(),
        "end_ts": booking.end_ts.isoformat(),
        "blocked_until": booking.blocked_until.isoformat() if booking.blocked_until else None,
        "status": booking.status,
        "credits_charged": str(booking.credits_charged),
        "material_total": str(booking.material_total),
        "lines": [
            {
                "consumable_id": line.consumable_id,
                "quantity": line.quantity,
                "line_total": str(line.line_total),
            }
            for line in booking.lines.all()
        ],
    }


@api_view(["GET"])
def machine_list_api(request):
    machines = Machine.objects.all().order_by("id")
    return Response([_machine_json(m) for m in machines])


def machine_list_page(request):
    machines = Machine.objects.all().order_by("id")
    return render(request, "makerspace/catalog.html", {"machines": machines})


def schedule_page(request):
    machines = Machine.objects.all().order_by("id")
    members = Member.objects.all().order_by("id")
    bookings = Booking.objects.filter(status="active").order_by("start_ts")[:50]
    return render(
        request,
        "makerspace/schedule.html",
        {"machines": machines, "members": members, "bookings": bookings},
    )


@api_view(["POST"])
def create_booking_api(request):
    data = request.data
    member = get_object_or_404(Member, pk=data.get("member_id"))
    machine = get_object_or_404(Machine, pk=data.get("machine_id"))
    try:
        start = timezone.datetime.fromisoformat(str(data.get("start_ts")))
        end = timezone.datetime.fromisoformat(str(data.get("end_ts")))
    except (TypeError, ValueError):
        return Response({"error": "start_ts and end_ts must be ISO 8601 datetimes"},
                        status=status.HTTP_400_BAD_REQUEST)
    try:
        booking = booking_service.create_booking(member, machine, start, end)
    except booking_service.BadgeRequiredError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_403_FORBIDDEN)
    except booking_service.SlotConflictError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_409_CONFLICT)
    except ValueError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    return Response(_booking_json(booking), status=status.HTTP_201_CREATED)


@api_view(["GET"])
def booking_detail_api(request, booking_id):
    booking = get_object_or_404(Booking, pk=booking_id)
    return Response(_booking_json(booking))


@api_view(["POST"])
def create_lockout_api(request):
    data = request.data
    machine = get_object_or_404(Machine, pk=data.get("machine_id"))
    try:
        start = timezone.datetime.fromisoformat(str(data.get("start_ts")))
        end = timezone.datetime.fromisoformat(str(data.get("end_ts")))
    except (TypeError, ValueError):
        return Response({"error": "start_ts and end_ts must be ISO 8601 datetimes"},
                        status=status.HTTP_400_BAD_REQUEST)
    lockout, affected, total_refund = lockout_service.apply_lockout(
        machine, start, end,
        reason=str(data.get("reason", "maintenance")),
        supervisor=str(data.get("supervisor", "supervisor")),
    )
    return Response(
        {
            "id": lockout.id,
            "machine_id": machine.id,
            "start_ts": lockout.start_ts.isoformat(),
            "end_ts": lockout.end_ts.isoformat(),
            "cancelled_booking_ids": [b.id for b in affected],
            "total_refund": str(total_refund),
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
def add_consumables_api(request, booking_id):
    """Baseline bug: lines are stored but booking.material_total is
    never updated, so the UI and the API disagree about the total."""
    booking = get_object_or_404(Booking, pk=booking_id)
    lines = request.data.get("lines") or []
    created = []
    for item in lines:
        consumable = get_object_or_404(Consumable, pk=item.get("consumable_id"))
        quantity = int(item.get("quantity", 1))
        line_total = (consumable.unit_price * Decimal(quantity)).quantize(Decimal("0.01"))
        line = ConsumableLine.objects.create(
            booking=booking,
            consumable=consumable,
            quantity=quantity,
            line_total=line_total,
        )
        created.append(line)
    return Response(_booking_json(booking), status=status.HTTP_201_CREATED)
