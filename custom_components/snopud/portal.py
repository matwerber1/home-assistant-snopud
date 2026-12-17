"""Single-session MySnoPUD client. Run only in an executor."""

import http.cookiejar
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from functools import cached_property
from math import ceil

from .discovery import accounts
from .forms import catalog, login, selection
from .intervals import PACIFIC

BASE = "https://my.snopud.com"


class AuthenticationRequired(Exception):
    """Manual reauthentication required."""


class SessionExpired(Exception):
    """The portal no longer accepts this session for usage requests."""


class MeterUnavailable(ValueError):
    """The selected meter was not found."""


class RateLimited(Exception):
    """Retry only after the indicated delay."""


def retry_seconds(value):
    if value and value.isdecimal():
        return int(value)
    try:
        return max(
            0,
            int((parsedate_to_datetime(value) - datetime.now(UTC)).total_seconds()) + 1,
        )
    except (TypeError, ValueError, OverflowError):
        return 0


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class RequestGate:
    """Pace independent cookie jars together, including during rate limits."""

    def __init__(self):
        self.lock = threading.Lock()
        self.last = 0.0
        self.after = 0.0

    def run(self, request, *args):
        with self.lock:
            now = time.monotonic()
            if self.after > now:
                raise RateLimited(ceil(self.after - now))
            time.sleep(max(0, self.last + 2 - now))
            try:
                return request(*args)
            except RateLimited as exc:
                self.after = time.monotonic() + max(3600, exc.args[0])
                raise
            finally:
                self.last = time.monotonic()


class Portal:
    def __init__(self, credentials, gate=None):
        self.credentials = credentials
        self.form = None
        self.gate = gate or RequestGate()

    @cached_property
    def opener(self):
        """Load system TLS certificates on the first executor request."""
        return urllib.request.build_opener(
            NoRedirect(), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )

    def request(self, path, data=None, referer="/Dashboard"):
        """Serialize requests with a two-second quiet period and no retries."""
        return self.gate.run(self._request, path, data, referer)

    def _request(self, path, data, referer):
        headers = {
            "Referer": BASE + referer,
            "Origin": BASE,
            "X-Requested-With": "XMLHttpRequest",
        }
        req = urllib.request.Request(
            BASE + path,
            urllib.parse.urlencode(data).encode() if data else None,
            headers,
        )
        try:
            with self.opener.open(req, timeout=60) as response:
                body = response.read(4_000_001)
                if len(body) > 4_000_000:
                    raise ValueError
                return body.decode("utf-8-sig")
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 503) or exc.headers.get("Retry-After"):
                raise RateLimited(
                    retry_seconds(exc.headers.get("Retry-After"))
                ) from None
            if exc.code in (301, 302, 303, 307, 308, 401, 403):
                if path.startswith("/Usage/"):
                    raise SessionExpired from None
                raise AuthenticationRequired from None
            raise

    def authenticate(self):
        """Start a clean cookie session using the saved config entry."""
        self.form = None
        self.__dict__.pop("opener", None)
        user = self.credentials
        fields = login(self.request("/", referer="/"), user["email"], user["password"])
        result = self.request("/Home/Login", fields, "/")
        if result.strip().startswith("{"):
            flags = json.loads(result)
            if any(
                flags.get(k)
                for k in (
                    "LoginErrorMessage",
                    "SecretQuestionError",
                    "RecaptchaOnLogin",
                    "PasswordExpiredModalData",
                    "TwoFactorRendered",
                )
            ):
                raise AuthenticationRequired
        page = self.request("/Dashboard")
        if 'name="LoginPassword"' in page:
            raise AuthenticationRequired
        return page

    def refresh_catalog(self):
        response = self.request("/Usage/InitializeDownloadSettings")
        self.check_session(response)
        fields, meters = catalog(response)
        if self.meter is not None and self.meter not in meters:
            raise MeterUnavailable
        self.form = selection(fields, meters, self.meter)
        self.listed = frozenset(meters)
        self.catalog_date = datetime.now(PACIFIC).date()

    def discover(self):
        """Find account memberships from validated electric exports, never form order."""
        self.authenticate()
        self.meter = None
        self.refresh_catalog()
        today = self.catalog_date
        found = accounts(self.post(today - timedelta(days=6), today), self.listed)
        if set().union(*found.values()) != self.listed:
            older = accounts(
                self.post(today - timedelta(days=29), today - timedelta(days=7)),
                self.listed,
            )
            for account, meters in older.items():
                found.setdefault(account, set()).update(meters)
        return found

    def verify_account(self):
        """Confirm a new login still has access to the same billing account."""
        self.account = self.credentials["account"]
        if self.account not in self.discover():
            raise MeterUnavailable

    def connect(self):
        user = self.credentials
        page = self.authenticate()
        self.account = user["account"]
        if user.get("scope") != "account" and not re.search(
            r"(?<![0-9])" + re.escape(self.account) + r"(?![0-9])", page
        ):
            raise AuthenticationRequired
        self.meter = None if user.get("scope") == "account" else user["meter"]
        self.refresh_catalog()

    @staticmethod
    def check_session(body):
        """Detect login pages and the portal's AJAX redirect to sign-in."""
        if body.lstrip().startswith("{"):
            for action in json.loads(body).get("AjaxResults") or []:
                if action.get("Action") == "Redirect" and action.get("Value") in (
                    "/",
                    "/Home/Login",
                ):
                    raise SessionExpired
        if re.match(
            r"\s*<(?:!doctype|html|form|head|body)\b", body, re.IGNORECASE
        ) or re.search(r"""name\s*=\s*['"]LoginPassword['"]""", body, re.IGNORECASE):
            raise SessionExpired

    def export(self, start, end):
        """Renew an expired cached session once and replay the same date range."""
        if self.form is not None:
            try:
                if self.catalog_date != datetime.now(PACIFIC).date():
                    self.refresh_catalog()
                return self.post(start, end)
            except SessionExpired:
                time.sleep(15)
        self.connect()
        return self.post(start, end)

    def post(self, start, end):
        assert self.form is not None
        body = self.request(
            "/Usage/Download",
            {
                **self.form,
                "Start": start.isoformat(),
                "End": end.isoformat(),
                "FileFormat": "download-usage-csv",
            },
        )
        self.check_session(body)
        return body
