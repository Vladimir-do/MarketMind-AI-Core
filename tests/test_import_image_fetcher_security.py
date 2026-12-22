"""Offline regression tests for safe server-side product-image discovery."""

from __future__ import annotations

import socket
from unittest.mock import MagicMock, patch

from app.importers import image_fetcher


def _address(ip):
    return (socket.AF_INET, socket.SOCK_STREAM, 0, "", (ip, 443))


def test_private_literal_and_invalid_urls_are_rejected_without_fetch():
    for url in (
        "http://127.0.0.1/",
        "http://[::1]/",
        "http://10.0.0.1/",
        "http://169.254.169.254/",
        "https://user:pass@shop.example/",
        "https://shop.example:99999/",
        "https://[malformed/",
        "file:///x",
    ):
        with patch.object(image_fetcher, "_fetch_source") as fetch:
            assert image_fetcher.resolve_image_url_from_source(url) is None
            fetch.assert_not_called()


def test_mixed_dns_answers_fail_before_connecting():
    with (
        patch.object(
            image_fetcher.socket, "getaddrinfo", return_value=[_address("93.184.216.34"), _address("10.0.0.1")]
        ),
        patch.object(image_fetcher.socket, "socket") as socket_factory,
    ):
        try:
            image_fetcher._connect_public("shop.example", 443, 12)
        except OSError:
            pass
        else:
            raise AssertionError("Mixed public/private DNS answers must be rejected")
        socket_factory.assert_not_called()


def test_connect_uses_vetted_numeric_address_without_second_dns_lookup():
    with (
        patch.object(image_fetcher.socket, "getaddrinfo", return_value=[_address("93.184.216.34")]) as resolver,
        patch.object(image_fetcher.socket, "socket") as socket_factory,
    ):
        sock = image_fetcher._connect_public("shop.example", 443, 12)
        resolver.assert_called_once_with("shop.example", 443, type=socket.SOCK_STREAM)
        sock.connect.assert_called_once_with(("93.184.216.34", 443))
        socket_factory.assert_called_once()


def _response(status, headers, body=b""):
    response = MagicMock()
    response.status = status
    response.getheader.side_effect = lambda name, default=None: headers.get(name, default)
    response.read.return_value = body
    return response


def test_private_redirect_is_rejected_before_another_connection():
    with patch.object(image_fetcher, "_PublicHTTPSConnection") as connector:
        connector.return_value.getresponse.return_value = _response(302, {"Location": "http://127.0.0.1/"})
        assert image_fetcher._fetch_source("https://shop.example/item") is None
        connector.assert_called_once()


def test_relative_image_uses_final_redirect_url_without_resolving_cdn():
    with (
        patch.object(image_fetcher, "_PublicHTTPSConnection") as connector,
        patch.object(image_fetcher.socket, "getaddrinfo") as resolver,
    ):
        connector.return_value.getresponse.side_effect = [
            _response(302, {"Location": "https://cdn.shop.example/items/page"}),
            _response(200, {"Content-Type": "text/html"}, b'<meta property="og:image" content="photo.png">'),
        ]
        image_fetcher._resolve_image_url_cached.cache_clear()
        try:
            assert (
                image_fetcher.resolve_image_url_from_source("https://shop.example/item")
                == "https://cdn.shop.example/items/photo.png"
            )
            assert connector.call_count == 2
            resolver.assert_not_called()
        finally:
            image_fetcher._resolve_image_url_cached.cache_clear()


def test_tls_uses_original_hostname_for_certificate_verification():
    raw_socket = MagicMock()
    with (
        patch.object(image_fetcher, "_connect_public", return_value=raw_socket),
        patch.object(image_fetcher.ssl, "create_default_context") as context,
    ):
        connection = image_fetcher._PublicHTTPSConnection("shop.example", port=443, timeout=12)
        connection.connect()
        context.return_value.wrap_socket.assert_called_once_with(raw_socket, server_hostname="shop.example")


def test_nonstandard_port_and_redirect_loop_are_bounded():
    with patch.object(image_fetcher, "_PublicHTTPSConnection") as connector:
        assert image_fetcher._fetch_source("https://shop.example:8443/item") is None
        connector.assert_not_called()
        connector.return_value.getresponse.return_value = _response(302, {"Location": "/item"})
        assert image_fetcher._fetch_source("https://shop.example/item") is None
        assert connector.call_count == image_fetcher._MAX_REDIRECTS + 1
