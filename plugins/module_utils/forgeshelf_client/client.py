"""HTTP client for the Forgeshelf API (/api/v1)."""

from __future__ import annotations

import html
import http.client
import json
import re
import ssl
import urllib.parse
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

from ansible.module_utils.common.warnings import warn

# Responses larger than this are refused (a misbehaving server or proxy
# streaming an unbounded body).
MAX_RESPONSE_BYTES = 64 * 1024 * 1024
READ_CHUNK_BYTES = 1024 * 1024
# Server error bodies are reported in module messages: keep them short.
MAX_ERROR_BODY_BYTES = 1000
# Read a bit more than reported so that a secret cut by the limit is still masked.
MAX_ERROR_SCAN_BYTES = 64 * 1024

SESSION_COOKIE = "forgeshelf_session"

_OTHER_SCHEME = re.compile(r"[a-z][a-z0-9+.-]*:(?!\d|$)", re.IGNORECASE)
_INVALID_URL = (
    "url must be an http(s) URL without credentials, query, fragment, spaces "
    "or control characters"
)


def path_segment(value: Any) -> str:
    """Encode a value used as one segment of an API path."""
    if value is None:
        raise ValueError("Missing path segment")
    segment = str(value)
    if segment in ("", ".", ".."):
        raise ValueError(f"Invalid path segment: {segment!r}")
    return urllib.parse.quote(segment, safe="")


_SECRET_KEY = re.compile(
    r"(^|_)(password|token|secret|secret_id|secret_key|access_token)$",
    re.IGNORECASE,
)
# Shorter secrets are not searched as raw substrings: that would garble
# messages and give the secret away.
MIN_MASKED_SUBSTRING = 8
# Escaped forms of a shorter secret are only masked from this length on, so
# that a one-character secret does not mask every escaped quote.
MIN_MASKED_FORM = 4
MASK = "********"


def _url_credentials(url: str) -> set[str]:
    try:
        parts = urllib.parse.urlsplit(url)
        userinfo = {parts.username, parts.password} if "@" in parts.netloc else set()
    except ValueError:
        return set()
    return {v for u in userinfo if u for v in (u, urllib.parse.unquote(u))}


def _secret_values(value: Any, secret: bool = False, key: str = "") -> set[str]:
    """Values held under secret-looking keys of a request body, and the
    userinfo of its URLs."""
    if isinstance(value, dict):
        found = set()
        for k, item in value.items():
            k = str(k)
            hidden = secret or key == "headers" or bool(_SECRET_KEY.search(k))
            found |= _secret_values(item, hidden, k)
        return found
    if isinstance(value, list):
        return set().union(*(_secret_values(item, secret, key) for item in value))
    if secret and isinstance(value, (str, int, float)) and not isinstance(value, bool):
        return {str(value)} if str(value) else set()
    if isinstance(value, str) and key.lower().endswith("url"):
        return _url_credentials(value)
    return set()


def _secret_forms(secret: str) -> set[str]:
    """Forms of a secret echoed by a server: raw, JSON-escaped once or more,
    Python repr and HTML-escaped."""
    escaped = html.escape(secret)
    forms = {secret, escaped, escaped.replace("&#x27;", "&#39;"), repr(secret)[1:-1]}
    for ensure_ascii in (True, False):
        form = secret
        for _level in range(3):
            form = json.dumps(form, ensure_ascii=ensure_ascii)[1:-1]
            forms.add(form)
            forms.add(
                form.replace("&", "\\u0026")
                .replace("<", "\\u003c")
                .replace(">", "\\u003e")
            )
            forms.add(form.replace("/", "\\/"))
    if len(secret) < MIN_MASKED_SUBSTRING:
        forms = {f for f in forms if f != secret and len(f) >= MIN_MASKED_FORM}
    return forms


def _masked_forms(secrets: list[str]) -> list[str]:
    """Forms to replace, longest secret first, then longest form first."""
    return [
        form
        for secret in secrets
        for form in sorted(_secret_forms(secret), key=len, reverse=True)
    ]


def _mask_text(text: str, forms: list[str]) -> str:
    for form in forms:
        text = text.replace(form, MASK)
    return text


def _mask_json(value: Any, secrets: list[str], forms: list[str]) -> Any:
    if isinstance(value, dict):
        return {k: _mask_json(v, secrets, forms) for k, v in value.items()}
    if isinstance(value, list):
        return [_mask_json(item, secrets, forms) for item in value]
    if isinstance(value, str):
        return MASK if value in secrets else _mask_text(value, forms)
    return value


