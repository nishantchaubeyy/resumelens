"""Adzuna job search API (India). Free key: https://developer.adzuna.com"""
import os

from ..base import Job, cache, clean_html, fmt_salary, get_json

NAME = "Adzuna"


def configured() -> bool:
    return bool(os.getenv("ADZUNA_APP_ID") and os.getenv("ADZUNA_APP_KEY"))


def search(q, location="India", kind="all", remote=False, country="in"):
    what = f"{q} intern" if kind == "internship" else q
    if remote:
        what += " remote"
    params = {
        "app_id": os.environ["ADZUNA_APP_ID"], "app_key": os.environ["ADZUNA_APP_KEY"],
        "what": what, "results_per_page": 30, "content-type": "application/json", "max_days_old": 30,
    }
    if location and location.lower() not in ("india", "anywhere", "remote"):
        params["where"] = location
    key = ("adzuna", country, what, params.get("where"))
    data = cache.get(key)
    if data is None:
        data = get_json(f"https://api.adzuna.com/v1/api/jobs/{country}/search/1", params=params)
        cache.set(key, data, 3600)
    jobs = []
    for d in data.get("results") or []:
        title = clean_html(d.get("title") or "", 200)
        jobs.append(Job(
            id=f"az-{d.get('id')}",
            title=title,
            company=(d.get("company") or {}).get("display_name", ""),
            location=(d.get("location") or {}).get("display_name", ""),
            url=d.get("redirect_url") or "",
            source="Adzuna",
            platform="other",
            via=NAME,
            description=clean_html(d.get("description") or ""),
            remote="remote" in (title + (d.get("description") or "")).lower(),
            employment_type=(d.get("contract_time") or "").replace("_", " "),
            posted_at=d.get("created") or "",
            salary=fmt_salary(d.get("salary_min"), d.get("salary_max"), "INR" if country == "in" else "", "year"),
        ))
    if kind == "internship":
        jobs = [j for j in jobs if "intern" in (j.title + j.employment_type).lower()] or jobs
    return jobs
