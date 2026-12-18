"""Shared helpers: paths, JSON I/O, polite HTTP client, health tracking, text & date utils."""
from __future__ import annotations

import json
import os
import random
import re
import threading
import time
import unicodedata
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, Iterable
from urllib import robotparser
from urllib.parse import urljoin, urlparse

try:  # requests is required in production; tests that don't touch HTTP still import this module
    import requests
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry
except Exception:  # pragma: no cover
    requests = None  # type: ignore

CRAWLER_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(CRAWLER_DIR)
CONFIG_DIR = os.path.join(CRAWLER_DIR, "config")
CACHE_DIR = os.path.join(CRAWLER_DIR, "cache")
DATA_DIR = os.path.join(REPO_ROOT, "data")
ASSETS_DATA_DIR = os.path.join(REPO_ROOT, "android", "app", "src", "main", "assets", "data")

USER_AGENT = (
    "Mozilla/5.0 (compatible; PakaiJalanBot/1.0; "
    "+https://github.com/anggada-pujakarya/pakai-jalan)"
)
BROWSER_UA = (
    "Mozilla/5.0 (Linux; Android 16; SM-F976B) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36 PakaiJalanBot/1.0"
)

JAKARTA = timezone(timedelta(hours=7))


# --------------------------------------------------------------------------- JSON I/O
def load_json(path: str, default: Any = None) -> Any:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(path: str, data: Any) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    os.replace(tmp, path)


# --------------------------------------------------------------------------- time budget
class Deadline:
    """Global crawl time budget so a run never exceeds the CI job timeout."""

    def __init__(self, minutes: float):
        self.start = time.monotonic()
        self.seconds = max(60.0, minutes * 60.0)

    def remaining(self) -> float:
        return self.seconds - (time.monotonic() - self.start)

    def expired(self, reserve: float = 0.0) -> bool:
        return self.remaining() <= reserve

    def elapsed(self) -> float:
        return time.monotonic() - self.start


