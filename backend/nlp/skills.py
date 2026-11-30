"""Skill taxonomy: about 110 skills with synonyms, categories and implied skills.

The data lives in data/skills.json so the browser and the server share one taxonomy.
"""
import json
import re
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "skills.json"


@lru_cache(maxsize=1)
def _load():
    raw = json.loads(DATA.read_text(encoding="utf-8"))
    skills = []
    for s in raw["skills"]:
        alts = "|".join(re.escape(a) for a in s["aliases"])
        # Word boundaries that also respect symbols such as C++, C#, Node.js
        rx = re.compile(r"(?<![a-z0-9])(?:" + alts + r")(?![a-z0-9+#])", re.I)
        skills.append({"name": s["name"], "category": s["category"], "rx": rx})
    return skills, raw["implies"]


def categories():
    skills, _ = _load()
    return {s["name"]: s["category"] for s in skills}


def extract_skills(text: str):
    """Return (found, inferred) sets of canonical skill names."""
    skills, implies = _load()
    low = (text or "").lower()
    found = {s["name"] for s in skills if s["rx"].search(low)}
    inferred = set()
    grew = True
    while grew:
        grew = False
        for s in list(found | inferred):
            for t in implies.get(s, []):
                if t not in found and t not in inferred:
                    inferred.add(t)
                    grew = True
    return found, inferred


def count_skill(name: str, text: str) -> int:
    skills, _ = _load()
    for s in skills:
        if s["name"] == name:
            return len(s["rx"].findall(text or ""))
    return 0