def _unique_keys(pairs: list) -> dict:
    keys = [key for key, _value in pairs]
    if len(set(keys)) != len(keys):
        raise ValueError("Duplicate key")
    return dict(pairs)


def _error_body(error: HTTPError, secrets: set[str] = frozenset()) -> str:
    """Bounded error message with the request's secrets masked, in case the
    server echoes the request in a form no_log would not catch. Forgeshelf
    answers errors as {"error": "..."}: only that message is kept."""
    try:
        with error:
            raw = error.read(MAX_ERROR_SCAN_BYTES + 1)
    except (http.client.HTTPException, OSError, ValueError) as exc:
        return f"<unreadable error body: {_short(exc)}>"
    body = raw.decode("utf-8", errors="replace")
    secrets = sorted(secrets, key=len, reverse=True)
    forms = _masked_forms(secrets)
    try:
        # Duplicate keys would hide a value from the parsed body.
        parsed = json.loads(body, object_pairs_hook=_unique_keys)
        masked = _mask_json(parsed, secrets, forms)
        if isinstance(masked, dict) and isinstance(masked.get("error"), str) and len(masked) == 1:
            body = masked["error"]
        else:
            body = json.dumps(masked, ensure_ascii=False)
        body = body.encode("utf-8", errors="replace").decode("utf-8")
    except (ValueError, RecursionError):
        for secret in secrets:
            for quoted in (json.dumps(secret), json.dumps(secret, ensure_ascii=False)):
                body = body.replace(quoted, f'"{MASK}"')
    body = _mask_text(body, forms)
    if len(raw) > MAX_ERROR_SCAN_BYTES or len(body) > MAX_ERROR_BODY_BYTES:
        body = body[:MAX_ERROR_BODY_BYTES] + "... (truncated)"
    return body


def _bounded(text: str) -> str:
    if len(text) > MAX_ERROR_BODY_BYTES:
        return text[:MAX_ERROR_BODY_BYTES] + "... (truncated)"
    return text


def _short(error: Exception) -> str:
    """Describe a network error without repr(): a UnicodeError's repr embeds the
    whole string being encoded (e.g. a header holding the token)."""
    return _bounded(f"{type(error).__name__}: {error}")


def _read_bounded(response) -> bytes:
    chunks = []
    size = 0
    while True:
        chunk = response.read(READ_CHUNK_BYTES)
        if not chunk:
            break
        size += len(chunk)
        if size > MAX_RESPONSE_BYTES:
            raise ForgeshelfClientError(f"Response larger than {MAX_RESPONSE_BYTES} bytes")
        chunks.append(chunk)
    # read(amt) does not raise IncompleteRead on a body cut short: http.client
    # keeps the number of bytes still expected from Content-Length.
    remaining = getattr(response, "length", None)
    if isinstance(remaining, int) and remaining > 0:
        raise ForgeshelfClientError(
            f"Incomplete response: {remaining} bytes missing after {size}"
        )
    return b"".join(chunks)


def _origin(url: str) -> tuple:
    parts = urllib.parse.urlsplit(url)
    default_port = {"http": 80, "https": 443}.get(parts.scheme)
    return parts.scheme, parts.hostname or "", parts.port or default_port


def _session_token(set_cookie_headers: list[str]) -> str | None:
    for header in set_cookie_headers:
        name, _sep, rest = header.partition("=")
        if name.strip() == SESSION_COOKIE:
            value = rest.split(";", 1)[0].strip()
            return value or None
    return None


def _valid_token(token: str) -> bool:
    # Anything but printable ASCII makes http.client fail on the header, with
    # the token in its error.
    return token.isascii() and token.isprintable() and " " not in token


class ForgeshelfClientError(Exception):
    """Base exception for Forgeshelf client errors"""


class ForgeshelfAPIError(ForgeshelfClientError):
    """Error answered by the Forgeshelf API"""

    def __init__(self, status_code: int, message: str):
        self.status_code = status_code
        self.message = message
        super().__init__(f"API request failed with status {status_code}: {message}")


