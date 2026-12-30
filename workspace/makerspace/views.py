"""Views for the makerspace catalog and staff console.

The catalog pages and JSON endpoints share the service modules in
this package: catalog shaping, member directory rows, scheduling
agendas, material quotes, reports, exports, and the notice console.
Booking and maintenance writes go through their service modules so
the rules live next to the records they change."""
from decimal import Decimal

from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import activity as activity_service
from . import bookings as booking_service
from . import catalog as catalog_service
from . import exports as export_service
from . import health as health_service
from . import inventory as inventory_service
from . import lockouts as lockout_service
from . import members as member_service
from . import notifications as notification_service
from . import reporting as reporting_service
from . import scheduling as scheduling_service
from . import search as search_service
from .models import Booking, Consumable, ConsumableLine, Machine, Member
from .serializers import (
    BookingSerializer,
    ConsumableSerializer,
    LockoutSerializer,
    MachineSerializer,
    MemberSerializer,
)
from .validation import (
    clean_text,
    page_payload,
    pagination,
    parse_choice,
    parse_int,
    parse_window,
)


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


def _bad_request(message):
    return Response({"error": message}, status=status.HTTP_400_BAD_REQUEST)


@api_view(["GET"])
def machine_list_api(request):
    machines = Machine.objects.all().order_by("id")
    return Response([_machine_json(m) for m in machines])


@api_view(["GET"])
def machine_detail_api(request, machine_id):
    machine = get_object_or_404(Machine, pk=machine_id)
    payload = MachineSerializer(machine).data
    payload["recent_bookings"] = booking_service.machine_bookings(machine, limit=10)
    payload["maintenance"] = lockout_service.lockout_history(machine=machine, limit=5)
    return Response(payload)


@api_view(["GET"])
def catalog_api(request):
    try:
        tier = parse_int(request.query_params.get("tier"), "tier", default=0, minimum=0)
        kind = parse_choice(
            request.query_params.get("kind"),
            "kind",
            set(catalog_service.KIND_LABELS),
        )
        machine_status = parse_choice(
            request.query_params.get("status"),
            "status",
            set(catalog_service.STATUS_LABELS),
        )
    except ValueError as exc:
        return _bad_request(str(exc))
    machines = catalog_service.machine_queryset(
        kind=kind,
        tier=tier or None,
        status=machine_status,
        query=request.query_params.get("q"),
    )
    return Response(
        {
            "summary": catalog_service.catalog_summary(),
            "groups": catalog_service.grouped_catalog(machines),
            "busiest": catalog_service.busiest_machines(),
        }
    )


def machine_list_page(request):
    machines = Machine.objects.all().order_by("id")
    return render(
        request,
        "makerspace/catalog.html",
        {
            "machines": machines,
            "summary": catalog_service.catalog_summary(),
            "groups": catalog_service.grouped_catalog(machines),
        },
    )


def schedule_page(request):
    machines = Machine.objects.all().order_by("id")
    members = Member.objects.all().order_by("id")
    bookings = Booking.objects.filter(status="active").order_by("start_ts")[:50]
    return render(
        request,
        "makerspace/schedule.html",
        {
            "machines": machines,
            "members": members,
            "bookings": bookings,
            "upcoming": scheduling_service.upcoming_sessions(limit=10),
        },
    )


def dashboard_page(request):
    return render(
        request,
        "makerspace/dashboard.html",
        {
            "summary": catalog_service.catalog_summary(),
            "directory": member_service.directory_summary(),
            "overview": reporting_service.shop_overview(),
            "activity": activity_service.activity_feed(limit=15),
            "expiring": member_service.expiring_badges(within_days=60),
        },
    )


def member_directory_page(request):
    members = member_service.member_queryset(query=request.GET.get("q"))
    cards = [member_service.member_card(member) for member in members]
    return render(
        request,
        "makerspace/members.html",
        {"members": cards, "summary": member_service.directory_summary()},
    )


@api_view(["GET"])
def member_list_api(request):
    try:
        paging = pagination(request.query_params)
        band = parse_choice(
            request.query_params.get("band"),
            "band",
            {"overdrawn", "low", "steady", "healthy"},
        )
    except ValueError as exc:
        return _bad_request(str(exc))
    members = member_service.member_queryset(
        query=request.query_params.get("q"), band=band
    )
    cards = [member_service.member_card(member) for member in members]
    page = cards[paging["offset"] : paging["offset"] + paging["limit"]]
    return Response(page_payload(page, len(cards), paging))


@api_view(["GET"])
def member_detail_api(request, member_id):
    member = get_object_or_404(Member.objects.prefetch_related("badges"), pk=member_id)
    payload = MemberSerializer(member).data
    payload.update(member_service.badge_standing(member))
    payload["activity"] = member_service.member_activity(member)
    payload["recent_bookings"] = booking_service.member_bookings(member, limit=10)
    payload["notices"] = notification_service.member_digest(member.id, limit=10)
    return Response(payload)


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


