"""REST API: resume parsing, live job search, scan history and saved jobs."""
import json

from flask import Blueprint, current_app, jsonify, request
from flask_login import current_user, login_required

from .jobs import PLATFORMS, search_jobs, source_status
from .models import SavedJob, Scan, db
from .nlp import ats_score, extract_text, parse_resume, public_profile, rank_jobs

bp = Blueprint("api", __name__, url_prefix="/api")
MAX_UPLOAD = 5 * 1024 * 1024


@bp.get("/health")
def health():
    return jsonify(ok=True, service="resumelens", version=1)


# ------------------------------------------------------------- resume

@bp.post("/upload")
def upload():
    """Extract plain text from an uploaded PDF, DOCX or TXT resume."""
    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify(error="Attach a file in the 'file' field."), 400
    data = f.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        return jsonify(error="File is over 5 MB."), 413
    try:
        text = extract_text(f.filename, data)
    except ValueError as e:
        return jsonify(error=str(e)), 415
    except Exception:
        current_app.logger.exception("extract failed")
        return jsonify(error="Could not read that file. If it's a scanned PDF, paste the text instead."), 422
    if len(text.strip()) < 80:
        return jsonify(error="Very little text was found. Scanned PDFs can't be read; paste the text instead."), 422
    return jsonify(filename=f.filename, text=text)


@bp.post("/parse")
def parse():
    """Parse resume text into structured fields plus the 100-point health score."""
    text = (request.get_json(silent=True) or {}).get("text", "")
    if len(text.strip()) < 40:
        return jsonify(error="Send the resume text in 'text'."), 400
    p = parse_resume(text)
    return jsonify(profile=public_profile(p), health=ats_score(p))


# ------------------------------------------------------------- jobs

@bp.get("/jobs/sources")
def sources():
    return jsonify(sources=source_status(), platforms=PLATFORMS)


@bp.post("/jobs/search")
def jobs_search():
    d = request.get_json(silent=True) or {}
    q = (d.get("q") or "").strip()[:120]
    if not q:
        return jsonify(error="Enter a role or skill to search for."), 400
    kind = d.get("kind") if d.get("kind") in ("all", "job", "internship") else "all"
    platforms = [p for p in (d.get("platforms") or []) if p in PLATFORMS] or None
    res = search_jobs(q, location=(d.get("location") or "India")[:80], kind=kind, platforms=platforms,
                      remote=bool(d.get("remote")), resume_text=(d.get("resume_text") or "")[:60000])
    return jsonify(res)


@bp.post("/jobs/rank")
def jobs_rank():
    """Rank any list of jobs ({title, description}) against resume text."""
    d = request.get_json(silent=True) or {}
    jobs = [j for j in (d.get("jobs") or []) if isinstance(j, dict)][:200]
    return jsonify(jobs=rank_jobs(d.get("resume_text") or "", jobs))


# ------------------------------------------------------------- history (login required)

@bp.get("/history")
@login_required
def history():
    rows = current_user.scans.order_by(Scan.created_at.desc()).limit(200).all()
    return jsonify(items=[r.to_dict() for r in rows])


@bp.post("/history")
@login_required
def history_add():
    item = request.get_json(silent=True) or {}
    sid = str(item.get("id") or "")[:40]
    if not sid:
        return jsonify(error="Missing id."), 400
    payload = json.dumps(item)
    if len(payload) > 200_000:
        return jsonify(error="Scan is too large."), 413
    row = db.session.get(Scan, sid)
    if row and row.user_id != current_user.id:
        return jsonify(error="Not found."), 404
    if row:
        row.payload = payload
    else:
        db.session.add(Scan(id=sid, user_id=current_user.id, payload=payload))
    db.session.commit()
    return jsonify(ok=True), 201


@bp.delete("/history/<sid>")
@login_required
def history_delete(sid):
    row = db.session.get(Scan, sid)
    if not row or row.user_id != current_user.id:
        return jsonify(error="Not found."), 404
    db.session.delete(row)
    db.session.commit()
    return jsonify(ok=True)


@bp.delete("/history")
@login_required
def history_clear():
    current_user.scans.delete()
    db.session.commit()
    return jsonify(ok=True)


@bp.get("/saved")
@login_required
def saved():
    rows = current_user.saved.order_by(SavedJob.created_at.desc()).all()
    return jsonify(items=[r.to_dict() for r in rows])


@bp.post("/saved/toggle")
@login_required
def saved_toggle():
    job = request.get_json(silent=True) or {}
    key = str(job.get("id") or "")[:200]
    if not key:
        return jsonify(error="Missing job id."), 400
    row = current_user.saved.filter_by(job_key=key).first()
    if row:
        db.session.delete(row)
        saved_now = False
    else:
        keep = {k: job.get(k) for k in ("id", "title", "company", "location", "url", "source", "match")}
        db.session.add(SavedJob(user_id=current_user.id, job_key=key, payload=json.dumps(keep)))
        saved_now = True
    db.session.commit()
    return jsonify(saved=saved_now)
