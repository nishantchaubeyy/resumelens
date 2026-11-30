"""JSearch (Google for Jobs) via RapidAPI.

This is how ResumeLens reaches LinkedIn, Internshala, Unstop, Wellfound, Naukri and Indeed
listings legally: Google for Jobs indexes them, and every result carries a `job_publisher`
naming the site it came from. Free plan: 200 requests per month.
Sign up: https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch
"""
import os

from ..base import Job, cache, clean_html, fmt_salary, get_json, platform_of

NAME = "JSearch"
URL = "https://jsearch.p.rapidapi.com/search"
HOST = "jsearch.p.rapidapi.com"


def configured() -> bool:
    return bool(os.getenv("RAPIDAPI_KEY"))


def search(q, location="India", kind="all", remote=False, country="in"):
    pages = int(os.getenv("JSEARCH_PAGES", "1"))
    query = f"{q} {'internship ' if kind == 'internship' else ''}in {location}".strip() if location else q
    params = {"query": query, "page": "1", "num_pages": str(pages), "country": country, "date_posted": "month"}
    if kind == "internship":
        params["employment_types"] = "INTERN"
    elif kind == "job":
        params["employment_types"] = "FULLTIME,PARTTIME,CONTRACTOR"
    if remote:
        params["work_from_home"] = "true"
    key = ("jsearch", tuple(sorted(params.items())))
    data = cache.get(key)
    if data is None:
        data = get_json(URL, params=params, headers={"X-RapidAPI-Key": os.environ["RAPIDAPI_KEY"], "X-RapidAPI-Host": HOST})
        cache.set(key, data, 3600)
    jobs = []
    for d in data.get("data") or []:
        loc = d.get("job_location") or ", ".join(x for x in (d.get("job_city"), d.get("job_state"), d.get("job_country")) if x)
        pub = d.get("job_publisher") or "Google for Jobs"
        jobs.append(Job(
            id="js-" + str(d.get("job_id")),
            title=d.get("job_title") or "",
            company=d.get("employer_name") or "",
            location=loc or ("Remote" if d.get("job_is_remote") else ""),
            url=d.get("job_apply_link") or d.get("job_google_link") or "",
            source=pub,
            platform=platform_of(pub),
            via=NAME,
            description=clean_html(d.get("job_description") or ""),
            remote=bool(d.get("job_is_remote")),
            employment_type=d.get("job_employment_type") or "",
            posted_at=d.get("job_posted_at_datetime_utc") or "",
            salary=fmt_salary(d.get("job_min_salary"), d.get("job_max_salary"), d.get("job_salary_currency") or "", d.get("job_salary_period") or ""),
            logo=d.get("employer_logo") or "",
        ))
    return jobs
