"""Direct search links for platforms without a public API.

These always work (no key, no scraping): the user opens the platform's own search page.
"""
import re
from urllib.parse import quote, quote_plus


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")


def platform_links(q: str, location: str = "India", kind: str = "all"):
    q = (q or "").strip() or "software developer"
    loc = (location or "India").strip()
    intern = kind == "internship"
    links = [
        {"platform": "linkedin", "name": "LinkedIn",
         "url": f"https://www.linkedin.com/jobs/search/?keywords={quote_plus(q)}&location={quote_plus(loc)}" + ("&f_E=1" if intern else "")},
        {"platform": "internshala", "name": "Internshala",
         "url": f"https://internshala.com/{'internships' if intern or kind == 'all' else 'jobs'}/{_slug(q)}-{'internship' if intern or kind == 'all' else 'jobs'}"},
        {"platform": "unstop", "name": "Unstop",
         "url": f"https://unstop.com/{'internships' if intern else 'jobs'}?searchTerm={quote(q)}"},
        {"platform": "wellfound", "name": "Wellfound",
         "url": f"https://wellfound.com/role/{_slug(q)}"},
        {"platform": "naukri", "name": "Naukri",
         "url": f"https://www.naukri.com/{_slug(q)}-jobs"},
        {"platform": "fiverr", "name": "Fiverr",
         "note": "Freelance gigs, not job listings. Opens a gig search so you can see how freelancers package this skill.",
         "url": f"https://www.fiverr.com/search/gigs?query={quote_plus(q)}"},
    ]
    return links
