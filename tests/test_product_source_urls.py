"""User-supplied source URLs are validated without making network calls."""

from app.products.schema import UnifiedProduct
from app.products.validator import ProductValidator


def _product(url):
    return UnifiedProduct(name="Test product", source_id="test", source_type="test", source_url=url)


def test_accepts_http_https_and_optional_source():
    for url in (None, "https://shop.example/item", "http://shop.example:8080/item"):
        valid, errors = ProductValidator().validate([_product(url)])
        assert len(valid) == 1
        assert not any(error.rule == "url_valid" for error in errors)


def test_rejects_malformed_non_http_and_credentialed_urls_without_leaking_value():
    for url in (
        "ftp://shop.example/item",
        "file:///x",
        "https:///missing-host",
        "https://user:secret@shop.example/item",
        "https://shop.example:99999/item",
        "https://shop.example/item with spaces",
        "https://[malformed/",
        "https://shop.example/\titem",
    ):
        valid, errors = ProductValidator().validate([_product(url)])
        assert not valid, url
        url_errors = [error for error in errors if error.rule == "url_valid"]
        assert len(url_errors) == 1, url
        assert "secret" not in url_errors[0].message