@api_view(["POST"])
def quote_booking_api(request):
    machine = get_object_or_404(Machine, pk=request.data.get("machine_id"))
    try:
        start, end = parse_window(request.data)
        quote = booking_service.quote_booking(machine, start, end)
    except ValueError as exc:
        return _bad_request(str(exc))
    return Response(quote)


@api_view(["GET"])
def booking_list_api(request):
    try:
        paging = pagination(request.query_params)
        booking_status = parse_choice(
            request.query_params.get("status"), "status", {"active", "cancelled"}
        )
    except ValueError as exc:
        return _bad_request(str(exc))
    bookings = (
        Booking.objects.select_related("machine", "member").order_by("-start_ts", "-id")
    )
    if booking_status:
        bookings = bookings.filter(status=booking_status)
    total = bookings.count()
    rows = bookings[paging["offset"] : paging["offset"] + paging["limit"]]
    return Response(
        page_payload(BookingSerializer(rows, many=True).data, total, paging)
    )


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
def preview_lockout_api(request):
    machine = get_object_or_404(Machine, pk=request.data.get("machine_id"))
    try:
        start, end = parse_window(request.data)
    except ValueError as exc:
        return _bad_request(str(exc))
    return Response(lockout_service.preview_lockout(machine, start, end))


@api_view(["GET"])
def lockout_list_api(request):
    from .models import Lockout

    rows = Lockout.objects.select_related("machine").order_by("-start_ts", "-id")[:50]
    return Response(LockoutSerializer(rows, many=True).data)


@api_view(["POST"])
def add_consumables_api(request, booking_id):
    """Record consumable lines against a booking."""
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


@api_view(["GET"])
def consumable_list_api(request):
    query = request.query_params.get("q")
    items = inventory_service.find_consumable(query)
    return Response(
        {
            "summary": inventory_service.price_book_summary(),
            "consumables": ConsumableSerializer(items, many=True).data,
        }
    )


@api_view(["POST"])
def quote_consumables_api(request):
    try:
        quote = inventory_service.quote_basket(request.data.get("lines"))
    except ValueError as exc:
        return _bad_request(str(exc))
    return Response(quote)


@api_view(["GET"])
def agenda_api(request):
    raw_day = request.query_params.get("date")
    try:
        day = (
            scheduling_service.parse_day(raw_day)
            if raw_day
            else timezone.now().date()
        )
    except ValueError as exc:
        return _bad_request(str(exc))
    machine_id = request.query_params.get("machine_id")
    if machine_id:
        machine = get_object_or_404(Machine, pk=machine_id)
        payload = scheduling_service.agenda_for_machine(machine, day)
        payload["free_gaps"] = scheduling_service.free_gaps(machine, day)
        payload["booked_minutes"] = scheduling_service.booked_minutes_on(machine, day)
        return Response(payload)
    return Response({"date": day.isoformat(), "machines": scheduling_service.shop_agenda(day)})


@api_view(["GET"])
def report_api(request):
    try:
        days = parse_int(
            request.query_params.get("days"), "days", default=30, minimum=1, maximum=365
        )
    except ValueError as exc:
        return _bad_request(str(exc))
    return Response(
        {
            "overview": reporting_service.shop_overview(),
            "revenue": reporting_service.revenue_report(days=days),
            "utilization": reporting_service.utilization_report(days=days),
            "daily_load": reporting_service.daily_load(days=min(days, 31)),
            "materials": reporting_service.material_usage(),
        }
    )


@api_view(["GET"])
def search_api(request):
    query = clean_text(request.query_params.get("q"), "q", max_length=120)
    return Response(search_service.desk_search(query))


@api_view(["GET"])
def notices_api(request):
    try:
        limit = parse_int(
            request.query_params.get("limit"), "limit", default=50, minimum=1, maximum=200
        )
    except ValueError as exc:
        return _bad_request(str(exc))
    return Response(
        {
            "summary": notification_service.outbox_summary(),
            "notices": notification_service.recent_notices(
                limit=limit, kind=request.query_params.get("kind")
            ),
        }
    )


@api_view(["GET"])
def activity_api(request):
    try:
        limit = parse_int(
            request.query_params.get("limit"), "limit", default=50, minimum=1, maximum=200
        )
    except ValueError as exc:
        return _bad_request(str(exc))
    return Response(
        {
            "summary": activity_service.activity_summary(limit=limit),
            "entries": activity_service.activity_feed(limit=limit),
        }
    )


@api_view(["GET"])
def health_api(request):
    payload = health_service.readiness()
    code = status.HTTP_200_OK if payload["status"] == "ready" else status.HTTP_503_SERVICE_UNAVAILABLE
    return Response(payload, status=code)


def export_download(request, name):
    try:
        filename, content_type, text = export_service.build_export(name)
    except ValueError as exc:
        return HttpResponse(str(exc), status=404, content_type="text/plain")
    response = HttpResponse(text, content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response
