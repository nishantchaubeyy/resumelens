"""Job search aggregator: queries every configured source in parallel, then
normalises, filters by platform, de-duplicates and ranks against the resume."""
import re
from concurrent.futures import ThreadPoolExecutor

from ..nlp import rank_jobs
from .base import PLATFORMS, SourceError
from .links import platform_links
from .sources import adzuna, jsearch
from .sources.remote_boards import Remotive, RemoteOK

SOURCES = [
    {"key": "jsearch", "name": "JSearch (Google for Jobs)", "mod": jsearch, "covers": ["linkedin", "internshala", "unstop", "wellfound", "naukri", "indeed", "other"],
     "setup": "Set RAPIDAPI_KEY (free plan: 200 requests/month)."},
    {"key": "adzuna", "name": "Adzuna", "mod": adzuna, "covers": ["other"], "setup": "Set ADZUNA_APP_ID and ADZUNA_APP_KEY (free)."},
    {"key": "remotive", "name": "Remotive", "mod": Remotive, "covers": ["remote"], "setup": "No key needed."},
    {"key": "remoteok", "name": "Remote OK", "mod": RemoteOK, "covers": ["remote"], "setup": "No key needed."},
]


def source_status():
    return [{"key": s["key"], "name": s["name"], "configured": s["mod"].configured(), "covers": s["covers"], "setup": s["setup"]} for s in SOURCES]


def _dedupe(jobs):
    seen, out = set(), []
    for j in jobs:
        k = (re.sub(r"\W+", "", j.title.lower()), re.sub(r"\W+", "", j.company.lower()))
        if k in seen:
            continue
        seen.add(k)
        out.append(j)
    return out


def search_jobs(q, location="India", kind="all", platforms=None, remote=False, resume_text=""):
    platforms = set(platforms or PLATFORMS)
    active = [s for s in SOURCES if s["mod"].configured() and platforms & set(s["covers"])]
    status, results = [], []

    def run(s):
        return s, s["mod"].search(q, location=location, kind=kind, remote=remote or s["covers"] == ["remote"])

    with ThreadPoolExecutor(max_workers=max(1, len(active))) as pool:
        futures = [pool.submit(run, s) for s in active]
        for f in futures:
            try:
                s, jobs = f.result()
                status.append({"key": s["key"], "name": s["name"], "ok": True, "count": len(jobs)})
                results.extend(jobs)
            except SourceError as e:
                s = active[futures.index(f)]
                status.append({"key": s["key"], "name": s["name"], "ok": False, "error": str(e), "count": 0})
            except Exception as e:  # never let one broken source fail the search
                s = active[futures.index(f)]
                status.append({"key": s["key"], "name": s["name"], "ok": False, "error": f"unexpected: {e.__class__.__name__}", "count": 0})

    for s in SOURCES:
        if not s["mod"].configured() and platforms & set(s["covers"]):
            status.append({"key": s["key"], "name": s["name"], "ok": False, "error": "not configured", "setup": s["setup"], "count": 0})

    jobs = [j for j in _dedupe(results) if j.platform in platforms and j.title and j.url]
    if remote:
        jobs = [j for j in jobs if j.remote]
    ranked = rank_jobs(resume_text or "", [j.to_dict() for j in jobs])
    counts = {}
    for j in ranked:
        counts[j["platform"]] = counts.get(j["platform"], 0) + 1
    return {"query": q, "location": location, "kind": kind, "jobs": ranked, "sources": status,
            "by_platform": counts, "links": platform_links(q, location, kind)}
