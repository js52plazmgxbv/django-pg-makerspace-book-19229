"""Django admin registrations for shop staff.

The admin is the maintenance desk for the catalog: machines and
consumables are edited here, while bookings, lockouts, and outbox
rows are mostly read back when a member questions a charge."""
from django.contrib import admin

from .models import (
    Badge,
    Booking,
    Consumable,
    ConsumableLine,
    Lockout,
    Machine,
    Member,
    Outbox,
)


@admin.register(Machine)
class MachineAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "kind", "tier", "cooldown_minutes", "hourly_rate", "status")
    list_filter = ("kind", "tier", "status")
    search_fields = ("name",)
    ordering = ("id",)


@admin.register(Member)
class MemberAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "email", "credits")
    search_fields = ("name", "email")
    ordering = ("id",)


@admin.register(Badge)
class BadgeAdmin(admin.ModelAdmin):
    list_display = ("id", "member", "tier", "issued_at", "expires_at", "active")
    list_filter = ("tier", "active")
    search_fields = ("member__name", "member__email")
    date_hierarchy = "expires_at"


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = (
        "id", "machine", "member", "start_ts", "end_ts", "status",
        "credits_charged", "material_total",
    )
    list_filter = ("status", "machine__kind")
    search_fields = ("member__name", "machine__name")
    date_hierarchy = "start_ts"
    readonly_fields = ("created_at",)


@admin.register(Consumable)
class ConsumableAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "unit_price")
    search_fields = ("name",)


@admin.register(ConsumableLine)
class ConsumableLineAdmin(admin.ModelAdmin):
    list_display = ("id", "booking", "consumable", "quantity", "line_total")
    list_filter = ("consumable",)


@admin.register(Lockout)
class LockoutAdmin(admin.ModelAdmin):
    list_display = ("id", "machine", "start_ts", "end_ts", "reason", "supervisor")
    list_filter = ("machine__kind",)
    search_fields = ("reason", "supervisor")
    date_hierarchy = "start_ts"
    readonly_fields = ("created_at",)


@admin.register(Outbox)
class OutboxAdmin(admin.ModelAdmin):
    list_display = ("id", "kind", "booking", "member", "created_at")
    list_filter = ("kind",)
    search_fields = ("member__name",)
    readonly_fields = ("created_at",)


def registered_model_names():
    """Sorted names of the makerspace models registered in admin."""
    return sorted(
        model.__name__
        for model in admin.site._registry
        if model._meta.app_label == "makerspace"
    )
