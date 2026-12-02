import io

import pytest
import responses

from backend.app import create_app
from backend.jobs.base import cache, platform_of, words_match
from backend.jobs.links import platform_links
from backend.nlp import ats_score, extract_skills, parse_resume, rank_jobs
from backend.nlp.parser import experience_years

RESUME = """Aarav Mehta
Pune, India | aarav@example.com | +91 98765 43210 | linkedin.com/in/aarav
SUMMARY
Python developer focused on Flask and machine learning.
EDUCATION
B.Tech in Computer Science, 2022 – 2026, CGPA: 8.4/10
EXPERIENCE
Software Intern, Finlytics, Jun 2025 – Aug 2025
• Built REST APIs in Flask serving 12,000+ daily requests
• Reduced report time by 40% using Pandas and NumPy
Web Intern, CampusKart, Dec 2024 – Feb 2025
• Developed React components used by 3,000 students
PROJECTS
• Trained a scikit-learn classifier with 88% accuracy and deployed it with Docker
SKILLS
Python, SQL, React, Flask, Docker, Git, C/C++
"""

JSEARCH_OK = {"status": "OK", "data": [
    {"job_id": "a1", "job_title": "Python Developer Intern", "employer_name": "Acme", "job_publisher": "Internshala",
     "job_apply_link": "https://internshala.com/x", "job_description": "Python, Flask and SQL. Docker is a plus.",
     "job_city": "Pune", "job_country": "IN", "job_is_remote": False, "job_employment_type": "Intern"},
    {"job_id": "a2", "job_title": "Backend Engineer", "employer_name": "Beta", "job_publisher": "LinkedIn",
     "job_apply_link": "https://linkedin.com/jobs/1", "job_description": "Java, Spring Boot, Kubernetes, Kafka.",
     "job_location": "Bengaluru, India", "job_min_salary": 600000, "job_max_salary": 900000, "job_salary_currency": "INR", "job_salary_period": "YEAR"},
    {"job_id": "a3", "job_title": "React Developer", "employer_name": "Gamma", "job_publisher": "Unstop",
     "job_apply_link": "https://unstop.com/j/3", "job_description": "React, JavaScript, HTML, CSS"},
    {"job_id": "a4", "job_title": "Backend Engineer", "employer_name": "Beta", "job_publisher": "Indeed",
     "job_apply_link": "https://indeed.com/j/4", "job_description": "Duplicate of a2 on another board."},
]}


@pytest.fixture
def app(monkeypatch):
    for k in ("RAPIDAPI_KEY", "ADZUNA_APP_ID", "ADZUNA_APP_KEY"):
        monkeypatch.delenv(k, raising=False)
    cache._d.clear()
    return create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite://"})


@pytest.fixture
def client(app):
    return app.test_client()


# ------------------------------------------------------------- NLP

def test_skills_respect_symbols_and_boundaries():
    found, inferred = extract_skills("Worked with C++, Node.js, MySQL and core java")
    assert {"C++", "Node.js", "MySQL", "Java"} <= found
    assert "Java" in found and "JavaScript" in found  # "js" in Node.js counts
    assert "SQL" in inferred


def test_parse_resume_fields():
    p = parse_resume(RESUME)
    assert p["name"] == "Aarav Mehta"
    assert p["email"] == "aarav@example.com" and p["phone"].startswith("+91")
    assert p["degree"] == "B.Tech" and p["grade"] == "8.4/10 CGPA"
    assert p["internships"] == 2
    assert {"Python", "Flask", "Docker", "React"} <= set(p["skills"])


def test_overlapping_experience_is_merged():
    from datetime import date
    yrs = experience_years(["Jan 2024 – Jun 2024", "Mar 2024 – Aug 2024"], today=date(2025, 1, 1))
    assert yrs == 0.7  # 8 months, not 12


def test_health_score_range():
    s = ats_score(parse_resume(RESUME))
    assert 50 <= s["total"] <= 100 and s["impact"] >= 3


def test_rank_jobs_prefers_matching_skills():
    jobs = rank_jobs(RESUME, [{"title": "Java Dev", "description": "Java Spring Boot Kafka"},
                              {"title": "Python Dev", "description": "Python Flask SQL Docker"}])
    assert jobs[0]["title"] == "Python Dev" and jobs[0]["match"] > jobs[1]["match"]
    assert "Kafka" in jobs[1]["missing"]


