"""Shared types and helpers for job sources."""
import html
import re
import time
from dataclasses import asdict, dataclass, field
from threading import Lock

import requests

TIMEOUT = 12
UA = "ResumeLens/1.0 (student capstone project)"

# Publisher names (as reported by aggregators) mapped to platform keys the UI filters on.
PLATFORMS = {
    "linkedin": "LinkedIn",
    "internshala": "Internshala",
    "unstop": "Unstop",
    "wellfound": "Wellfound",
    "naukri": "Naukri",
    "indeed": "Indeed",
    "remote": "Remote boards",
    "other": "Other boards",
}


def platform_of(publisher: str) -> str:
    p = (publisher or "").lower()
    if "linkedin" in p:
        return "linkedin"
    if "internshala" in p:
        return "internshala"
    if "unstop" in p or "dare2compete" in p:
        return "unstop"
    if "wellfound" in p or "angel" in p:
        return "wellfound"
    if "naukri" in p:
        return "naukri"
    if "indeed" in p:
        return "indeed"
    return "other"


@dataclass
class Job:
    id: str
    title: str
    company: str
    location: str
    url: str
    source: str            # where the listing was published, e.g. "LinkedIn"
    platform: str          # key in PLATFORMS
    via: str               # API that returned it, e.g. "JSearch"
    description: str = ""
    remote: bool = False
    employment_type: str = ""
    posted_at: str = ""
    salary: str = ""
    logo: str = ""
    extra: dict = field(default_factory=dict)

    def to_dict(self):
        return asdict(self)


def clean_html(s: str, limit: int = 4000) -> str:
    s = re.sub(r"<(br|/p|/li|/h\d)\s*/?>", "\n", s or "", flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t\xa0]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n", s).strip()
    return s[:limit]


def fmt_salary(lo, hi, cur="", period=""):
    def n(x):
        try:
            x = float(x)
        except (TypeError, ValueError):
            return None
        return f"{x/1e5:.1f}L" if cur in ("INR", "₹") and x >= 1e5 else f"{x:,.0f}"
    a, b = n(lo), n(hi)
    if not a and not b:
        return ""
    rng = f"{a}–{b}" if a and b and a != b else (a or b)
    sym = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£"}.get(cur, cur + " " if cur else "")
    return f"{sym}{rng}{' / ' + period.lower() if period else ''}"


class SourceError(Exception):
    pass


class TTLCache:
    """Tiny in-memory cache so repeated searches don't burn API quota."""

    def __init__(self):
        self._d, self._lock = {}, Lock()

    def get(self, key):
        with self._lock:
            v = self._d.get(key)
            if v and v[0] > time.time():
                return v[1]
            self._d.pop(key, None)
            return None

    def set(self, key, value, ttl):
        with self._lock:
            self._d[key] = (time.time() + ttl, value)


cache = TTLCache()


def get_json(url, *, params=None, headers=None):
    h = {"User-Agent": UA, "Accept": "application/json"}
    h.update(headers or {})
    try:
        r = requests.get(url, params=params, headers=h, timeout=TIMEOUT)
    except requests.RequestException as e:
        raise SourceError(f"network error: {e.__class__.__name__}") from e
    if r.status_code in (401, 403):
        raise SourceError("API key rejected (check your .env)")
    if r.status_code == 429:
        raise SourceError("rate limit or monthly quota reached")
    if r.status_code >= 400:
        raise SourceError(f"HTTP {r.status_code}")
    try:
        return r.json()
    except ValueError as e:
        raise SourceError("invalid JSON response") from e


_GENERIC_TERMS = {
    "developer", "engineer", "intern", "internship", "job", "jobs",
    "junior", "senior", "sr", "jr", "associate", "lead", "trainee",
    "graduate", "fresher", "remote", "software",
}


def words_match(query: str, *fields) -> bool:
    """Local keyword filter for feeds that ignore the search parameter."""
    terms = [t for t in re.findall(r"[a-z0-9+#.]+", (query or "").lower()) if len(t) > 1]
    if not terms:
        return True
    specific = [t for t in terms if t not in _GENERIC_TERMS]
    check = specific or terms
    hay = " ".join(f or "" for f in fields).lower()
    return any(t in hay for t in check)
