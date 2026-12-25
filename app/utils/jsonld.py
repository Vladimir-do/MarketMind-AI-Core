"""Small schema.org Product iterator for offline HTML extraction."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Iterator

    from bs4 import BeautifulSoup


def iter_jsonld_products(soup: BeautifulSoup) -> Iterator[dict[str, Any]]:
    """Yield Product nodes from JSON-LD objects, arrays and nested @graph containers."""
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            payload = json.loads(script.string or script.get_text() or "")
        except (ValueError, TypeError, RecursionError):
            continue
        pending = [payload]
        while pending:
            node = pending.pop()
            if isinstance(node, list):
                pending.extend(reversed(node))
            elif isinstance(node, dict):
                types = node.get("@type", [])
                if types == "Product" or isinstance(types, list) and "Product" in types:
                    yield node
                if isinstance(node.get("@graph"), (dict, list)):
                    pending.append(node["@graph"])


def first_offer(product: dict[str, Any]) -> dict[str, Any]:
    offers = product.get("offers")
    if isinstance(offers, list):
        offers = next((offer for offer in offers if isinstance(offer, dict)), None)
    return offers if isinstance(offers, dict) else {}
