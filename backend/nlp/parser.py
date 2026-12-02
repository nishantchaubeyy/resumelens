"""Resume text extraction, parsing and the rule-based resume health score."""
import io
import re
from datetime import date

from .skills import extract_skills

# ---------------------------------------------------------------- extraction

def extract_text(filename: str, data: bytes) -> str:
    name = (filename or "").lower()
    if name.endswith(".txt"):
        if data.startswith((b"\xff\xfe", b"\xfe\xff")):
            return data.decode("utf-16", errors="ignore")
        return data.decode("utf-8-sig", errors="ignore")
    if name.endswith(".docx"):
        import docx  # python-docx

        doc = docx.Document(io.BytesIO(data))
        parts = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            for row in table.rows:
                parts.append(" | ".join(c.text for c in row.cells))
        return "\n".join(parts)
    if name.endswith(".pdf"):
        import pdfplumber

        with pdfplumber.open(io.BytesIO(data)) as pdf:
            return "\n".join((page.extract_text() or "") for page in pdf.pages)
    raise ValueError("Unsupported file type. Use PDF, DOCX or TXT.")


# ---------------------------------------------------------------- sections

HEADINGS = [
    ("summary", r"^(professional |career )?(summary|objective|profile|about me)$"),
    ("education", r"^(education|academic (details|background|qualifications?)|educational qualifications?)$"),
    ("experience", r"^((work|professional|relevant|industry) )?(experience|employment( history)?|internships?|work history|internship experience)$"),
    ("projects", r"^((academic|personal|key|major) )?projects?$"),
    ("skills", r"^((technical|key|core) )?skills?( (&|and) (tools|technologies|interests))?$|^tech(nical)? stack$|^technologies$"),
    ("certifications", r"^(certifications?|courses|certifications? (&|and) courses|licenses)$"),
    ("achievements", r"^(achievements|awards|accomplishments|honou?rs|extra.?curricular( activities)?|positions? of responsibility|leadership)$"),
    ("other", r"^(hobbies|interests|languages|publications|references|declaration|personal details)$"),
]
HEADINGS = [(k, re.compile(r)) for k, r in HEADINGS]


def split_sections(text: str) -> dict:
    out, cur = {"top": []}, "top"
    for raw in text.split("\n"):
        line = raw.strip()
        if not line:
            continue
        h = re.sub(r"[:\-–—|•]+$", "", line.lower()).strip()
        hit = next((k for k, rx in HEADINGS if len(h) < 45 and rx.match(h)), None)
        if hit:
            cur = hit
            out.setdefault(cur, [])
            continue
        out.setdefault(cur, []).append(line)
    return out


# ---------------------------------------------------------------- experience

MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
MON = "|".join(MONTHS)
RANGE = re.compile(
    rf"(?:\b({MON})[a-z]*\.?,?\s*)?(?:(\d{{1,2}})[/.-])?((?:19|20)\d{{2}})\s*(?:-|–|—|to|till)\s*"
    rf"(?:\b({MON})[a-z]*\.?,?\s*)?(?:(\d{{1,2}})[/.-])?((?:19|20)\d{{2}}|present|current|now|date|ongoing)",
    re.I,
)


def experience_years(lines, today=None) -> float:
    today = today or date.today()
    mi = lambda m: MONTHS.index(m.lower()[:3]) if m else -1  # noqa: E731
    spans = []
    for m in RANGE.finditer("\n".join(lines)):
        sm = mi(m.group(1)) if m.group(1) else (int(m.group(2)) - 1 if m.group(2) else 0)
        sy = int(m.group(3))
        end = m.group(6)
        if end[0].isdigit():
            ey = int(end)
            em = mi(m.group(4)) if m.group(4) else (int(m.group(5)) - 1 if m.group(5) else (11 if (m.group(1) or m.group(2)) else 0))
        else:
            ey, em = today.year, today.month - 1
        a, b = sy * 12 + sm, ey * 12 + em + 1
        if b > a and b - a < 600:
            spans.append((a, b))
    spans.sort()
    total, cur_end = 0, -1
    for a, b in spans:  # merge overlapping internships
        if a >= cur_end:
            total += b - a
            cur_end = b
        elif b > cur_end:
            total += b - cur_end
            cur_end = b
    return round(total / 12, 1)


# ---------------------------------------------------------------- parse

DEGREES = [
    ("Ph.D.", r"\bph\.?\s?d\b"), ("M.Tech", r"\bm\.?\s?tech\b|master of technology"),
    ("MCA", r"\bmca\b|master of computer applications"), ("MBA", r"\bmba\b"),
    ("M.Sc", r"\bm\.?\s?sc\b|master of science"), ("B.Tech", r"\bb\.?\s?tech\b|bachelor of technology"),
    ("B.E.", r"\bb\.?\s?e\.?\b(?=\s|$|,| in)|bachelor of engineering"),
    ("BCA", r"\bbca\b|bachelor of computer applications"), ("B.Sc", r"\bb\.?\s?sc\b|bachelor of science"),
    ("B.Com", r"\bb\.?\s?com\b"), ("Diploma", r"\bdiploma\b"),
]


