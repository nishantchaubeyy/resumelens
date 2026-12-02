"""Rank job listings against a resume: skill overlap + TF-IDF cosine similarity."""
import math
import re
from collections import Counter

from .skills import categories, extract_skills

SKILL_WEIGHT = 0.7
TEXT_WEIGHT = 0.3

_STOP = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "but", "by", "for", "from",
    "has", "have", "he", "in", "is", "it", "its", "of", "on", "or", "our",
    "she", "that", "the", "their", "them", "they", "this", "to", "was",
    "we", "were", "will", "with", "you", "your",
})
_TOKEN_RX = re.compile(r"\b[a-zA-Z][a-zA-Z0-9+#.]+\b")


def _tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN_RX.findall((text or "").lower()) if t not in _STOP]


def _tfidf_cosines(docs: list[str], query: str) -> list[float]:
    """Return sublinear TF-IDF cosine similarity between query and each doc."""
    tokenized = [_tokenize(d) for d in docs] + [_tokenize(query)]
    if not tokenized[-1]:
        return [0.0] * len(docs)
    n_docs = len(tokenized)
    df = Counter()
    for toks in tokenized:
        df.update(set(toks))

    def vec(toks: list[str]) -> dict[str, float]:
        tf = Counter(toks)
        v = {
            w: (1.0 + math.log(c)) * (math.log((1.0 + n_docs) / (1.0 + df[w])) + 1.0)
            for w, c in tf.items()
        }
        norm = math.sqrt(sum(val * val for val in v.values())) or 1.0
        return {w: val / norm for w, val in v.items()}

    vecs = [vec(t) for t in tokenized]
    qvec = vecs[-1]
    return [sum(dvec.get(w, 0.0) * qval for w, qval in qvec.items()) for dvec in vecs[:-1]]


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
    sims = _tfidf_cosines(docs, resume_text) if resume_text.strip() else [0.0] * len(jobs)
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
