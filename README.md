# ResumeLens: AI-Powered Resume Intelligence and Job Matching

ResumeLens reads a resume the way an applicant tracking system (ATS) does. It compares the resume with a job description and gives a match rate, the missing keywords and specific fixes. It also searches live jobs and internships from LinkedIn, Internshala, Unstop, Wellfound, Naukri, Indeed and remote job boards, and ranks every listing by how well it fits the resume.

**Stack:** HTML/CSS/JavaScript frontend, Python Flask backend, SQLite database, classical NLP with TF-IDF.

## Features

| | |
|---|---|
| **Resume scanner** | Upload a PDF, DOCX or TXT resume and compare it with any job description. |
| **Match report** | A match rate (target 75%+) across five weighted categories: hard skills 50%, searchability 20%, soft skills 10%, recruiter tips 10%, formatting 10%. Shows a skill-by-skill comparison table and checks with fixes. |
| **Live jobs** | One search across eight platforms. Results are de-duplicated, ranked by match with your resume, and link to the original posting. |
| **Direct platform links** | Opens the search page on LinkedIn, Internshala, Unstop, Wellfound, Naukri and Fiverr for the same query. |
| **Skill gaps** | Simulates adding each missing skill to find the ones that would raise your matches most, then builds a 10-week learning plan. |
| **Accounts** | Sign up and log in (Flask-Login, hashed passwords). Each user's scan history and saved jobs are stored in SQLite. |
| **Dashboard** | Match-rate trend, scan history and saved jobs. |

## How the job platforms are reached

None of these platforms has a public job-search API. LinkedIn and Wellfound also prohibit scraping in their terms and block it, and scrapers break whenever a site changes its HTML. So ResumeLens uses official APIs that aggregate their listings legally:

| Platform | Source used | Key needed |
|---|---|---|
| LinkedIn, Internshala, Unstop, Wellfound, Naukri, Indeed | [JSearch](https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch) (Google for Jobs). Each result names the site it was published on, which is used to label and filter it. | Free RapidAPI key, 200 requests/month |
| Other Indian job boards | [Adzuna](https://developer.adzuna.com) | Free app ID and key |
| Remote jobs | [Remotive](https://remotive.com/api/remote-jobs) and [Remote OK](https://remoteok.com/api) | None |
| Fiverr | Direct search link only. Fiverr is a freelance gig marketplace, not a job board, and has no public search API. | None |

**Without any keys,** live search still works with the Remotive and Remote OK feeds, and the direct links always work.

**Coverage caveat:** JSearch only returns Internshala, Unstop or Wellfound listings that Google for Jobs has indexed. Some searches will return mostly LinkedIn, Naukri and Indeed results. For full coverage, use the direct links.

## Run it locally

Requires Python 3.10+.

```bash
git clone https://github.com/nishantchaubeyy/resumelens.git
cd resumelens
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # then add your API keys (all optional)
flask --app backend.app run --debug
```

Open http://localhost:5000. The Flask app serves the frontend and the API from the same address, so login cookies work without any CORS setup.

You can also open `frontend/index.html` directly in a browser. Scanning, reports, sample job matching and skill gaps all work without the server. Live job search and accounts need it.

### Get the API keys (free)

1. **JSearch:** create a RapidAPI account, subscribe to the JSearch Basic (free) plan, and copy your key into `RAPIDAPI_KEY`.
2. **Adzuna:** register at developer.adzuna.com and copy the app ID and key into `ADZUNA_APP_ID` and `ADZUNA_APP_KEY`.

Search results are cached in memory (JSearch and Adzuna for 1 hour, remote feeds for 6 hours) to save quota.

## Run the tests

```bash
pytest -q backend/tests
```

There are 19 tests. They cover skill extraction, resume parsing (including heading variants such as "Technical Skills:" or "Education & Certifications"), different resumes getting different scores, merging overlapping internship dates, job ranking, keyword filtering on remote boards, each job source (mocked with `responses`, so no network or keys are needed), de-duplication, quota-error handling, file upload (TXT and DOCX), sign-up and login, and isolation of each user's history.

## API

| Method and route | Body | Returns |
|---|---|---|
| `GET /api/health` | | `{ok}` |
| `POST /api/upload` | multipart `file` (PDF/DOCX/TXT, max 5 MB) | `{filename, text}` |
| `POST /api/parse` | `{text}` | `{profile, health}`: name, contact details, degree, CGPA, years of experience, skills, and a 100-point score |
| `GET /api/jobs/sources` | | configured sources and the platforms each covers |
| `POST /api/jobs/search` | `{q, location, kind: all\|job\|internship, platforms[], remote, resume_text}` | `{jobs[], sources[], by_platform, links[]}`, with each job's `match`, `matched` and `missing` skills |
| `POST /api/jobs/rank` | `{resume_text, jobs[]}` | jobs ranked by match |
| `POST /api/auth/register` / `login` / `logout`, `GET /api/auth/me` | `{name, email, password}` | `{user}` |
| `GET/POST /api/history`, `DELETE /api/history`, `DELETE /api/history/<id>` | scan item | login required |
| `GET /api/saved`, `POST /api/saved/toggle` | job summary | login required |

## How the scoring works

```
Match report
  hard   = Σ jd_count(matched skills) / Σ jd_count(all JD skills)
  soft   = same, for soft skills
  other  = (passes + ½·warnings) / checks          (searchability, recruiter tips, formatting)
  match  = 0.5·hard + 0.2·search + 0.1·soft + 0.1·recruiter + 0.1·format

Live job ranking (backend/nlp/matcher.py)
  skill  = |resume skills ∩ job skills| / |job skills|
  text   = cosine(TF-IDF(resume), TF-IDF(job)) / best cosine in the result set
  match  = 100 · (0.7·skill + 0.3·text)
```

Skills come from a taxonomy of about 110 skills with synonyms (`backend/data/skills.json`). Matching respects symbols, so "C++", "C#" and "Node.js" match correctly and "Java" never matches "JavaScript". Related skills are inferred: React implies JavaScript, and MySQL implies SQL.

## Project structure

```
backend/
  app.py              Flask app factory; serves frontend/index.html
  api.py              REST routes (upload, parse, jobs, history, saved)
  auth.py             register / login / logout with Flask-Login
  models.py           User, Scan, SavedJob (SQLAlchemy)
  nlp/
    skills.py         skill taxonomy and extraction
    parser.py         text extraction, resume parsing, health score
    matcher.py        TF-IDF + skill-overlap ranking
  jobs/
    __init__.py       parallel aggregator, de-duplication, ranking
    base.py           Job model, HTTP helper, TTL cache, publisher → platform mapping
    links.py          direct search links (LinkedIn, Internshala, Unstop, Wellfound, Naukri, Fiverr)
    sources/          jsearch.py, adzuna.py, remote_boards.py
  data/               skills.json, sample_jobs.json
  tests/              pytest suite
frontend/index.html   the complete web app
requirements.txt, .env.example
```

## Deploying

Any host that runs Python works, including Vercel (`pyproject.toml` sets `entrypoint = "backend.app:app"`), Render, or Railway:

```bash
gunicorn "backend.app:create_app()"
```

Set `SECRET_KEY` and your API keys as environment variables. SQLite is fine for local use (on Vercel, SQLite defaults to `/tmp/resumelens.db` which is ephemeral across cold starts). For persistent production storage, set `DATABASE_URL` to a Postgres database.

## Notes

- The sample resume and the 20 sample jobs are fictional.
- Live listings belong to their publishers. ResumeLens shows a summary and links to the original posting to apply.
