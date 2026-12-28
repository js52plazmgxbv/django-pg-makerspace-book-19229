"""Domain models for the university makerspace catalog.

All fixtures are synthetic. Member names and emails are generated
("Member 001" / member001@example.invalid) and carry no real personal
data. Money is always Decimal(8, 2) so refunds are exact.
"""
from decimal import Decimal

from django.db import models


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

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.name} ({self.kind}, tier {self.tier})"


class Member(models.Model):
    name = models.CharField(max_length=80)
    email = models.EmailField(unique=True)
    credits = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))

    class Meta:
        ordering = ["id"]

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
    # End of the blocked interval: end_ts plus the machine cooldown.
    # The reference implementation enforces the EXCLUDE constraint over
    # [start_ts, blocked_until) on Postgres.
    blocked_until = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="active")
    credits_charged = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))
    material_total = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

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
    payload = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
