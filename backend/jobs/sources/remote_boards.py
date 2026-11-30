"""Keyless remote-job feeds: Remotive and Remote OK.

Both ask for attribution and gentle use, so feeds are cached for 6 hours and filtered
locally (Remotive's public API currently ignores its own search parameter).
"""
from ..base import Job, cache, clean_html, fmt_salary, get_json, words_match

FEED_TTL = 6 * 3600


def _feed(key, url):
    data = cache.get(key)
    if data is None:
        data = get_json(url)
        cache.set(key, data, FEED_TTL)
    return data


class Remotive:
    NAME = "Remotive"

    @staticmethod
    def configured():
        return True

    @staticmethod
    def search(q, location="India", kind="all", remote=True, country="in"):
        data = _feed("remotive", "https://remotive.com/api/remote-jobs")
        out = []
        for d in data.get("jobs") or []:
            tags = " ".join(d.get("tags") or [])
            if not words_match(q, d.get("title"), tags, d.get("category")):
                continue
            if kind == "internship" and "intern" not in (d.get("title", "") + d.get("job_type", "")).lower():
                continue
            out.append(Job(
                id=f"rv-{d.get('id')}", title=d.get("title") or "", company=d.get("company_name") or "",
                location=d.get("candidate_required_location") or "Remote", url=d.get("url") or "",
                source="Remotive", platform="remote", via="Remotive",
                description=clean_html(d.get("description") or ""), remote=True,
                employment_type=(d.get("job_type") or "").replace("_", " "), posted_at=d.get("publication_date") or "",
                salary=d.get("salary") or "",
            ))
        return out


class RemoteOK:
    NAME = "Remote OK"

    @staticmethod
    def configured():
        return True

    @staticmethod
    def search(q, location="India", kind="all", remote=True, country="in"):
        data = _feed("remoteok", "https://remoteok.com/api")
        out = []
        for d in data if isinstance(data, list) else []:
            if not isinstance(d, dict) or not d.get("position"):
                continue  # first element is Remote OK's legal notice
            tags = " ".join(d.get("tags") or [])
            if not words_match(q, d.get("position"), tags):
                continue
            if kind == "internship" and "intern" not in d.get("position", "").lower():
                continue
            out.append(Job(
                id=f"ro-{d.get('id')}", title=d.get("position") or "", company=d.get("company") or "",
                location=d.get("location") or "Remote", url=d.get("url") or d.get("apply_url") or "",
                source="Remote OK", platform="remote", via="Remote OK",
                description=clean_html(d.get("description") or ""), remote=True,
                posted_at=d.get("date") or "", salary=fmt_salary(d.get("salary_min"), d.get("salary_max"), "USD", "year"),
                logo=d.get("company_logo") or "",
            ))
        return out
