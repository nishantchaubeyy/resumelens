"""Rank job listings against a resume: skill overlap + TF-IDF cosine similarity."""
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .skills import categories, extract_skills

SKILL_WEIGHT = 0.7
TEXT_WEIGHT = 0.3


def rank_jobs(resume_text: str, jobs: list) -> list:
    """Add match, matched and missing to each job dict and sort best first.

    match = 100 * (0.7 * skill_overlap + 0.3 * relative_text_similarity)
    """
    if not jobs:
        return jobs
    cats = categories()
    found, inferred = extract_skills(resume_text)
    have = found | inferred

    docs = [f"{j.get('title', '')} {j.get('description', '')}" for j in jobs]
    sims = [0.0] * len(jobs)
    if resume_text.strip():
        try:
            vec = TfidfVectorizer(stop_words="english", sublinear_tf=True, token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z0-9+#.]+\b")
            m = vec.fit_transform(docs + [resume_text])
            sims = cosine_similarity(m[-1], m[:-1]).ravel().tolist()
        except ValueError:  # empty vocabulary
            pass
    best = max(sims) or 1.0

    for j, doc, sim in zip(jobs, docs, sims):
        jf, _ = extract_skills(doc)
        hard = sorted(s for s in jf if cats.get(s) != "Soft skills")
        j["skills"] = hard
        matched = [s for s in hard if s in have]
        missing = [s for s in hard if s not in have]
        skill = len(matched) / len(hard) if hard else 0.5
        text = sim / best if resume_text.strip() else 0.0
        j["matched"], j["missing"] = matched, missing
        j["match"] = round(100 * (SKILL_WEIGHT * skill + TEXT_WEIGHT * text)) if resume_text.strip() else None
    jobs.sort(key=lambda j: (j["match"] is not None, j["match"] or 0), reverse=True)
    return jobs
