import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import MagicMock
from urllib.request import Request

import pytest

from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client.client import (
    MASK,
    ForgeshelfAPIError,
    ForgeshelfClient,
    ForgeshelfClientError,
    _SameOriginRedirectHandler,
    _session_token,
    _short,
    path_segment,
)


class _Handler(BaseHTTPRequestHandler):
    routes = {}
    seen = []

    def log_message(self, *args):
        pass

    def _respond(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length).decode() if length else ""
        _Handler.seen.append((self.command, self.path, self.headers.get("Authorization"), body))
        status, headers, payload = self.routes.get((self.command, self.path), (404, {}, b'{"error":"not found"}'))
        self.send_response(status)
        for name, value in headers.items():
            for item in value if isinstance(value, list) else [value]:
                self.send_header(name, item)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    do_GET = do_POST = do_PUT = do_DELETE = _respond


@pytest.fixture
def server():
    _Handler.routes = {}
    _Handler.seen = []
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    yield httpd
    httpd.shutdown()
    httpd.server_close()


def _login_route(token="jwt-token-123"):
    return {
        ("POST", "/api/v1/auth/login"): (
            200,
            {"Set-Cookie": ["other=1; Path=/", f"forgeshelf_session={token}; HttpOnly; Path=/api"]},
            b'{"expiresAt":"2026-12-14T00:00:00Z"}',
        )
    }


def _client(server, **kwargs):
    kwargs.setdefault("username", "admin")
    kwargs.setdefault("password", "s3cret-password")
    return ForgeshelfClient(f"http://127.0.0.1:{server.server_port}", **kwargs)


class TestUrl:
    @pytest.mark.parametrize(
        "url",
        [
            "https://admin:pw@h",
            "admin:pw@h",
            "ftp://h",
            "https:/h",
            "https://h?x=1",
            "https://h#x",
            "https://h:99999",
            "https://h/a b",
            "https://h\n",
            "",
        ],
    )
    def test_invalid_urls_are_refused_without_quoting(self, url):
        with pytest.raises(ValueError) as exc:
            ForgeshelfClient(url, token="t")
        assert "pw" not in str(exc.value)

    def test_scheme_is_added(self):
        client = ForgeshelfClient("packages.example.org/", token="t")
        assert client.base_url == "https://packages.example.org"

    @pytest.mark.parametrize("token", ["a b", "abc\n", "abc\u200b"])
    def test_invalid_tokens_are_refused(self, token):
        with pytest.raises(ValueError):
            ForgeshelfClient("https://h", token=token)

    def test_credentials_are_required(self):
        with pytest.raises(ValueError):
            ForgeshelfClient("https://h", username="admin")


class TestRequests:
    def test_signs_in_and_sends_the_session_as_bearer(self, server):
        _Handler.routes = {**_login_route(), ("GET", "/api/v1/sources"): (200, {}, b"[]")}
        assert _client(server).request("GET", "/sources") == []
        assert _Handler.seen[0][:2] == ("POST", "/api/v1/auth/login")
        assert json.loads(_Handler.seen[0][3]) == {"username": "admin", "password": "s3cret-password"}
        assert _Handler.seen[1][2] == "Bearer jwt-token-123"

    def test_token_skips_the_sign_in(self, server):
        _Handler.routes = {("GET", "/api/v1/forges"): (200, {}, b"[]")}
        _client(server, username=None, password=None, token="given-jwt").request("GET", "/forges")
        assert [s[1] for s in _Handler.seen] == ["/api/v1/forges"]
        assert _Handler.seen[0][2] == "Bearer given-jwt"

    def test_sign_in_without_session_cookie_fails(self, server):
        _Handler.routes = {("POST", "/api/v1/auth/login"): (200, {}, b"{}")}
        with pytest.raises(ForgeshelfClientError, match="session"):
            _client(server).request("GET", "/sources")

    def test_sign_in_failure_masks_the_password(self, server):
        _Handler.routes = {
            ("POST", "/api/v1/auth/login"): (401, {}, b'{"error":"bad password s3cret-password"}')
        }
        with pytest.raises(ForgeshelfAPIError) as exc:
            _client(server).request("GET", "/sources")
        assert exc.value.status_code == 401
        assert "s3cret-password" not in str(exc.value)
        assert MASK in str(exc.value)

    def test_api_error_keeps_only_the_error_message(self, server):
        _Handler.routes = {**_login_route(), ("POST", "/api/v1/sources"): (400, {}, b'{"error":"select at least one package format"}')}
        with pytest.raises(ForgeshelfAPIError) as exc:
            _client(server).request("POST", "/sources", {"owner": "cli"})
        assert exc.value.message == "select at least one package format"

    def test_api_error_masks_the_session_token(self, server):
        _Handler.routes = {**_login_route("jwt-token-123"), ("GET", "/api/v1/sources"): (500, {}, b'{"error":"bad header Bearer jwt-token-123"}')}
        with pytest.raises(ForgeshelfAPIError) as exc:
            _client(server).request("GET", "/sources")
        assert "jwt-token-123" not in exc.value.message

    def test_no_content(self, server):
        _Handler.routes = {**_login_route(), ("DELETE", "/api/v1/sources/x"): (204, {}, b"")}
        assert _client(server).request("DELETE", "/sources/x") is None

    def test_invalid_json_response(self, server):
        _Handler.routes = {**_login_route(), ("GET", "/api/v1/sources"): (200, {}, b"not json")}
        with pytest.raises(ForgeshelfClientError, match="decode"):
            _client(server).request("GET", "/sources")

    def test_cross_origin_redirect_is_refused(self, server):
        _Handler.routes = {**_login_route(), ("GET", "/api/v1/sources"): (302, {"Location": "http://evil.example/steal"}, b"")}
        with pytest.raises(ForgeshelfClientError, match="Refusing to follow a redirect"):
            _client(server).request("GET", "/sources")

    def test_connection_error(self):
        client = ForgeshelfClient("http://127.0.0.1:9", token="t", timeout=2)
        with pytest.raises(ForgeshelfClientError, match="Request failed"):
            client.request("GET", "/sources")


class TestHelpers:
    @pytest.mark.parametrize(
        "headers, expected",
        [
            (["forgeshelf_session=abc; Path=/api"], "abc"),
            (["a=1", "forgeshelf_session=xyz"], "xyz"),
            (["forgeshelf_session=; Max-Age=0"], None),
            ([], None),
        ],
    )
    def test_session_token(self, headers, expected):
        assert _session_token(headers) == expected

    def test_path_segment(self):
        assert path_segment("a/b") == "a%2Fb"
        for value in (None, "", ".", ".."):
            with pytest.raises(ValueError):
                path_segment(value)

    def test_short_never_uses_repr(self):
        error = UnicodeEncodeError("latin-1", "Bearer SECRET\u200b", 13, 14, "ordinal not in range")
        assert "SECRET" not in _short(error)

    def test_redirect_handler_refuses_another_port(self):
        handler = _SameOriginRedirectHandler()
        with pytest.raises(ForgeshelfClientError):
            handler.redirect_request(Request("https://h/x"), MagicMock(), 302, "", {}, "https://h:8443/x")
