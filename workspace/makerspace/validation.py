"""Request parsing helpers shared by the API views.

Views stay thin when the fiddly parts of reading a request live here:
ISO datetimes with offsets, integer query parameters with bounds, and
the small set of filter values the catalog controls accept."""
from datetime import datetime, timezone as dt_timezone

from django.utils import timezone

TRUE_VALUES = {"1", "true", "yes", "on"}
FALSE_VALUES = {"0", "false", "no", "off", ""}


def parse_datetime(raw, field):
    """Parse an ISO 8601 datetime and return an aware UTC value."""
    if raw is None or raw == "":
        raise ValueError(f"{field} is required")
    text = str(raw).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        value = datetime.fromisoformat(text)
    except ValueError:
        raise ValueError(f"{field} must be an ISO 8601 datetime") from None
    if timezone.is_naive(value):
        value = value.replace(tzinfo=dt_timezone.utc)
    return value.astimezone(dt_timezone.utc)


def parse_window(data, start_field="start_ts", end_field="end_ts"):
    """Parse a start and end pair and check the order."""
    start = parse_datetime(data.get(start_field), start_field)
    end = parse_datetime(data.get(end_field), end_field)
    if end <= start:
        raise ValueError(f"{end_field} must be after {start_field}")
    return start, end


def parse_int(raw, field, default=None, minimum=None, maximum=None):
    """Parse an integer parameter with optional bounds."""
    if raw is None or raw == "":
        if default is not None:
            return default
        raise ValueError(f"{field} is required")
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ValueError(f"{field} must be a whole number") from None
    if minimum is not None and value < minimum:
        raise ValueError(f"{field} must be at least {minimum}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{field} must be at most {maximum}")
    return value


def parse_bool(raw, field, default=False):
    """Parse the boolean spellings the shop pages send."""
    if raw is None:
        return default
    text = str(raw).strip().lower()
    if text in TRUE_VALUES:
        return True
    if text in FALSE_VALUES:
        return False
    raise ValueError(f"{field} must be a boolean value")


def parse_choice(raw, field, choices, default=None):
    """Return raw when it is one of the accepted filter values."""
    if raw is None or raw == "":
        return default
    value = str(raw).strip().lower()
    if value not in choices:
        accepted = ", ".join(sorted(choices))
        raise ValueError(f"{field} must be one of: {accepted}")
    return value


def clean_text(raw, field, max_length=200, default=""):
    """Trim a free text field and enforce its stored length."""
    if raw is None:
        return default
    text = str(raw).strip()
    if len(text) > max_length:
        raise ValueError(f"{field} must be at most {max_length} characters")
    return text


def pagination(params, default_size=50, max_size=200):
    """Read page and page_size query parameters into slice bounds."""
    page = parse_int(params.get("page"), "page", default=1, minimum=1)
    size = parse_int(
        params.get("page_size"),
        "page_size",
        default=default_size,
        minimum=1,
        maximum=max_size,
    )
    offset = (page - 1) * size
    return {"page": page, "page_size": size, "offset": offset, "limit": size}


def page_payload(items, total, paging):
    """Wrap one page of items with its paging metadata."""
    pages = (total + paging["page_size"] - 1) // paging["page_size"] if total else 0
    return {
        "count": total,
        "page": paging["page"],
        "page_size": paging["page_size"],
        "pages": pages,
        "results": items,
    }