def test_platform_mapping_and_links():
    assert platform_of("LinkedIn") == "linkedin" and platform_of("Wellfound (formerly AngelList)") == "wellfound"
    assert platform_of("Glassdoor") == "other"
    links = {l["platform"]: l["url"] for l in platform_links("data analyst", "Pune", "internship")}
    assert "internshala.com/internships/data-analyst-internship" in links["internshala"]
    assert "fiverr.com/search/gigs?query=data+analyst" in links["fiverr"]


# ------------------------------------------------------------- job search

@responses.activate
def test_search_jsearch_filters_dedupes_and_ranks(client, monkeypatch):
    monkeypatch.setenv("RAPIDAPI_KEY", "test")
    responses.get("https://jsearch.p.rapidapi.com/search", json=JSEARCH_OK)
    responses.get("https://remotive.com/api/remote-jobs", json={"jobs": []})
    responses.get("https://remoteok.com/api", json=[{"legal": "notice"}])
    r = client.post("/api/jobs/search", json={"q": "python developer", "platforms": ["linkedin", "internshala", "unstop", "indeed"], "resume_text": RESUME})
    assert r.status_code == 200
    d = r.get_json()
    titles = [(j["title"], j["source"]) for j in d["jobs"]]
    assert ("Backend Engineer", "Indeed") not in titles  # duplicate removed
    assert d["jobs"][0]["source"] == "Internshala"  # best skill match ranked first
    assert d["by_platform"] == {"internshala": 1, "linkedin": 1, "unstop": 1}
    sal = next(j for j in d["jobs"] if j["source"] == "LinkedIn")["salary"]
    assert sal == "₹6.0L–9.0L / year"
    assert any(s["key"] == "jsearch" and s["ok"] for s in d["sources"])
    sent = responses.calls[0].request
    assert sent.headers["X-RapidAPI-Key"] == "test" and "country=in" in sent.url


@responses.activate
def test_search_reports_quota_errors_without_failing(client, monkeypatch):
    monkeypatch.setenv("RAPIDAPI_KEY", "test")
    responses.get("https://jsearch.p.rapidapi.com/search", status=429)
    responses.get("https://remotive.com/api/remote-jobs", json={"jobs": [
        {"id": 7, "title": "Python Engineer", "company_name": "Remo", "url": "https://remotive.com/7", "tags": ["python"], "description": "<p>Python &amp; Django</p>"},
        {"id": 8, "title": "Sales Lead", "company_name": "X", "url": "https://remotive.com/8", "tags": []}]})
    responses.get("https://remoteok.com/api", json=[{"legal": "x"}, {"id": 9, "position": "Python Dev", "company": "OK", "url": "https://remoteok.com/9", "tags": ["python"]}])
    d = client.post("/api/jobs/search", json={"q": "python"}).get_json()
    js = next(s for s in d["sources"] if s["key"] == "jsearch")
    assert js["ok"] is False and "quota" in js["error"]
    assert {j["title"] for j in d["jobs"]} == {"Python Engineer", "Python Dev"}
    assert next(j for j in d["jobs"] if j["title"] == "Python Engineer")["description"] == "Python & Django"


@responses.activate
def test_unconfigured_sources_are_listed_with_setup_help(client):
    responses.get("https://remotive.com/api/remote-jobs", json={"jobs": []})
    responses.get("https://remoteok.com/api", json=[])
    d = client.post("/api/jobs/search", json={"q": "react"}).get_json()
    js = next(s for s in d["sources"] if s["key"] == "jsearch")
    assert js["error"] == "not configured" and "RAPIDAPI_KEY" in js["setup"]
    assert len(d["links"]) == 6


@responses.activate
def test_adzuna(client, monkeypatch):
    monkeypatch.setenv("ADZUNA_APP_ID", "id")
    monkeypatch.setenv("ADZUNA_APP_KEY", "key")
    responses.get("https://api.adzuna.com/v1/api/jobs/in/search/1", json={"results": [
        {"id": "55", "title": "<strong>Data</strong> Analyst", "company": {"display_name": "Delta"}, "location": {"display_name": "Mumbai"},
         "redirect_url": "https://adzuna.in/55", "description": "SQL, Excel, Power BI", "salary_min": 400000, "salary_max": 600000}]})
    d = client.post("/api/jobs/search", json={"q": "data analyst", "platforms": ["other"]}).get_json()
    assert d["jobs"][0]["title"] == "Data Analyst" and d["jobs"][0]["company"] == "Delta"


def test_search_requires_query(client):
    assert client.post("/api/jobs/search", json={"q": " "}).status_code == 400


# ------------------------------------------------------------- resume endpoints

