"""T3: parse the POS values. Every function raises ValueError for a value it can't accept."""
from __future__ import annotations

import datetime as dt
from decimal import Decimal
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Tashkent")


def parse_sold_at(text: str) -> dt.datetime:
    """'2026-12-05 14:40:47', '05.12.2026 14:40:47' (Tashkent), '2026-12-05T09:40:47Z',
    '2026-12-05T14:40:47+05:00'  ->  timezone-aware datetime in Asia/Tashkent."""
    text = text.strip()

    try:
        value = dt.datetime.strptime(text, "%Y-%m-%d %H:%M:%S")
        return value.replace(tzinfo=TZ)
    except ValueError:
        pass

    try:
        value = dt.datetime.strptime(text, "%d.%m.%Y %H:%M:%S")
        return value.replace(tzinfo=TZ)
    except ValueError:
        pass

    try:
        value = dt.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ")
        value = value.replace(tzinfo=dt.timezone.utc)
        return value.astimezone(TZ)
    except ValueError:
        pass

    try:
        value = dt.datetime.fromisoformat(text)
        if value.tzinfo is None:
            raise ValueError("no offset in " + text)
        return value.astimezone(TZ)
    except ValueError:
        pass

    raise ValueError("bad sold_at value: " + text)


def business_date_of(ts: dt.datetime) -> dt.date:
    """The business day of a timestamp: it runs from 04:00 to 03:59:59 next day, Tashkent time."""
    local = ts.astimezone(TZ)
    shifted = local - dt.timedelta(hours=4)
    return shifted.date()


def parse_decimal(text: str) -> Decimal:
    """'12500' -> 12500, '0,848' -> 0.848, '-2' -> -2. Anything else -> ValueError."""
    text = text.strip()
    if text == "":
        raise ValueError("empty number")

    sign = ""
    body = text
    if body[0] == "-":
        sign = "-"
        body = body[1:]
    if body == "":
        raise ValueError("bad number: " + text)

    if "." in body:
        separator = "."
    elif "," in body:
        separator = ","
    else:
        separator = None

    if separator is None:
        if not body.isdigit():
            raise ValueError("bad number: " + text)
        normalized = sign + body
    else:
        parts = body.split(separator)
        if len(parts) != 2:
            raise ValueError("bad number: " + text)
        int_part, frac_part = parts
        if int_part == "" or frac_part == "":
            raise ValueError("bad number: " + text)
        if not (int_part.isdigit() and frac_part.isdigit()):
            raise ValueError("bad number: " + text)
        normalized = sign + int_part + "." + frac_part

    return Decimal(normalized)


def parse_qty(text: str, unit: str) -> Decimal:
    """Not 0; a whole number when unit == 'pcs'. Negative = refund."""
    value = parse_decimal(text)
    if value == 0:
        raise ValueError("qty must not be 0")
    if unit == "pcs" and value != value.to_integral_value():
        raise ValueError("qty must be a whole number for pcs")
    return value


def parse_price(text: str) -> Decimal:
    """Greater than 0."""
    value = parse_decimal(text)
    if value <= 0:
        raise ValueError("unit_price must be greater than 0")
    return value


def parse_discount(text: str) -> Decimal:
    """'' -> 0, '0.15' / '0,15' / '15%' -> 0.15. Must be >= 0 and < 1."""
    text = text.strip()
    if text == "":
        return Decimal("0")
    if text.endswith("%"):
        value = parse_decimal(text[:-1]) / Decimal("100")
    else:
        value = parse_decimal(text)
    if value < 0 or value >= 1:
        raise ValueError("bad discount: " + text)
    return value