# --------------------------------------------------------------------------- health
class Health:
    """Thread-safe counters + sampled error messages, written into meta.json."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.counters: Counter = Counter()
        self.errors: dict[str, Counter] = defaultdict(Counter)

    def inc(self, key: str, n: int = 1) -> None:
        with self._lock:
            self.counters[key] += n

    def error(self, component: str, message: str) -> None:
        message = re.sub(r"\s+", " ", str(message))[:160]
        with self._lock:
            self.counters[f"{component}.errors"] += 1
            self.errors[component][message] += 1

    def summary(self, max_errors: int = 6) -> dict:
        with self._lock:
            return {
                "counters": dict(sorted(self.counters.items())),
                "top_errors": {
                    comp: [{"message": m, "count": c} for m, c in cnt.most_common(max_errors)]
                    for comp, cnt in sorted(self.errors.items())
                },
            }


# --------------------------------------------------------------------------- HTTP
class HttpClient:
    """requests.Session wrapper: retries, per-domain politeness delay, robots.txt, health."""

    def __init__(
        self,
        health: Health,
        deadline: Deadline | None = None,
        min_delay: float = 1.0,
        max_delay: float = 2.0,
        timeout: tuple[float, float] = (6.0, 15.0),
        respect_robots: bool = True,
    ) -> None:
        if requests is None:  # pragma: no cover
            raise RuntimeError("requests is not installed")
        self.health = health
        self.deadline = deadline
        self.min_delay = min_delay
        self.max_delay = max_delay
        self.timeout = timeout
        self.respect_robots = respect_robots
        self._local = threading.local()
        self._domain_locks: dict[str, threading.Lock] = defaultdict(threading.Lock)
        self._domain_next: dict[str, float] = {}
        self._robots: dict[str, robotparser.RobotFileParser | None] = {}
        self._robots_lock = threading.Lock()
        # Hosts with their own pacing (Google endpoints are hit in bursts but cheap)
        self.domain_delay_override: dict[str, tuple[float, float]] = {}

    # one Session per thread (Session is not guaranteed thread-safe)
    @property
    def session(self) -> "requests.Session":
        sess = getattr(self._local, "session", None)
        if sess is None:
            sess = requests.Session()
            retry = Retry(
                total=2,
                connect=2,
                read=1,
                backoff_factor=1.2,
                status_forcelist=(429, 500, 502, 503, 504),
                allowed_methods=frozenset({"GET", "POST", "HEAD"}),
                respect_retry_after_header=True,
                raise_on_status=False,
            )
            adapter = HTTPAdapter(max_retries=retry, pool_connections=8, pool_maxsize=8)
            sess.mount("https://", adapter)
            sess.mount("http://", adapter)
            sess.headers.update(
                {
                    "User-Agent": USER_AGENT,
                    "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.7,en;q=0.6",
                }
            )
            self._local.session = sess
        return sess

    def _wait_turn(self, host: str) -> None:
        lo, hi = self.domain_delay_override.get(host, (self.min_delay, self.max_delay))
        with self._domain_locks[host]:
            now = time.monotonic()
            nxt = self._domain_next.get(host, 0.0)
            if nxt > now:
                time.sleep(nxt - now)
            self._domain_next[host] = time.monotonic() + random.uniform(lo, hi)

    def allowed(self, url: str) -> bool:
        if not self.respect_robots:
            return True
        parsed = urlparse(url)
        base = f"{parsed.scheme}://{parsed.netloc}"
        with self._robots_lock:
            known = base in self._robots
        if not known:
            rp: robotparser.RobotFileParser | None = robotparser.RobotFileParser()
            try:
                resp = self.session.get(urljoin(base, "/robots.txt"), timeout=(5, 8))
                if resp.status_code >= 400:
                    rp = None  # no robots.txt → everything allowed
                else:
                    rp.parse(resp.text.splitlines())  # type: ignore[union-attr]
            except Exception:
                rp = None  # unreachable robots → fail open
            with self._robots_lock:
                self._robots[base] = rp
        rp = self._robots.get(base)
        if rp is None:
            return True
        try:
            return rp.can_fetch("PakaiJalanBot", url)
        except Exception:
            return True

    def request(
        self,
        method: str,
        url: str,
        component: str,
        *,
        check_robots: bool = True,
        headers: dict | None = None,
        data: Any = None,
        params: dict | None = None,
        cookies: dict | None = None,
        timeout: tuple[float, float] | None = None,
        allow_redirects: bool = True,
    ) -> "requests.Response | None":
        if self.deadline is not None and self.deadline.expired(reserve=45):
            self.health.inc(f"{component}.skipped_deadline")
            return None
        host = urlparse(url).netloc.lower()
        if not host:
            return None
        if check_robots and not self.allowed(url):
            self.health.inc(f"{component}.robots_blocked")
            return None
        self._wait_turn(host)
        try:
            resp = self.session.request(
                method,
                url,
                headers=headers,
                data=data,
                params=params,
                cookies=cookies,
                timeout=timeout or self.timeout,
                allow_redirects=allow_redirects,
            )
        except Exception as exc:  # network errors never crash the run
            self.health.error(component, f"{type(exc).__name__} {host}")
            return None
        self.health.inc(f"{component}.requests")
        if resp.status_code >= 400:
            self.health.error(component, f"HTTP {resp.status_code} {host}")
            return None
        return resp

    def get_text(self, url: str, component: str, **kw) -> str | None:
        resp = self.request("GET", url, component, **kw)
        if resp is None:
            return None
        if not resp.encoding or resp.encoding.lower() == "iso-8859-1":
            resp.encoding = resp.apparent_encoding or "utf-8"
        return resp.text

    def get_json(self, url: str, component: str, **kw) -> Any:
        resp = self.request("GET", url, component, **kw)
        if resp is None:
            return None
        ctype = resp.headers.get("content-type", "")
        try:
            return resp.json()
        except ValueError:
            if "html" in ctype:
                self.health.inc(f"{component}.not_json")
            else:
                self.health.error(component, f"bad json {urlparse(url).netloc}")
            return None


# --------------------------------------------------------------------------- text helpers
_WS = re.compile(r"\s+")


def clean_ws(text: str | None) -> str:
    return _WS.sub(" ", text or "").strip()


def strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def norm(text: str | None) -> str:
    """Lowercase, accent-free, single-spaced."""
    return clean_ws(strip_accents(text or "").lower())


def strip_html(html: str | None) -> str:
    if not html:
        return ""
    try:
        from bs4 import BeautifulSoup

        return clean_ws(BeautifulSoup(html, "lxml").get_text(" "))
    except Exception:
        return clean_ws(re.sub(r"<[^>]+>", " ", html))


_TERM_CACHE: dict[str, re.Pattern] = {}


def term_regex(term: str) -> re.Pattern:
    """Case-insensitive whole-term matcher (no partial-word hits like 'cap' in 'capung')."""
    pat = _TERM_CACHE.get(term)
    if pat is None:
        pat = re.compile(r"(?<![\w])" + re.escape(term) + r"(?![\w])", re.IGNORECASE)
        _TERM_CACHE[term] = pat
    return pat


def contains_term(text: str, term: str) -> bool:
    return bool(term_regex(term).search(text or ""))


def find_terms(text: str, terms: Iterable[str]) -> list[str]:
    return [t for t in terms if contains_term(text, t)]


def slugify(text: str, max_len: int = 80) -> str:
    text = strip_accents(text or "").lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text[:max_len].strip("-") or "item"


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text or "") if s.strip()]


# --------------------------------------------------------------------------- dates
def today_jakarta() -> date:
    return datetime.now(JAKARTA).date()


def now_utc_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_datetime(value: Any) -> datetime | None:
    """Parse ISO/RFC-822/loose date strings or struct_time into an aware datetime."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, date):
        dt = datetime(value.year, value.month, value.day)
    elif isinstance(value, time.struct_time):
        dt = datetime(*value[:6], tzinfo=timezone.utc)
    else:
        text = str(value).strip()
        dt = None
        try:
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            try:
                from email.utils import parsedate_to_datetime

                dt = parsedate_to_datetime(text)
            except Exception:
                try:
                    from dateutil import parser as dparser

                    dt = dparser.parse(text, fuzzy=True)
                except Exception:
                    return None
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=JAKARTA)
    return dt


def to_iso_date(value: Any) -> str | None:
    dt = parse_datetime(value)
    if dt is None:
        return None
    d = dt.astimezone(JAKARTA).date()
    if d.year < 2000 or d.year > today_jakarta().year + 3:
        return None
    return d.isoformat()


def days_ago(iso: str | None, ref: date | None = None) -> int | None:
    if not iso:
        return None
    try:
        d = date.fromisoformat(iso[:10])
    except ValueError:
        return None
    return ((ref or today_jakarta()) - d).days


def domain_of(url: str | None) -> str:
    host = urlparse(url or "").netloc.lower()
    return host[4:] if host.startswith("www.") else host