def test_upload_txt_and_parse(client):
    r = client.post("/api/upload", data={"file": (io.BytesIO(RESUME.encode()), "cv.txt")}, content_type="multipart/form-data")
    assert r.status_code == 200 and "Aarav" in r.get_json()["text"]
    r = client.post("/api/parse", json={"text": RESUME})
    assert r.get_json()["profile"]["degree"] == "B.Tech"


def test_upload_rejects_unknown_type(client):
    r = client.post("/api/upload", data={"file": (io.BytesIO(b"x" * 200), "cv.png")}, content_type="multipart/form-data")
    assert r.status_code == 415


def test_upload_docx(client):
    import docx
    buf = io.BytesIO()
    d = docx.Document()
    for line in RESUME.splitlines():
        d.add_paragraph(line)
    d.save(buf)
    buf.seek(0)
    r = client.post("/api/upload", data={"file": (buf, "cv.docx")}, content_type="multipart/form-data")
    assert r.status_code == 200 and "Finlytics" in r.get_json()["text"]


# ------------------------------------------------------------- auth + history

def test_auth_history_and_saved_flow(client):
    assert client.get("/api/history").status_code == 401
    r = client.post("/api/auth/register", json={"name": "Priya", "email": "P@x.com", "password": "short"})
    assert r.status_code == 400
    r = client.post("/api/auth/register", json={"name": "Priya", "email": "P@x.com", "password": "longenough1"})
    assert r.status_code == 201 and r.get_json()["user"]["email"] == "p@x.com"
    assert client.post("/api/auth/register", json={"name": "P", "email": "p@x.com", "password": "longenough1"}).status_code == 409

    assert client.post("/api/history", json={"id": "a-1", "ts": 1, "match": 70}).status_code == 201
    assert client.get("/api/history").get_json()["items"][0]["match"] == 70
    assert client.post("/api/saved/toggle", json={"id": "js-a1", "title": "Intern"}).get_json()["saved"] is True
    assert client.get("/api/saved").get_json()["items"][0]["title"] == "Intern"
    assert client.post("/api/saved/toggle", json={"id": "js-a1"}).get_json()["saved"] is False

    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").get_json()["user"] is None
    assert client.post("/api/auth/login", json={"email": "p@x.com", "password": "wrong"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "p@x.com", "password": "longenough1"}).status_code == 200
    assert client.delete("/api/history/a-1").status_code == 200


def test_users_cannot_touch_each_others_history(app):
    a, b = app.test_client(), app.test_client()
    a.post("/api/auth/register", json={"name": "A", "email": "a@x.com", "password": "password1"})
    b.post("/api/auth/register", json={"name": "B", "email": "b@x.com", "password": "password1"})
    a.post("/api/history", json={"id": "a-9", "ts": 1})
    b.post("/api/history", json={"id": "b-1", "ts": 2})
    assert b.delete("/api/history/a-9").status_code == 404
    assert b.post("/api/history", json={"id": "a-9", "ts": 2}).status_code == 404
    assert len(b.get("/api/history").get_json()["items"]) == 1
    assert b.delete("/api/history").status_code == 200
    assert b.get("/api/history").get_json()["items"] == []
    assert len(a.get("/api/history").get_json()["items"]) == 1


def test_words_match_ignores_generic_role_words():
    assert words_match("python developer", "Backend Python Engineer", "flask")
    assert not words_match("python developer", "WordPress Theme Developer", "php")
    assert words_match("software developer", "Senior Software Developer", "")


def test_heading_variants_are_recognised():
    from backend.nlp.parser import split_sections
    text = """Neha Gupta
TECHNICAL SKILLS
Python, SQL
Work Experience:
Data Intern, Acme, Jan 2024 - Jun 2024
Education & Certifications
B.Tech, 2020 - 2024
Skills: Excel, Power BI
Experience with Python is a plus"""
    sec = split_sections(text)
    assert sec["skills"][:2] == ["Python, SQL", "Excel, Power BI"]
    assert sec["experience"][0].startswith("Data Intern")
    assert "B.Tech, 2020 - 2024" in sec["education"]
    # an ordinary sentence starting with a keyword is not a heading
    assert "Experience with Python is a plus" in sec["skills"]


def test_different_resumes_get_different_scores():
    weak = parse_resume("""Rahul Verma
rahul@example.com
Objective
I am a hardworking go-getter looking for a job.
Education
BCA, City College, 2021 - 2024
Skills
MS Office, communication, HTML""")
    strong = parse_resume(RESUME)
    assert ats_score(weak)["total"] < 45 < ats_score(strong)["total"]
    assert set(weak["skills"]) != set(strong["skills"])