def parse_resume(raw: str) -> dict:
    text = re.sub(r"[•●▪‣⁃▪◦]", "\n• ", raw.replace("\r", ""))
    text = re.sub(r"[ \t]+", " ", text)
    low = text.lower()
    sec = split_sections(text)

    email = (re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text) or [""])[0]
    phone = next((p.strip() for p in re.findall(r"\+?\d[\d ().-]{8,16}\d", text)
                  if 10 <= len(re.sub(r"\D", "", p)) <= 13), "")
    linkedin = (re.search(r"linkedin\.com/in/[\w-]+", low) or [""])[0]
    github = (re.search(r"github\.com/[\w-]+", low) or [""])[0]

    name = ""
    for line in [l.strip() for l in text.split("\n")[:6]]:
        if re.fullmatch(r"[A-Za-z][A-Za-z.'-]*(\s+[A-Za-z][A-Za-z.'-]*){1,3}", line) and not re.search(r"resume|curriculum|vitae|@", line, re.I):
            name = line.title()
            break

    edu = "\n".join(sec.get("education", [])) or text
    edu_low = edu.lower()
    degree = next((d for d, rx in DEGREES if re.search(rx, edu_low)), "")
    g = re.search(r"\b(?:c\.?g\.?p\.?a|s\.?g\.?p\.?a|gpa)\b\s*[:\-–]?\s*(\d{1,2}(?:\.\d{1,2})?)(?:\s*/\s*(10|4)(?:\.0)?)?", edu_low)
    pc = re.search(r"(\d{2}(?:\.\d{1,2})?)\s*%", edu_low)
    grade = f"{g.group(1)}{'/' + g.group(2) if g.group(2) else ''} CGPA" if g else (pc.group(1) + "%" if pc else "")
    years_found = [int(y) for y in re.findall(r"(?:19|20)\d{2}", edu) if int(y) < 2035]

    exp_lines = sec.get("experience", [])
    found, inferred = extract_skills(low)
    return {
        "text": text, "low": low, "sections": sec,
        "name": name, "email": email, "phone": phone, "linkedin": linkedin, "github": github,
        "degree": degree, "grade": grade, "grad_year": max(years_found) if years_found else None,
        "years": experience_years(exp_lines),
        "internships": sum(1 for l in exp_lines if re.search(r"\bintern(ship)?\b", l, re.I)),
        "skills": sorted(found), "inferred": sorted(inferred),
        "words": len(re.findall(r"[a-z][a-z'+#.-]*", low)),
    }


def public_profile(p: dict) -> dict:
    """The parse result without the bulky internal fields."""
    keep = ("name", "email", "phone", "linkedin", "github", "degree", "grade", "grad_year",
            "years", "internships", "skills", "inferred", "words")
    out = {k: p[k] for k in keep}
    out["sections"] = [k for k in p["sections"] if k != "top"]
    return out


# ---------------------------------------------------------------- health score

VERBS = ("achieved analysed analyzed architected automated built collaborated configured created delivered deployed "
         "designed developed engineered enhanced implemented improved increased integrated launched led managed mentored "
         "migrated optimized optimised organized reduced refactored researched resolved scaled shipped simplified "
         "streamlined tested trained wrote").split()
IMPACT = re.compile(r"\b\d[\d,.]*\s*(%|x\b|\+|k\b|lakh|crore|users|customers|students|requests|records|ms\b|seconds|hours|days|times|members|clients|downloads|classes|resumes|images)")


def ats_score(p: dict) -> dict:
    sec = p["sections"]
    has = lambda k: bool(sec.get(k))  # noqa: E731
    s = {}
    s["contact"] = (4 if p["email"] else 0) + (3 if p["phone"] else 0) + (3 if p["linkedin"] or p["github"] else 0)
    s["sections"] = (5 if has("education") else 0) + (5 if has("experience") else 0) + (4 if has("projects") else 0) + (6 if has("skills") else 0)
    s["skills"] = min(20, round(len(p["skills"]) * 1.5))
    bullets = "\n".join(sec.get("experience", []) + sec.get("projects", [])).lower()
    verbs = [v for v in VERBS if re.search(rf"\b{v}\b", bullets)]
    s["verbs"] = min(15, round(len(verbs) * 1.5))
    impact = len(IMPACT.findall(bullets))
    s["impact"] = min(15, impact * 3)
    w = p["words"]
    s["length"] = 10 if 350 <= w <= 900 else (6 if 200 <= w <= 1200 else 3)
    pro = len(re.findall(r"\b(i|me|my)\b", p["low"]))
    weak = len(re.findall(r"responsible for|worked on|helped with|various|etc\.|hardworking|go-getter", p["low"]))
    s["clarity"] = max(0, 10 - min(5, pro) - min(5, weak * 2))
    return {"total": sum(s.values()), "parts": s, "verbs": len(verbs), "impact": impact}