class _SameOriginRedirectHandler(HTTPRedirectHandler):
    """Refuse redirects to another scheme, host or port: the credentials and
    the session token would be sent there."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urllib.parse.urljoin(req.full_url, newurl)
        new = urllib.parse.urlsplit(target)
        try:
            same_origin = _origin(req.full_url) == _origin(target)
        except ValueError:
            same_origin = False
        if not same_origin or "@" in new.netloc:
            fp.close()
            old = urllib.parse.urlsplit(req.full_url)
            raise ForgeshelfClientError(
                _bounded(
                    f"Refusing to follow a redirect from {old.scheme}://{old.hostname} "
                    f"to {new.scheme}://{new.hostname}"
                )
            )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class ForgeshelfClient:
    """Client of the Forgeshelf API.

    Authenticates with a session token (a JWT) when one is given, or signs in
    with the username and password and uses the session token it receives.
    Sessions are stateless JWTs: there is nothing to sign out from.
    """

    def __init__(
        self,
        url: str,
        username: str | None = None,
        password: str | None = None,
        token: str | None = None,
        timeout: int = 30,
        validate_certs: bool = True,
    ):
        if not url:
            raise ValueError("url cannot be empty")
        if not token and not (username and password):
            raise ValueError("Provide either api_token or both api_username and api_password")
        if token and not _valid_token(token):
            raise ValueError("api_token must only contain printable ASCII characters")

        if not url.lower().startswith(("http://", "https://")):
            # A mistyped or other scheme ("https:/h", "ftp://h") would end up
            # in the path, credentials included.
            if _OTHER_SCHEME.match(url):
                raise ValueError(_INVALID_URL)
            url = f"https://{url}"
        try:
            parts = urllib.parse.urlsplit(url)
            _port = parts.port  # raises on an invalid port
        except ValueError:
            parts = None
        # Refused without quoting the URL, which may hold credentials.
        if (
            parts is None
            or parts.hostname in (None, "", "http", "https")
            or "@" in parts.netloc
            or "?" in url
            or "#" in url
            or not url.isprintable()
            or " " in url
        ):
            raise ValueError(_INVALID_URL)
        if parts.scheme.lower() == "http" and parts.hostname not in ("127.0.0.1", "::1", "localhost"):
            warn(
                "The Forgeshelf API is reached over plain HTTP: the credentials "
                "and the session token are sent unencrypted."
            )

        self.base_url = url.rstrip("/")
        self._username = username
        self._password = password
        self._token = token
        self.timeout = timeout

        context = None
        if not validate_certs:
            context = ssl.create_default_context()
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
        self._opener = build_opener(HTTPSHandler(context=context), _SameOriginRedirectHandler())

    def _secrets(self, body: Any) -> set[str]:
        secrets = _secret_values(body)
        secrets |= {v for v in (self._password, self._token) if v}
        return secrets

    def _login(self) -> None:
        body = {"username": self._username, "password": self._password}
        req = Request(
            f"{self.base_url}/api/v1/auth/login",
            data=json.dumps(body).encode("utf-8"),
            method="POST",
        )
        req.add_header("Content-Type", "application/json; charset=utf-8")
        req.add_header("Accept", "application/json")
        try:
            with self._opener.open(req, timeout=self.timeout) as resp:
                _read_bounded(resp)
                token = _session_token(resp.headers.get_all("Set-Cookie") or [])
        except HTTPError as e:
            raise ForgeshelfAPIError(e.code, "Sign-in failed: " + _error_body(e, self._secrets(body)))
        except URLError as e:
            raise ForgeshelfClientError(f"Sign-in request failed: {_bounded(str(e.reason))}")
        except (http.client.HTTPException, OSError, ValueError) as e:
            raise ForgeshelfClientError(f"Sign-in request failed: {_short(e)}")
        if not token or not _valid_token(token):
            raise ForgeshelfClientError(f"Sign-in did not return a {SESSION_COOKIE} session")
        self._token = token

    def request(self, method: str, path: str, body: Any = None) -> Any:
        """Call the API: path is relative to /api/v1 (e.g. "/sources")."""
        if self._token is None:
            self._login()

        data = None if body is None else json.dumps(body).encode("utf-8")
        req = Request(f"{self.base_url}/api/v1{path}", data=data, method=method)
        req.add_header("Accept", "application/json")
        if data is not None:
            req.add_header("Content-Type", "application/json; charset=utf-8")
        req.add_header("Authorization", f"Bearer {self._token}")

        try:
            with self._opener.open(req, timeout=self.timeout) as response:
                status = response.getcode()
                content = _read_bounded(response).decode("utf-8")
        except HTTPError as e:
            raise ForgeshelfAPIError(e.code, _error_body(e, self._secrets(body)))
        except URLError as e:
            raise ForgeshelfClientError(f"Request failed: {_bounded(str(e.reason))}")
        except (http.client.HTTPException, OSError, ValueError) as e:
            raise ForgeshelfClientError(f"Request failed: {_short(e)}")

        if status == 204 or not content:
            return None
        try:
            return json.loads(content)
        except ValueError as e:
            raise ForgeshelfClientError(f"Failed to decode the response: {_short(e)}")
