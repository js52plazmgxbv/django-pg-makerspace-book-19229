"""Domain models for the university makerspace catalog.

Machines, members, training badges, bookings, consumable lines,
maintenance windows, and member notices are the records the shop
runs on. Money fields carry two decimal places throughout, and
member records use synthetic names and example.invalid addresses in
the seeded catalog."""
import json
from decimal import Decimal

from django.db import models


class PayloadField(models.TextField):
    """Notice payload stored as JSON text, read back as a dict.

    The pinned pg8000 Django backend does not declare JSON field
    support, so a native JSONField fails system checks on
    Postgres and the api container exits during migrate. Storing
    the same payload as JSON text keeps one schema that runs on
    Postgres and SQLite alike, while every caller still reads
    and writes a plain dict.
    """

    description = "JSON payload stored as text"

    def from_db_value(self, value, expression, connection):
        return self.to_python(value)

    def to_python(self, value):
        if value is None or value == "":
            return {}
        if isinstance(value, dict):
            return value
        try:
            parsed = json.loads(value)
        except (TypeError, ValueError):
            return {}
        return parsed if isinstance(parsed, dict) else {}

    def get_prep_value(self, value):
        if value is None:
            return "{}"
        if isinstance(value, str):
            return value
        return json.dumps(value, sort_keys=True)


class MachineQuerySet(models.QuerySet):
    """Catalog filters used by the listing, dashboard, and exports."""

    def available(self):
        return self.filter(status="available")

    def in_maintenance(self):
        return self.filter(status="maintenance")

    def of_kind(self, kind):
        return self.filter(kind=kind)

    def at_tier(self, tier):
        return self.filter(tier=tier)


class BookingQuerySet(models.QuerySet):
    """Booking filters shared by the agenda and reporting code."""

    def active(self):
        return self.filter(status="active")

    def cancelled(self):
        return self.filter(status="cancelled")

    def for_machine(self, machine):
        return self.filter(machine=machine)

    def overlapping(self, start, end):
        return self.filter(start_ts__lt=end, end_ts__gt=start)


class Machine(models.Model):
    KIND_CHOICES = [
        ("cnc", "CNC mill"),
        ("laser", "Laser cutter"),
        ("printer", "3D printer"),
        ("saw", "Table saw"),
        ("lathe", "Lathe"),
        ("welder", "Welder"),
    ]
    name = models.CharField(max_length=80)
    kind = models.CharField(max_length=20, choices=KIND_CHOICES)
    tier = models.PositiveSmallIntegerField(default=1)
    cooldown_minutes = models.PositiveIntegerField(default=30)
    hourly_rate = models.DecimalField(max_digits=8, decimal_places=2)
    status = models.CharField(max_length=20, default="available")

    objects = MachineQuerySet.as_manager()

    class Meta:
        ordering = ["id"]

    @property
    def is_available(self):
        return self.status == "available"

    @property
    def turnaround_label(self):
        return f"{self.cooldown_minutes} min turnaround"

    def __str__(self):
        return f"{self.name} ({self.kind}, tier {self.tier})"


class Member(models.Model):
    name = models.CharField(max_length=80)
    email = models.EmailField(unique=True)
    credits = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))

    class Meta:
        ordering = ["id"]

    @property
    def has_positive_balance(self):
        return self.credits > Decimal("0.00")

    def __str__(self):
        return self.name


class Badge(models.Model):
    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="badges")
    tier = models.PositiveSmallIntegerField(default=1)
    issued_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["id"]

    def is_valid(self, now):
        return self.active and self.issued_at <= now <= self.expires_at

    def days_remaining(self, now):
        """Whole days until this badge lapses, floored at zero."""
        if self.expires_at <= now:
            return 0
        return (self.expires_at - now).days

    def __str__(self):
        return f"Tier-{self.tier} badge for {self.member_id}"


class Booking(models.Model):
    STATUS_CHOICES = [
        ("active", "Active"),
        ("cancelled", "Cancelled"),
    ]
    machine = models.ForeignKey(Machine, on_delete=models.CASCADE, related_name="bookings")
    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="bookings")
    start_ts = models.DateTimeField()
    end_ts = models.DateTimeField()
    # End of the interval the machine is spoken for, including the
    # turnaround time recorded for the session.
    blocked_until = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="active")
    credits_charged = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))
    material_total = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))
    created_at = models.DateTimeField(auto_now_add=True)

    objects = BookingQuerySet.as_manager()

    class Meta:
        ordering = ["id"]

    @property
    def duration_minutes(self):
        return int((self.end_ts - self.start_ts).total_seconds() // 60)

    @property
    def is_active(self):
        return self.status == "active"

    @property
    def total_due(self):
        return self.credits_charged + self.material_total

    def __str__(self):
        return f"Booking {self.id} machine {self.machine_id} {self.start_ts}..{self.end_ts}"


class Consumable(models.Model):
    name = models.CharField(max_length=80)
    unit_price = models.DecimalField(max_digits=8, decimal_places=2)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.name


class ConsumableLine(models.Model):
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="lines")
    consumable = models.ForeignKey(Consumable, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(default=1)
    line_total = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.quantity} x consumable {self.consumable_id} on booking {self.booking_id}"


class Lockout(models.Model):
    machine = models.ForeignKey(Machine, on_delete=models.CASCADE, related_name="lockouts")
    start_ts = models.DateTimeField()
    end_ts = models.DateTimeField()
    reason = models.CharField(max_length=200)
    supervisor = models.CharField(max_length=80)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]


class Outbox(models.Model):
    kind = models.CharField(max_length=40)
    booking = models.ForeignKey(Booking, on_delete=models.SET_NULL, null=True, blank=True)
    member = models.ForeignKey(Member, on_delete=models.CASCADE)
    payload = PayloadField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
