from __future__ import annotations

import re
from dataclasses import dataclass

from app.utils.prices import parse_price

# Never consume line breaks as thousands separators. Require a currency.
PRICE_RE = re.compile(
    r"(?<![\w.,+-])(?:([£$€])[^\S\r\n]*)?"
    r"(\d[\d ,.\u00a0\u202f]{0,30}\d|\d)"
    r"[^\S\r\n]*(₽|руб\.?|р\.?|rub|£|gbp|usd|eur|в‚Ѕ|СЂСѓР±\.?|СЂ\.?|СЂ)?"
    r"(?=\s|$|[;:!?).,])",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class PriceCandidate:
    value: float
    raw: str
    currency: str
    start: int
    end: int


def extract_price_candidates(text: str) -> list[PriceCandidate]:
    text = (text or "").replace("\u00c2\u00a3", "£").replace("\u0412\u0408", "£")
    candidates: list[PriceCandidate] = []
    for match in PRICE_RE.finditer(text):
        leading_currency = match.group(1) or ""
        amount = parse_price(match.group(2))
        trailing_currency = match.group(3) or ""
        if not leading_currency and not trailing_currency:
            continue
        if amount is None:
            continue
        candidates.append(
            PriceCandidate(
                value=float(amount),
                raw=match.group(0),
                currency=_normalize_currency(leading_currency or trailing_currency),
                start=match.start(),
                end=match.end(),
            )
        )
    return candidates


def _normalize_currency(raw: str) -> str:
    value = raw.lower()
    if value in {"£", "gbp"}:
        return "GBP"
    if value in {"$", "usd"}:
        return "USD"
    if value in {"€", "eur"}:
        return "EUR"
    return "RUB"
