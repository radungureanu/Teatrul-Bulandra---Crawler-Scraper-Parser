import time
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request
from urllib.robotparser import RobotFileParser

BASE = "https://www.bulandra.ro/"
AGENT = "BulandraStudentCrawler"
HOSTS = {"www.bulandra.ro", "bulandra.ro"}


def local_url(value, base=BASE):
    if not isinstance(value, str) or not value.strip():
        return None
    addr = urlsplit(urljoin(base, value.strip()))
    if addr.scheme not in ("https", "http") or addr.hostname not in HOSTS or addr.username or addr.port:
        return None
    return addr._replace(scheme="https", netloc="www.bulandra.ro", fragment="").geturl()


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Client:
    def __init__(self):
        self.opener = build_opener(NoRedirect())
        self.rules = RobotFileParser()
        self.delay = 1.1
        self.last = 0
        try:
            raw = self.fetch(BASE + "robots.txt", robots=True)
        except HTTPError as exc:
            if exc.code != 404:
                raise
            raw = b""
        self.rules.parse(raw.decode("utf-8-sig").splitlines())
        self.delay = max(self.delay, self.rules.crawl_delay(AGENT) or 0)
        rate = self.rules.request_rate(AGENT)
        if rate and rate.requests:
            self.delay = max(self.delay, rate.seconds / rate.requests)

    def fetch(self, url, robots=False):
        for redirect in range(5):
            url = local_url(url)
            if not url or (not robots and not self.rules.can_fetch(AGENT, url)):
                raise ValueError(f"Acces nepermis pentru {url}")
            for attempt in range(2):
                time.sleep(max(0, self.last + self.delay - time.monotonic()))
                self.last = time.monotonic()
                try:
                    with self.opener.open(Request(url, headers={"User-Agent": AGENT + "/1.0"}), timeout=22) as response:
                        data = response.read(16 * 1024 * 1024 + 1)
                        if len(data) > 16 * 1024 * 1024:
                            raise ValueError("Fișier mai mare de 16 MiB")
                        return data
                except HTTPError as exc:
                    if exc.code in (301, 302, 303, 307, 308) and exc.headers.get("Location"):
                        url = urljoin(url, exc.headers["Location"])
                        break
                    if exc.code not in (429, 500, 502, 503, 504) or attempt:
                        raise
                    pause = exc.headers.get("Retry-After", "3")
                    if not pause.isdigit() or int(pause) > 30:
                        raise
                    time.sleep(int(pause))
                except (URLError, TimeoutError):
                    if attempt:
                        raise
                    time.sleep(2)
        raise ValueError("Prea multe redirecționări")
