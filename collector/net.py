"""Polite HTTP GET: robots.txt, per-host and global rate limits, backoff (PLAN 3.5)."""

import http.client
import os
import random
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

from protego import Protego

# Name only until the wording (open question 5) is answered in H1; env USER_AGENT overrides.
DEFAULT_USER_AGENT = "FaultLinesResearch/0.1"
HOST_INTERVAL = 1.0  # at most 1 request/second per host
GLOBAL_INTERVAL = 0.2  # at most 5 requests/second overall
TIMEOUT = 40  # some Statuspage hosts need 15 s or more for a history page
MAX_BYTES = 20_000_000


class RateLimiter:
    """Spaces requests: a call proceeds only when both the host and the global slot are free."""

    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._clock, self._sleep = clock, sleep
        self._lock = threading.Lock()
        self._host_next: dict[str, float] = {}
        self._global_next = 0.0

    def wait(self, host: str) -> None:
        while True:
            with self._lock:
                now = self._clock()
                ready = max(self._global_next, self._host_next.get(host, 0.0))
                if ready <= now:
                    self._global_next = now + GLOBAL_INTERVAL
                    self._host_next[host] = now + HOST_INTERVAL
                    return
            # No slot is reserved while sleeping, so one slow host never blocks the others.
            self._sleep(ready - now)


@dataclass(frozen=True)
class Response:
    status: int  # 0 = network error, -1 = disallowed by robots.txt
    url: str
    body: bytes = b""

    @property
    def ok(self) -> bool:
        return self.status == 200


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


class Fetcher:
    def __init__(self, user_agent: str | None = None) -> None:
        self.user_agent = user_agent or os.environ.get("USER_AGENT") or DEFAULT_USER_AGENT
        if "<user>" in self.user_agent:
            raise ValueError("fill in <user> in USER_AGENT")
        self.limiter = RateLimiter()
        self.throttled = 0  # number of 429 responses
        self._opener = urllib.request.build_opener(_NoRedirect)
        self._robots: dict[str, tuple[int, Protego | None]] = {}  # None = disallow everything
        self._robots_lock = threading.Lock()

    def _request(self, url: str) -> tuple[int, str | None, bytes]:
        self.limiter.wait(urlsplit(url).netloc)
        request = urllib.request.Request(url, headers={"User-Agent": self.user_agent})
        try:
            with self._opener.open(request, timeout=TIMEOUT) as reply:
                return reply.status, None, reply.read(MAX_BYTES)
        except urllib.error.HTTPError as error:
            if error.code == 429:
                self.throttled += 1
            return error.code, error.headers.get("Location"), b""
        except (OSError, ValueError, http.client.HTTPException):
            return 0, None, b""

    def robots(self, url: str) -> tuple[int, Protego | None]:
        """(HTTP status of robots.txt, rules) for the URL's origin; rules None = disallow."""
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        with self._robots_lock:
            if origin in self._robots:
                return self._robots[origin]
        target = origin + "/robots.txt"
        for _ in range(5):
            status, location, body = self._request(target)
            if status == 0 or status >= 500:  # one retry: a blip must not drop a host
                status, location, body = self._request(target)
            if status in (301, 302, 303, 307, 308) and location:
                target = urljoin(target, location)
                continue
            break
        # RFC 9309: unavailable (4xx) allows everything; unreachable or 5xx disallows.
        rules: Protego | None = None
        if status == 200:
            rules = Protego.parse(body.decode("utf-8", "replace"))
        elif 400 <= status < 500 and status != 429:
            rules = Protego.parse("")
        with self._robots_lock:
            self._robots[origin] = (status, rules)
        return status, rules

    def allowed(self, url: str) -> bool:
        rules = self.robots(url)[1]
        return rules is not None and bool(rules.can_fetch(url, self.user_agent))

    def get(self, url: str, retries: int = 2) -> Response:
        for _ in range(5):  # redirect hops, each checked against its own robots.txt
            if urlsplit(url).scheme != "https":
                return Response(0, url)
            if not self.allowed(url):
                return Response(0 if self.robots(url)[1] is None else -1, url)
            status, location, body = self._request(url)
            for attempt in range(retries):
                if status not in (0, 429) and status < 500:
                    break
                time.sleep(random.uniform(0, 2 ** (attempt + 1)))
                status, location, body = self._request(url)
            if status in (301, 302, 303, 307, 308) and location:
                url = urljoin(url, location)
                continue
            return Response(status, url, body)
        return Response(0, url)
