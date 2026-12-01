from collector.net import Fetcher, RateLimiter


class FakeTime:
    def __init__(self) -> None:
        self.now = 0.0

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def test_rate_limiter_spaces_per_host_and_globally() -> None:
    t = FakeTime()
    limiter = RateLimiter(t.clock, t.sleep)
    times = []
    for host in ["a", "a", "b", "c"]:
        limiter.wait(host)
        times.append(round(t.now, 3))
    assert times == [0.0, 1.0, 1.2, 1.4]


class Stub(Fetcher):
    def __init__(self, pages: dict[str, tuple[int, str | None, bytes]]) -> None:
        super().__init__("TestAgent/1")
        self.pages = pages

    def _request(self, url: str) -> tuple[int, str | None, bytes]:
        return self.pages.get(url, (404, None, b""))


def test_robots_wildcard_disallow_is_respected() -> None:
    robots = b"User-agent: *\nDisallow: /*.json\n"
    fetcher = Stub({"https://a.test/robots.txt": (200, None, robots)})
    assert fetcher.get("https://a.test/history.json").status == -1


def test_redirect_target_is_checked_against_its_own_robots() -> None:
    fetcher = Stub(
        {
            "https://a.test/x": (302, "https://b.test/x", b""),
            "https://b.test/robots.txt": (200, None, b"User-agent: *\nDisallow: /\n"),
            "https://b.test/x": (200, None, b"secret"),
        }
    )
    reply = fetcher.get("https://a.test/x")
    assert (reply.status, reply.body) == (-1, b"")


def test_server_error_on_robots_disallows() -> None:
    fetcher = Stub(
        {"https://a.test/robots.txt": (503, None, b""), "https://a.test/x": (200, None, b"y")}
    )
    assert fetcher.get("https://a.test/x").status == 0


def test_plain_http_is_refused() -> None:
    assert Stub({}).get("http://a.test/x").status == 0
