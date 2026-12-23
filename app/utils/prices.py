"""Conservative price normalization shared by the generic HTML parsers."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

_CURRENCY = r"(?:₽|руб\.?|р\.?|rub|£|\$|€|gbp|usd|eur)"
_GROUPED = r"\d{1,3}(?P<separator>[ ,.])\d{3}(?:(?P=separator)\d{3})*"


def parse_price(raw: object) -> Decimal | None:
    """Parse a single nonnegative amount; reject ranges and malformed grouping."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float, Decimal)):
        text = str(raw)
    elif isinstance(raw, str):
        text = raw.strip().replace("\u00a0", " ").replace("\u202f", " ")
        text = re.sub(rf"^{_CURRENCY}\s*|\s*{_CURRENCY}$", "", text, flags=re.I)
    else:
        return None
    if not re.fullmatch(r"[0-9][0-9 ,.]*", text) or len(text) > 40:
        return None

    # Last separator with one or two trailing digits is the decimal marker.
    match = re.fullmatch(r"(.+)([.,])(\d{1,2})", text)
    fraction = ""
    if match:
        text, decimal_separator, digits = match.groups()
        if decimal_separator in text:
            return None
        fraction = "." + digits
    if not text.isdigit() and not re.fullmatch(_GROUPED, text):
        return None
    integer = re.sub(r"[ ,.]", "", text)
    try:
        amount = Decimal(integer + fraction)
        return amount if amount.is_finite() and amount >= 0 else None
    except InvalidOperation:
        return None
