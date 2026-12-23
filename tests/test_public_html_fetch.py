"""Offline safety regressions for the universal parser's HTTP fetch."""

from unittest.mock import MagicMock, patch

import pytest

from app.universal_parsing_core import UniversalHtmlParser
from app.utils import public_http


def _response(status, headers, body=b""):
    response = MagicMock()
    response.status = status
    response.getheader.side_effect = lambda name, default=None: headers.get(name, default)
    response.headers.get_content_charset.return_value = None
    response.read.return_value = body
    return response


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/",
        "http://[::1]/",
        "https://user:pass@shop.example/",
        "https://shop.example:8443/",
        "file:///x",
    ],
)
def test_invalid_or_private_url_is_rejected_before_connection(url):
    with (
        patch.object(public_http, "_PublicHTTPSConnection") as https,
        patch.object(public_http, "_PublicHTTPConnection") as http,
        pytest.raises(ValueError),
    ):
        public_http.fetch_public_html(url)

    https.assert_not_called()
    http.assert_not_called()


def test_redirect_to_private_address_is_rejected():
    with patch.object(public_http, "_PublicHTTPSConnection") as connector:
        connector.return_value.getresponse.return_value = _response(302, {"Location": "http://127.0.0.1/"})
        result = UniversalHtmlParser().parse("https://shop.example/item")
    assert not result.success
    assert "public unicast" in result.errors[0]
    connector.assert_called_once()


def test_cross_origin_redirect_drops_caller_headers_and_cookies_and_keeps_final_url():
    with patch.object(public_http, "_PublicHTTPSConnection") as connector:
        connection = connector.return_value
        connection.getresponse.side_effect = [
            _response(302, {"Location": "https://cdn.shop.example/new"}),
            _response(200, {"Content-Type": "text/html"}, b"<h1>Product</h1>"),
        ]
        html, final_url = public_http.fetch_public_html(
            "https://shop.example/start",
            headers={"Authorization": "Bearer fake", "X-Custom": "private", "Host": "localhost"},
            cookies={"session": "secret"},
        )
    first, second = [call.kwargs["headers"] for call in connection.request.call_args_list]
    assert first["Authorization"] == "Bearer fake"
    assert first["Cookie"] == "session=secret"
    assert "Host" not in first
    assert "Authorization" not in second
    assert "Cookie" not in second
    assert "X-Custom" not in second
    assert html == "<h1>Product</h1>"
    assert final_url == "https://cdn.shop.example/new"


def test_html_read_size_is_bounded():
    with (
        patch.object(public_http, "_MAX_HTML_BYTES", 10),
        patch.object(public_http, "_PublicHTTPSConnection") as connector,
        pytest.raises(ValueError, match="size limit"),
    ):
        response = _response(200, {"Content-Type": "text/html"}, b"x" * 11)
        connector.return_value.getresponse.return_value = response
        public_http.fetch_public_html("https://shop.example/item")
    response.read.assert_called_once_with(11)
