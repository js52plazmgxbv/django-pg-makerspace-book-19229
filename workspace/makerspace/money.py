"""Money helpers for shop credits and material charges.

Every amount that reaches the database is a Decimal with two places.
The helpers in this module keep that rule in one place so the booking
service, the catalog pages, and the reporting code all round the same
way and print amounts in the same shape."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
MAX_AMOUNT = Decimal("999999.99")


def quantize_money(value):
    """Return value as a two place Decimal, rounding half up."""
    amount = value if isinstance(value, Decimal) else Decimal(str(value))
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def parse_money(raw, field="amount"):
    """Parse a request value into money, raising ValueError if invalid."""
    if raw is None or raw == "":
        raise ValueError(f"{field} is required")
    try:
        amount = Decimal(str(raw))
    except (InvalidOperation, ValueError):
        raise ValueError(f"{field} must be a decimal amount") from None
    if amount.is_nan() or amount.is_infinite():
        raise ValueError(f"{field} must be a finite amount")
    if abs(amount) > MAX_AMOUNT:
        raise ValueError(f"{field} is outside the supported range")
    return quantize_money(amount)


def format_money(value):
    """Format an amount for JSON payloads and page tables."""
    return f"{quantize_money(value):.2f}"


def sum_money(values):
    """Add an iterable of amounts and return a quantized total."""
    total = ZERO
    for value in values:
        total += quantize_money(value)
    return quantize_money(total)


def hourly_charge(hourly_rate, minutes):
    """Charge for a session length, prorated from the hourly rate."""
    if minutes < 0:
        raise ValueError("minutes must not be negative")
    hours = Decimal(str(minutes)) / Decimal("60")
    return quantize_money(hours * Decimal(str(hourly_rate)))


def session_charge(hourly_rate, start, end):
    """Charge for the interval between two datetimes."""
    seconds = Decimal(str((end - start).total_seconds()))
    if seconds < 0:
        raise ValueError("end must not be before start")
    return quantize_money(seconds / Decimal("3600") * Decimal(str(hourly_rate)))


def line_charge(unit_price, quantity):
    """Charge for a consumable line at the given quantity."""
    if quantity < 0:
        raise ValueError("quantity must not be negative")
    return quantize_money(Decimal(str(unit_price)) * Decimal(quantity))


def credit_band(balance):
    """Coarse balance band used by the member directory filters."""
    amount = quantize_money(balance)
    if amount < ZERO:
        return "overdrawn"
    if amount < Decimal("20.00"):
        return "low"
    if amount < Decimal("80.00"):
        return "steady"
    return "healthy"


def split_evenly(total, parts):
    """Split a total into equal cent amounts that add back exactly.

    The remainder cents go to the earliest shares, which keeps shared
    material purchases deterministic when a group splits a sheet of
    plywood or a spool of filament between members."""
    if parts <= 0:
        raise ValueError("parts must be positive")
    amount = quantize_money(total)
    cents = int((amount * 100).to_integral_value())
    sign = -1 if cents < 0 else 1
    base, remainder = divmod(abs(cents), parts)
    shares = []
    for index in range(parts):
        share_cents = base + (1 if index < remainder else 0)
        shares.append(quantize_money(Decimal(sign * share_cents) / Decimal(100)))
    return shares


def percentage(part, whole):
    """Return part as a percentage of whole with one decimal place."""
    whole_amount = Decimal(str(whole))
    if whole_amount == 0:
        return Decimal("0.0")
    ratio = Decimal(str(part)) / whole_amount * Decimal("100")
    return ratio.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
