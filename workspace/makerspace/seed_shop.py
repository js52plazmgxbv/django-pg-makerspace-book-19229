"""Deterministic seed for the makerspace catalog (seed=419229).

Creates 16 machines, 50 members, 120 bookings and 8 consumables.
Every value is synthetic: member names are "Member 001" style and
emails use the .invalid domain, so no real personal data exists.
Running seed() twice produces identical rows, verified in
audit/repro_hashes.txt.
"""
import random
from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal, ROUND_HALF_UP

SEED = 419229

MACHINE_DEFS = [
    ("CNC Mill A", "cnc", 2, 30, "18.00"),
    ("CNC Mill B", "cnc", 2, 30, "18.00"),
    ("Laser Cutter A", "laser", 2, 30, "12.00"),
    ("Laser Cutter B", "laser", 2, 30, "12.00"),
    ("Laser Cutter C", "laser", 2, 45, "12.00"),
    ("3D Printer A", "printer", 1, 15, "6.00"),
    ("3D Printer B", "printer", 1, 15, "6.00"),
    ("3D Printer C", "printer", 1, 15, "6.00"),
    ("Table Saw A", "saw", 1, 15, "8.00"),
    ("Table Saw B", "saw", 1, 15, "8.00"),
    ("Wood Lathe A", "lathe", 1, 15, "9.00"),
    ("Wood Lathe B", "lathe", 1, 15, "9.00"),
    ("Metal Lathe A", "lathe", 2, 30, "15.00"),
    ("Welder A", "welder", 2, 30, "14.00"),
    ("Welder B", "welder", 2, 30, "14.00"),
    ("3D Printer D", "printer", 1, 15, "6.00"),
]

CONSUMABLE_DEFS = [
    ("PLA filament 1kg", "22.50"),
    ("ABS filament 1kg", "24.00"),
    ("Plywood sheet 3mm", "8.75"),
    ("Acrylic sheet 3mm", "11.20"),
    ("MDF board 6mm", "6.40"),
    ("Steel rod 1m", "9.90"),
    ("Sandpaper pack", "4.50"),
    ("Cutting oil 500ml", "7.30"),
]


def seed():
    from .models import Badge, Booking, Consumable, Machine, Member, Outbox, Lockout

    rng = random.Random(SEED)
    utc = dt_timezone.utc

    Booking.objects.all().delete()
    Outbox.objects.all().delete()
    Lockout.objects.all().delete()
    Badge.objects.all().delete()
    Consumable.objects.all().delete()
    Member.objects.all().delete()
    Machine.objects.all().delete()

    machines = []
    for name, kind, tier, cooldown, rate in MACHINE_DEFS:
        machines.append(
            Machine.objects.create(
                name=name, kind=kind, tier=tier,
                cooldown_minutes=cooldown,
                hourly_rate=Decimal(rate), status="available",
            )
        )

    members = []
    for i in range(1, 51):
        members.append(
            Member.objects.create(
                name=f"Member {i:03d}",
                email=f"member{i:03d}@example.invalid",
                credits=Decimal("120.00"),
            )
        )

    # Members 1-40 hold a valid Tier-2 badge, 41-45 hold an expired
    # one, 46-50 hold no badge at all.
    issued = datetime(2026, 1, 1, 0, 0, tzinfo=utc)
    valid_until = datetime(2027, 1, 1, 0, 0, tzinfo=utc)
    expired_until = datetime(2026, 2, 1, 0, 0, tzinfo=utc)
    for member in members[:40]:
        Badge.objects.create(member=member, tier=2, issued_at=issued,
                             expires_at=valid_until, active=True)
    for member in members[40:45]:
        Badge.objects.create(member=member, tier=2, issued_at=issued,
                             expires_at=expired_until, active=True)

    for name, price in CONSUMABLE_DEFS:
        Consumable.objects.create(name=name, unit_price=Decimal(price))

    # 120 bookings spread over the 16 machines, each starting after
    # the previous booking's blocked_until plus a random gap, so the
    # seed never violates the cooldown rule it is meant to test.
    base = datetime(2026, 1, 5, 9, 0, tzinfo=utc)
    per_machine = [0] * len(machines)
    cursors = [base + timedelta(days=i % 5) for i in range(len(machines))]
    made = 0
    order = list(range(len(machines)))
    while made < 120:
        rng.shuffle(order)
        for mi in order:
            if made >= 120:
                break
            machine = machines[mi]
            member = members[rng.randrange(0, 40)]
            duration = timedelta(minutes=rng.choice([60, 90, 120]))
            start = cursors[mi]
            end = start + duration
            blocked_until = end + timedelta(minutes=machine.cooldown_minutes)
            hours = Decimal(str(duration.total_seconds())) / Decimal("3600")
            charge = (hours * machine.hourly_rate).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            Booking.objects.create(
                machine=machine, member=member, start_ts=start, end_ts=end,
                blocked_until=blocked_until, status="active",
                credits_charged=charge,
            )
            member.credits = (member.credits - charge).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            member.save(update_fields=["credits"])
            gap = timedelta(minutes=rng.choice([60, 90, 120, 180]))
            cursors[mi] = blocked_until + gap
            made += 1
    return {
        "machines": Machine.objects.count(),
        "members": Member.objects.count(),
        "bookings": Booking.objects.count(),
        "badges": Badge.objects.count(),
        "consumables": Consumable.objects.count(),
    }


if __name__ == "__main__":
    import os

    import django

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    django.setup()
    print(seed())
