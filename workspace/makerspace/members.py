"""Member directory helpers: badge standing, balances, activity.

The directory is read by shop staff when a member walks up to the
desk, so each row answers three questions at a glance: who is this,
what training do they hold, and what is their credit balance."""
from django.db.models import Count, Q, Sum
from django.utils import timezone

from .models import Badge, Booking, Member
from .money import credit_band, format_money


def badge_standing(member, now=None):
    """Summarize the badges a member holds at a point in time."""
    now = now or timezone.now()
    badges = list(member.badges.all().order_by("tier", "id"))
    current = [badge for badge in badges if badge.is_valid(now)]
    lapsed = [
        badge
        for badge in badges
        if badge.active and badge.expires_at <= now
    ]
    return {
        "badge_count": len(badges),
        "current_tiers": sorted({badge.tier for badge in current}),
        "highest_current_tier": max((badge.tier for badge in current), default=0),
        "lapsed_count": len(lapsed),
        "next_expiry": (
            min(badge.expires_at for badge in current).isoformat()
            if current
            else None
        ),
    }


def member_card(member, now=None):
    """Serialize one member for directory style responses."""
    card = {
        "id": member.id,
        "name": member.name,
        "email": member.email,
        "credits": format_money(member.credits),
        "credit_band": credit_band(member.credits),
    }
    card.update(badge_standing(member, now=now))
    return card


def member_queryset(query=None, band=None):
    """Members filtered by the directory search box and balance band."""
    members = Member.objects.prefetch_related("badges").order_by("id")
    if query:
        members = members.filter(
            Q(name__icontains=query) | Q(email__icontains=query)
        )
    if band:
        members = [m for m in members if credit_band(m.credits) == band]
    return members


def member_activity(member):
    """Booking counts and spend for one member."""
    bookings = Booking.objects.filter(member=member)
    totals = bookings.aggregate(
        charged=Sum("credits_charged"), materials=Sum("material_total")
    )
    return {
        "member_id": member.id,
        "bookings": bookings.count(),
        "active_bookings": bookings.filter(status="active").count(),
        "cancelled_bookings": bookings.filter(status="cancelled").count(),
        "credits_charged": format_money(totals["charged"] or 0),
        "material_total": format_money(totals["materials"] or 0),
        "machines_used": bookings.values("machine_id").distinct().count(),
    }


def directory_summary(now=None):
    """Headline counts for the member directory header."""
    now = now or timezone.now()
    members = Member.objects.all()
    bands = {"overdrawn": 0, "low": 0, "steady": 0, "healthy": 0}
    for balance in members.values_list("credits", flat=True):
        bands[credit_band(balance)] += 1
    trained = (
        Badge.objects.filter(
            active=True, issued_at__lte=now, expires_at__gt=now, tier__gte=2
        )
        .values("member_id")
        .distinct()
        .count()
    )
    return {
        "members": members.count(),
        "tier2_trained": trained,
        "credit_bands": bands,
        "total_credits": format_money(
            members.aggregate(total=Sum("credits"))["total"] or 0
        ),
    }


def expiring_badges(within_days=30, now=None):
    """Badges that lapse soon, so staff can plan refresher sessions."""
    now = now or timezone.now()
    horizon = now + timezone.timedelta(days=within_days)
    rows = (
        Badge.objects.filter(active=True, expires_at__gt=now, expires_at__lte=horizon)
        .select_related("member")
        .order_by("expires_at", "id")
    )
    return [
        {
            "member_id": badge.member_id,
            "member_name": badge.member.name,
            "tier": badge.tier,
            "expires_at": badge.expires_at.isoformat(),
            "days_left": (badge.expires_at - now).days,
        }
        for badge in rows
    ]


def most_active_members(limit=5):
    """Members with the most bookings, for the dashboard side panel."""
    rows = (
        Member.objects.annotate(booking_count=Count("bookings"))
        .order_by("-booking_count", "id")[:limit]
    )
    return [
        {"id": member.id, "name": member.name, "bookings": member.booking_count}
        for member in rows
    ]
