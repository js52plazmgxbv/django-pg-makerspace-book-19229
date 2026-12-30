"""Serializers for the read side API endpoints.

The long standing catalog endpoints keep their original hand shaped
payloads. Newer read endpoints use these serializers so field types
stay consistent and money always renders with two decimal places."""
from rest_framework import serializers

from .models import Booking, Consumable, Lockout, Machine, Member, Outbox


def money_field():
    """Decimal field that renders shop money with two places."""
    return serializers.DecimalField(
        max_digits=8, decimal_places=2, coerce_to_string=True
    )


class MachineSerializer(serializers.ModelSerializer):
    hourly_rate = money_field()

    class Meta:
        model = Machine
        fields = [
            "id", "name", "kind", "tier", "cooldown_minutes",
            "hourly_rate", "status",
        ]


class MemberSerializer(serializers.ModelSerializer):
    credits = money_field()

    class Meta:
        model = Member
        fields = ["id", "name", "email", "credits"]


class ConsumableSerializer(serializers.ModelSerializer):
    unit_price = money_field()

    class Meta:
        model = Consumable
        fields = ["id", "name", "unit_price"]


class BookingSerializer(serializers.ModelSerializer):
    machine_name = serializers.CharField(source="machine.name", read_only=True)
    member_name = serializers.CharField(source="member.name", read_only=True)
    credits_charged = money_field()
    material_total = money_field()

    class Meta:
        model = Booking
        fields = [
            "id", "machine_id", "machine_name", "member_id", "member_name",
            "start_ts", "end_ts", "blocked_until", "status",
            "credits_charged", "material_total", "created_at",
        ]


class LockoutSerializer(serializers.ModelSerializer):
    machine_name = serializers.CharField(source="machine.name", read_only=True)

    class Meta:
        model = Lockout
        fields = [
            "id", "machine_id", "machine_name", "start_ts", "end_ts",
            "reason", "supervisor", "created_at",
        ]


class OutboxSerializer(serializers.ModelSerializer):
    payload = serializers.JSONField()

    class Meta:
        model = Outbox
        fields = ["id", "kind", "booking_id", "member_id", "payload", "created_at"]


class QuoteLineSerializer(serializers.Serializer):
    consumable_id = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1, max_value=999)


class QuoteRequestSerializer(serializers.Serializer):
    lines = QuoteLineSerializer(many=True)

    def validate_lines(self, value):
        if not value:
            raise serializers.ValidationError("lines must not be empty")
        return value
