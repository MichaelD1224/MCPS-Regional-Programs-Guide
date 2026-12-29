#!/usr/bin/env python3
"""Extract ALL course data from hs-pos-v21.pdf for the MCPS Regional Programs Guide.

SOLE SOURCE: MCPS High School Program of Study 2027-2028 (hs-pos-v.21.pdf).
Scope: every course table in the PDF — Departmental Course Offerings
(printed pp.16-69, incl. Alternative Learning Outcomes pp.68-69),
CTE Programs of Study (pp.70-209), and The Centers of Montgomery County
(pp.210-252) — plus regional listings/application text on pp.8-10 and the
regions table on p.210.

Method: PyMuPDF word coordinates. Course tables have fixed columns
(title | code | credit | info | prerequisites | level marker) and a
full-width description paragraph under each row. Split codes printed with
spaces (e.g. "ITC 2005A/B", "SCI2060 A/B", "ART2214A/ B") and BX suffixes
are normalized. A completeness audit in tools/qa-report.json reconciles
every course-code-like token in the PDF text (pp.16-252) against the
extracted codes.

Usage (from repo root):
    python3 tools/extract.py --pdf /path/to/hs-pos-v21.pdf
Writes data.json + data.js next to index.html and tools/qa-report.json.
Requires PyMuPDF (pip install pymupdf).
"""
import argparse, json, re, sys
from pathlib import Path

import pymupdf

PRINTED_OFFSET = 6  # printed page N == PDF page index N+5 (0-based) -> doc[N+5]

CENTERS = [
    ("ARTS", "Aesthetics, Repertoire, Technique & Self-Expression"),
    ("GLOBE", "Global Learning, Opportunity, Biliteracy and Engagement"),
    ("LEAD", "Leadership, Empowerment, Action and Development"),
    ("MED", "Medical Exploration and Discovery"),
    ("STEM", "Science, Technology, Engineering and Math"),
    ("MC2", "The Montgomery College Middle College"),
]

# (center, program name as printed, first printed page)
PROGRAMS = [
    ("ARTS", "Animation & Game Design", 211),
    ("ARTS", "Communication Arts Program (CAP)", 213),
    ("ARTS", "Dance", 215),
    ("ARTS", "Graphic Design", 216),
    ("ARTS", "Music", 218),
    ("ARTS", "Theatre", 219),
    ("ARTS", "Video & Audio Production", 220),
    ("ARTS", "Visual Art", 221),
    ("GLOBE", "Critical Languages, Cultures, and Global Connections (Chinese)", 223),
    ("GLOBE", "Humanities", 225),
    ("GLOBE", "International Baccalaureate Diploma Programme", 226),
    ("LEAD", "Global Ecology and Leadership", 228),
    ("LEAD", "Junior Reserve Officers' Training Corps (JROTC)", 229),
    ("LEAD", "Leadership, Law, and Criminal Justice", 230),
    ("LEAD", "Leadership for Social Justice", 231),
    ("MED", "Biotechnology Studies", 232),
    ("MED", "Clinical Healthcare: Medical Assistant", 234),
    ("MED", "Clinical Healthcare: Pharmacy Technician", 236),
    ("MED", "Medical Science", 238),
    ("STEM", "Aviation", 239),
    ("STEM", "Cybersecurity", 241),
    ("STEM", "Engineering", 243),
    ("STEM", "Environmental Science & Agriculture", 245),
    ("STEM", "Environmental Science & Horticulture", 246),
    ("STEM", "Machine Learning and Data Science", 247),
    ("STEM", "Science, Mathematics and Computer Science (SMCS)", 249),
    ("MC2", "Middle College", 252),
]
LAST_PAGE = 252

# Departmental collections (printed pp.16-69): (name, first page, last page).
# Page ranges from the Contents (pp.ii-iii); Interdisciplinary/Research is
# p.67 and Alternative Learning Outcomes (ALO) pp.68-69 as printed.
DEPARTMENTS = [
    ("Computer Science, Engineering, or Technology Education", 16, 17),
    ("English Language Arts and Reading", 18, 22),
    ("English Language Development (ELD) Program", 23, 23),
    ("Health Education / Physical Education", 24, 26),
    ("Mathematics", 27, 31),
    ("Science", 32, 36),
    ("Social Studies", 37, 43),
    ("Visual & Performing Arts", 44, 56),
    ("World Languages", 57, 64),
    ("Career Connected Learning", 65, 66),
    ("Interdisciplinary and Research Courses", 67, 67),
    ("Alternative Learning Outcomes (ALO)", 68, 69),
]
# Departmental pages with a printed grade-level pathway chart.
PATHWAY_PAGES = {"English Language Arts and Reading": 18, "Mathematics": 27,
                 "Science": 32, "Social Studies": 37}

# CTE Programs of Study (printed pp.70-209): (name as in Contents, first page).
CTE_PROGRAMS = [
    ("Advanced Manufacturing", 70), ("Agricultural Science", 73),
    ("Horticulture", 76), ("Animation & Game Design", 78),
    ("Graphic Communications", 81), ("Video and Audio Production", 84),
    ("Architectural Design and Drafting", 87), ("Carpentry", 93),
    ("Electrical", 99),
    ("Heating, Ventilation, Air Conditioning and Refrigeration", 105),
    ("Masonry", 111), ("Plumbing", 114), ("Computer Programming", 117),
    ("Cybersecurity", 120), ("Machine Learning and Data Science", 125),
    ("Networking Systems", 128), ("Early Childhood Education", 133),
    ("Teacher Academy of Maryland (TAM)", 136),
    ("Financial Services and Accounting", 139), ("Biomedical Science", 142),
    ("Biotechnology", 145), ("Certified Clinical Medical Assistant", 148),
    ("Certified Nursing Assistant", 151), ("Cosmetology", 156),
    ("Pharmacy Technician", 159), ("Physical Rehabilitation", 162),
    ("Culinary Arts", 165), ("Hotel and Resort Management", 170),
    ("Management and Entrepreneurship", 174), ("Marketing Services", 178),
    ("Criminal Justice and Law Enforcement", 181), ("Firefighter", 187),
    ("Emergency Medical Technician", 189),
    ("Junior Reserve Officers' Training Corps (JROTC)", 192),
    ("Aeronautics, Aviation, Aerospace Science and Technology", 195),
    ("Automotive Collision", 198), ("Automotive Technology", 204),
]
CTE_LAST_PAGE = 209

# Regions + high schools, printed p.210 table (verbatim names).
REGIONS = [
    ("Southern", ["Bethesda-Chevy Chase", "Montgomery Blair", "Albert Einstein",
                  "Northwood", "Walt Whitman"]),
    ("Eastern", ["James Hubert Blake", "Paint Branch", "Sherwood", "Springbrook"]),
    ("Central South", ["Walter Johnson", "John F. Kennedy", "Wheaton",
                       "Charles W. Woodward"]),
    ("Central", ["Winston Churchill", "Richard Montgomery", "Rockville",
                 "Thomas S. Wootton"]),
    ("Central North", ["Gaithersburg", "Col. Zadok Magruder", "Quince Orchard",
                       "Watkins Mill"]),
    ("Northern", ["Clarksburg", "Damascus", "Northwest", "Poolesville",
                  "Seneca Valley"]),
]
SCHOOL_REGION = {s: r for r, ss in REGIONS for s in ss}
# Aliases as they appear in AVAILABLE AT lines -> p.210 school name.
ALIASES = {
    "BLAKE": "James Hubert Blake", "JAMES HUBERT BLAKE": "James Hubert Blake",
    "GAITHERSBURG": "Gaithersburg", "CHARLES WOODWARD": "Charles W. Woodward",
    "CHARLES W WOODWARD": "Charles W. Woodward", "WOODWARD": "Charles W. Woodward",
    "MONTGOMERY BLAIR": "Montgomery Blair", "BLAIR": "Montgomery Blair",
    "RICHARD MONTGOMERY": "Richard Montgomery", "NORTHWOOD": "Northwood",
    "SENECA VALLEY": "Seneca Valley", "ALBERT EINSTEIN": "Albert Einstein",
    "EINSTEIN": "Albert Einstein", "NORTHWEST": "Northwest",
    "DAMASCUS": "Damascus", "QUINCE ORCHARD": "Quince Orchard",
    "WINSTON CHURCHILL": "Winston Churchill", "CHURCHILL": "Winston Churchill",
    "THOMAS S WOOTTON": "Thomas S. Wootton", "WOOTTON": "Thomas S. Wootton",
    "WALTER JOHNSON": "Walter Johnson", "COL ZADOK MAGRUDER": "Col. Zadok Magruder",
    "MAGRUDER": "Col. Zadok Magruder", "POOLESVILLE": "Poolesville",
    "SHERWOOD": "Sherwood", "WALT WHITMAN": "Walt Whitman",
    "WHITMAN": "Walt Whitman", "BETHESDA-CHEVY CHASE": "Bethesda-Chevy Chase",
    "JOHN F KENNEDY": "John F. Kennedy", "KENNEDY": "John F. Kennedy",
    "SPRINGBROOK": "Springbrook", "WATKINS MILL": "Watkins Mill",
    "PAINT BRANCH": "Paint Branch", "CLARKSBURG": "Clarksburg",
    "ROCKVILLE": "Rockville", "WHEATON": "Wheaton",
    "BETHESDA CHEVY CHASE": "Bethesda-Chevy Chase",
    "COL. ZADOK MAGRUDGER": "Col. Zadok Magruder",  # as printed p.195
    "COL ZADOK MAGRUDGER": "Col. Zadok Magruder",
    "THOMAS EDISON": "Thomas Edison High School of Technology",
    "EDISON": "Thomas Edison High School of Technology",
}

CODE_RE = re.compile(r"^[A-Z]{2,4}\d{3,4}[A-Z]?(?:/[A-Z])?$")
LEVELS = {"*": "GC (General Course)", "}": "H (Honors)", "⚡": "AL (Advanced-Level)"}


def clean(text):
    text = text.replace("\u00ad", "")
    text = re.sub(r"(\w)-\s+(Center\b)", r"\1 - \2", text)  # "Biology-Center Programs"
    text = re.sub(r"(\w)-\s+(\w)", r"\1\2", text)  # de-hyphenate line breaks
    text = re.sub(r"([a-z])(Center Programs)", r"\1 - \2", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def lines_of(words):
    """Group words into visual lines: list of (y, [words sorted by x])."""
    out = []
    for w in sorted(words, key=lambda w: (w[1], w[0])):
        if out and abs(w[1] - out[-1][0]) <= 3:
            out[-1][1].append(w)
        else:
            out.append((w[1], [w]))
    return [(y, sorted(ws, key=lambda w: w[0])) for y, ws in out]


def line_text(ws):
    return " ".join(w[4] for w in ws)


def page_words(doc, printed):
    seen, out = set(), []
    for w in doc[printed + PRINTED_OFFSET - 1].get_text("words"):
        key = (round(w[0], 1), round(w[1], 1), w[4])
        if key not in seen:  # some headings have a duplicated text layer
            seen.add(key)
            out.append(w)
    return out


def is_footer(y, text):
    return y > 735 or "High School Program of Study" in text


def parse_available(doc, printed):
    """Return (raw_available_text, [school names]) from AVAILABLE AT lines."""
    words = page_words(doc, printed)
    ls = lines_of(words)
    raw, schools = "", []
    for i, (y, ws) in enumerate(ls):
        t = line_text(ws)
        if t.startswith("AVAILABLE AT"):
            parts = [t]
            for y2, ws2 in ls[i + 1:]:
                t2 = line_text(ws2)
                # continuation: all-caps line (school names wrap)
                if t2 == t2.upper() and re.search(r"[A-Z]", t2) and len(t2) < 120:
                    parts.append(t2)
                else:
                    break
            raw = clean(" ".join(parts))
            break
    if raw:
        body = re.sub(r"^AVAILABLE AT\s+", "", raw)
        body = re.sub(r"\bHS\b", "", body)
        for chunk in re.split(r",|\bAND\b", body):
            key = re.sub(r"[^A-Z\- ]", "", chunk.upper()).strip()
            key = re.sub(r"\s+", " ", key)
            if not key:
                continue
            if key in ALIASES:
                schools.append(ALIASES[key])
            else:
                schools.append(f"UNMATCHED:{chunk.strip()}")
    return raw, schools


def parse_intro(doc, printed, name):
    """Program description: text after AVAILABLE AT block, before GRADE grid
    / electives heading / course table. For MC2: after MIDDLE COLLEGE heading."""
    words = [w for w in page_words(doc, printed) if not is_footer(w[1], w[4])]
    ls = lines_of(words)
    start = None
    for i, (y, ws) in enumerate(ls):
        t = line_text(ws)
        if t.startswith("AVAILABLE AT"):
            start = i + 1
            # skip wrapped all-caps school lines
            while start < len(ls):
                t2 = line_text(ls[start][1])
                if t2 == t2.upper() and re.search(r"[A-Z]", t2) and len(t2) < 120:
                    start += 1
                else:
                    break
            break
        if name == "Middle College" and t == "MIDDLE COLLEGE":
            start = i + 1
            break
    if start is None:
        return ""
    parts = []
    for y, ws in ls[start:]:
        t = line_text(ws)
        if "GRADE 9" in t or "COURSE TITLE" in t or "ELECTIVE" in t.upper() and t == t.upper():
            break
        if name == "Middle College" and t.startswith("SCHOOL"):
            break
        parts.append(t)
    return clean(" ".join(parts))


def parse_sequence(doc, printed):
    """Grade 9-12 grid on the program's first page. Returns {9:[],...} or None."""
    words = page_words(doc, printed)
    ls = lines_of(words)
    header_y = None
    for y, ws in ls:
        t = line_text(ws)
        if "GRADE 9" in t and "GRADE 12" in t:
            header_y = y
            break
    if header_y is None:
        return None
    bounds = [(0, 185), (185, 315), (315, 445), (445, 612)]
    seq = {9: [], 10: [], 11: [], 12: []}
    for y, ws in ls:
        if y <= header_y + 4 or is_footer(y, line_text(ws)):
            continue
        t = line_text(ws)
        if "COURSE TITLE" in t or "COURSE CREDIT" in t or "GC*" in t:
            break
        if t.startswith("*Internship") or t.startswith("**Course"):
            break
        if t == t.upper() and ("ELECTIVE" in t or "OFFERINGS" in t) and "¡" not in t:
            break
        for gi, (x0, x1) in enumerate(bounds):
            col = [w for w in ws if x0 <= w[0] < x1]
            if not col:
                continue
            text = clean(line_text(col).replace("¡", "•"))
            if not text:
                continue
            grade = 9 + gi
            if text.startswith("•") or text == "OR" or not seq[grade]:
                seq[grade].append(text)
            else:
                seq[grade][-1] = clean(seq[grade][-1] + " " + text)
    for g in seq:
        seq[g] = [s for s in (clean(re.sub(r"\*\s*Internship.*$", "", x).replace("•", "").strip())
                              for x in seq[g]) if s]
    return seq


# Two grids do not fit the standard 4-column layout (audience column on
# p.223; DP subject-groups column + spanning Grade 11/12 column on p.226).
# Transcribed by hand from those pages; wording is the PDF's.
SEQUENCE_OVERRIDES = {
    "Critical Languages, Cultures, and Global Connections (Chinese)": {
        "9": ["Students with no prior Chinese study: Chinese 1 & 2, Double Period",
              "Students with prior coursework, native, or heritage speakers: Chinese 4",
              "Both groups: Functional Fine Arts & Craft - Center Program"],
        "10": ["Students with no prior Chinese study: Chinese 3 & 4, Double Period",
               "Students with prior coursework, native, or heritage speakers: Chinese 5 & 6, Double Period",
               "Both groups: East Asian History - Center Program"],
        "11": ["Students with no prior Chinese study: Chinese 5",
               "Students with prior coursework, native, or heritage speakers: AP Chinese Language & Culture",
               "Both groups: Global Issues - Center Program (includes yearlong, local "
               "cross-cultural experience; project-based service learning)"],
        "12": ["Students with no prior Chinese study: AP Chinese Language & Culture",
               "Students with prior coursework, native, or heritage speakers: Chinese 7",
               "Both groups: Global Connections (includes yearlong, local "
               "cross-cultural experience; project-based service learning)"],
    },
    "International Baccalaureate Diploma Programme": {
        "9": ["Honors English 9 A/B - Center Program", "World Language",
              "AP U.S. Government and Politics",
              "Honors Biology A/B - Center Program",
              "Integrated Algebra 1 or higher",
              "Visual and Performing Arts, Technology, and Physical and Health "
              "Education (to fulfill Maryland graduation requirements)",
              "MYP Personal Project, Community Engagement, Interdisciplinary Learning"],
        "10": ["Honors English 10 A/B - Center Program", "World Language",
               "AP U.S. History",
               "Honors Chemistry or Honors Physics - Center Program",
               "Integrated Algebra 2 or higher"],
        "11": ["DP subject groups (Grades 11-12): Group 1: Language A — IB English",
               "Group 2: Language B — IB Language Acquisition: World Language 1- or 2-year course",
               "Group 3: Individuals and Societies — IB History 1- or 2-year course",
               "Group 4: Sciences — IB Science 1 or 2 years",
               "Group 5: Mathematics — IB Math SL or HL",
               "Group 6: The Arts or IB Elective — IB Arts or IB Elective 1- or 2-year "
               "course, OR another IB course from Groups 2, 3, or 4",
               "The IB Core: Theory of Knowledge, Extended Essay, and Creativity, "
               "Action, Service"],
        "12": ["See Grade 11 — DP courses are chosen from each of the 6 subject "
               "areas (see note below)."],
    },
}
SEQUENCE_NOTES = {
    "International Baccalaureate Diploma Programme":
        "Course progressions are subject to change. Note: Courses are chosen from "
        "each of the 6 subject areas: 3 Higher Level courses (HL; 2-year courses) "
        "and 3 Standard Level courses (SL; 1-2 year courses) or 4 Higher Level "
        "courses (HL; 2-year courses) and 2 Standard Level courses (SL; 1-2 year "
        "courses). Individual IB DP schedules are highly personalized based on "
        "student interests and goals; no two schedules look exactly alike. (p.226)",
    "Science, Mathematics and Computer Science (SMCS)":
        "*Internship completed during the summer between grades 11 and 12; some "
        "internships may continue through grade 12 and may earn graduation credit; "
        "internships can be with universities, research labs, etc. (p.249)",
}


def parse_electives(doc, first, last):
    """Elective-offerings blocks: ALL-CAPS heading containing ELECTIVE,
    followed by listing lines until the course table."""
    out = []
    for printed in range(first, last + 1):
        ls = lines_of(page_words(doc, printed))
        for i, (y, ws) in enumerate(ls):
            t = line_text(ws).strip()
            if ("ELECTIVE" in t or "OFFERINGS" in t) and t == t.upper() and "¡" not in t and len(t) < 80:
                items = []
                for y2, ws2 in ls[i + 1:]:
                    t2 = line_text(ws2)
                    if "COURSE TITLE" in t2 or "COURSE CREDIT" in t2 or is_footer(y2, t2):
                        break
                    if ("ELECTIVE" in t2 or "OFFERINGS" in t2) and t2 == t2.upper():
                        break
                    # split multi-column listing by large x gaps
                    segs, cur = [], [ws2[0]]
                    for w in ws2[1:]:
                        if w[0] - cur[-1][2] > 28:
                            segs.append(cur); cur = [w]
                        else:
                            cur.append(w)
                    segs.append(cur)
                    for s in segs:
                        txt = clean(line_text(s))
                        if txt:
                            items.append(txt)
                if items:
                    out.append({"heading": t.title(), "items": items, "page": printed})
    return out


FULL_CODE_RE = re.compile(r"^[A-Z]{3}\d{4}(?:A/BX|A/B/BX|A/B/X|BX|A/B|[A-Z](?:/[A-Z])?)?$")
CODE_PREFIX_RE = re.compile(r"^[A-Z]{3}$")
CODE_NUM_RE = re.compile(r"^\d{4}(?:A/BX|A/B/BX|BX|A/B|[A-Z](?:/[A-Z])?)?$")
CODE_SLASH_RE = re.compile(r"^[A-Z]{3}\d{4}[A-Z]/$")

STOP_PATTERNS = [
    r"^COURSE TITLE", r"^PER SEMESTER", r"^POS IN\b", r"^AVAILABLE AT\b",
    r"^CAREER CLUSTER", r"^PROGRAM PURPOSE", r"^PROGRAM STATUS",
    r"^GRADE-LEVEL COURSE", r"^CONCENTRATOR", r"^COMPLETER",
    r"^INDUSTRY-RECOGNIZED", r"^PRIMARY CREDENTIAL", r"^DUAL ENROLLMENT AND ALL",
    r"^Electives( \(Cont\.\))?$", r"^IB Courses$",
    r"^Concentrated Physical Education", r"^Specialty Physical Education",
    r"^[A-Z]( [A-Z]){4,}",  # spaced-out section headings
]


def is_stop_line(text):
    if any(re.search(p, text) for p in STOP_PATTERNS):
        return True
    # all-caps heading line (next program / variant heading), not a sentence
    words = text.split()
    return len(words) >= 3 and text == text.upper() and any(c.isalpha() for c in text)


def find_anchors(words):
    """Course-code anchors in the code column (x 205-285), including codes
    printed split across words: 'ITC 2005A/B', 'SCI2060 A/B', 'ART2214A/ B',
    'SCI 2045 A/B'. Returns [{code, x, y}] sorted by y."""
    ws = sorted(words, key=lambda w: (round(w[1]), w[0]))
    anchors, used = [], set()
    for i, w in enumerate(ws):
        if i in used or not (205 < w[0] < 280):
            continue
        code, span = None, [i]
        if FULL_CODE_RE.match(w[4]):
            code = w[4]
            # append following suffix word(s): 'A/B', 'A /B', '/B', 'BX'
            if not re.search(r"[A-Z]$", code[7:]):
                suffix = ""
                for j in range(i + 1, min(i + 5, len(ws))):
                    w2 = ws[j]
                    if abs(w2[1] - w[1]) <= 3 and w[2] <= w2[0] < 300 and \
                            w2[4] in ("A/B", "/B", "A", "/", "B", "BX", "/BX", "/X"):
                        suffix += w2[4]; span.append(j)
                    else:
                        break
                if suffix and FULL_CODE_RE.match(code + suffix):
                    code += suffix
        elif CODE_SLASH_RE.match(w[4]):
            code = w[4]
            for j in range(i + 1, min(i + 4, len(ws))):
                w2 = ws[j]
                if abs(w2[1] - w[1]) <= 3 and w2[4] == "B":
                    code += "B"; span.append(j); break
        elif CODE_PREFIX_RE.match(w[4]):
            for j in range(i + 1, min(i + 4, len(ws))):
                w2 = ws[j]
                if abs(w2[1] - w[1]) <= 3 and CODE_NUM_RE.match(w2[4]):
                    code = w[4] + w2[4]; span.append(j)
                    for k in range(j + 1, min(j + 4, len(ws))):
                        w3 = ws[k]
                        if abs(w3[1] - w[1]) <= 3 and w3[4] == "A/B" and not code.endswith("A/B"):
                            code += "A/B"; span.append(k)
                        break
                    break
        if code:
            # real table rows carry a credit token on the row line
            # (CCL2016 Educational Support Aide is non-credit); this rejects
            # code-shaped tokens in sequence grids, e.g. 'III1200' (p.156)
            has_credit = any(abs(w2[1] - w[1]) <= 4 and 265 < w2[0] < 340 and
                             w2[4] in (".25", ".5", "1", "1.0", "1.5", "2")
                             for w2 in ws)
            # ALO Life Skills rows (p.69) print no credit column
            if has_credit or code in ("CCL2016", "EDU2001", "EDU2002",
                                      "ITC2026", "NSS2007", "NSS2048",
                                      "ENR2037"):
                anchors.append({"code": code, "x": w[0], "y": w[1]})
            used.update(span)
    return sorted(anchors, key=lambda a: a["y"])


def headings_on_page(doc, printed):
    """Subsection headings (font >= 12pt, not level markers / pathway /
    spaced section titles): [(y, text)]."""
    out, seen = [], set()
    for block in doc[printed + PRINTED_OFFSET - 1].get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            txt = clean(" ".join(s["text"] for s in line["spans"]))
            size = max((s["size"] for s in line["spans"]), default=0)
            if not txt or size < 12 or txt in ("*", "}", "⚡"):
                continue
            if "GRADE-LEVEL" in txt or "PATHWAYS" in txt or "Program of Study" in txt:
                continue
            if len(re.findall(r"\b[A-Z]\b", txt)) >= 5:  # spaced section heading
                continue
            y = line["bbox"][1]
            if (round(y), txt) in seen:
                continue
            seen.add((round(y), txt))
            out.append((y, txt))
    return sorted(out)


def parse_courses(doc, first, last, qa, with_categories=False):
    """All standard course-table rows on printed pages first..last.
    Descriptions may continue onto the next page."""
    # anchors per page
    page_anchors = {}
    flat = []  # (page, anchor)
    for printed in range(first, last + 1):
        anchors = find_anchors(page_words(doc, printed))
        page_anchors[printed] = anchors
        flat.extend((printed, a) for a in anchors)
    headings = []
    if with_categories:
        for printed in range(first, last + 1):
            headings.extend((printed, y, t) for y, t in headings_on_page(doc, printed))
    courses = []
    for idx, (printed, aw) in enumerate(flat):
        ay = aw["y"]
        next_page, next_y = (flat[idx + 1][0], flat[idx + 1][1]["y"]) \
            if idx + 1 < len(flat) else (last, 9999)
        title_parts, prereq_parts, desc_parts = [], [], []
        credit, info, marker = "", "", ""
        # title / credit / info / prereq / marker from the anchor page
        for y, ws in lines_of(page_words(doc, printed)):
            t = line_text(ws)
            if "COURSE TITLE" in t or "PER SEMESTER" in t or is_footer(y, t):
                continue
            if ay - 18 <= y <= ay + 11:
                left = [w for w in ws if w[0] < 212]
                right = [w for w in ws if 400 <= w[0] < 520]
                if ay - 13 <= y <= ay + 11 and left:
                    title_parts.append(line_text(left))
                if ay - 13 <= y <= ay + 11 and right:
                    prereq_parts.append(line_text(right))
                for w in ws:
                    if 270 <= w[0] < 330 and abs(y - ay) <= 3 and re.fullmatch(r"[\d.]+", w[4]):
                        credit = w[4]
                    if 330 <= w[0] < 400 and abs(y - ay) <= 3:
                        info = (info + " " + w[4]).strip()
                    if w[0] >= 520 and w[4] in LEVELS and ay - 9 <= y <= ay + 3:
                        marker = w[4]
        # description: full-width lines after the row, across page breaks,
        # stopping at the next anchor or a heading/intro block
        stop = False
        for pg in range(printed, min(next_page, printed + 1) + 1):
            if stop:
                break
            for y, ws in lines_of(page_words(doc, pg)):
                if pg == printed and y <= ay + 11:
                    continue
                if pg == next_page and pg != printed and y >= next_y - 13:
                    stop = True; break
                if pg == printed and next_page == printed and y >= next_y - 13:
                    break
                t = line_text(ws)
                if is_footer(y, t) or "COURSE TITLE" in t or "PER SEMESTER" in t \
                        or t.startswith("COURSE CREDIT"):
                    continue
                if is_stop_line(t):
                    stop = True; break
                left = [w for w in ws if w[0] < 212]
                right = [w for w in ws if 400 <= w[0] < 520]
                if left and left[0][0] < 80:
                    desc_parts.append(t)
                elif pg == printed and right and not left and y < ay + 60:
                    prereq_parts.append(line_text(right))
        category = ""
        if with_categories:
            for hp, hy, ht in headings:
                if hp < printed or (hp == printed and hy < ay - 5):
                    category = ht
                else:
                    break
            category = re.sub(r" \(Cont\.\)$", "", category)
        course = {
            "title": clean(" ".join(title_parts)),
            "code": aw["code"],
            "creditPerSemester": credit or "Not specified in the source PDF",
            "courseInfo": clean(info),
            "prerequisites": clean(" ".join(prereq_parts)),
            "level": LEVELS.get(marker, "Not specified in the source PDF"),
            "levelMarker": marker,
            "description": clean(" ".join(desc_parts)),
            "page": printed,
            "category": category,
            "kind": "elective" if "elective" in category.lower() else "",
            "grades": [],
            "gradeSource": "",
        }
        if not course["title"] or not course["description"]:
            qa.append(f"p.{printed} {course['code']}: title={course['title']!r} "
                      f"desc_len={len(course['description'])}")
        courses.append(course)
    return courses


def parse_school_list(raw):
    body = re.sub(r"^AVAILABLE AT\s+", "", raw)
    body = re.sub(r"\bONLY\b", "", body)
    body = re.sub(r"\bHS\b", "", body)
    schools, unmatched = [], []
    for chunk in re.split(r",|\bAND\b", body):
        key = re.sub(r"[^A-Z\- ]", "", chunk.upper()).strip()
        key = re.sub(r"\s+", " ", key)
        if not key:
            continue
        if key in ALIASES:
            if ALIASES[key] not in schools:
                schools.append(ALIASES[key])
        else:
            unmatched.append(chunk.strip())
    return schools, unmatched


def school_objs(schools):
    return [{"name": s,
             "region": SCHOOL_REGION.get(s, "Not specified in the source PDF")}
            for s in schools]


def regions_of(schools):
    return sorted({SCHOOL_REGION[s] for s in schools if s in SCHOOL_REGION},
                  key=lambda r: [x[0] for x in REGIONS].index(r))


def norm_title(s):
    s = s.lower()
    s = re.sub(r"\b(dp|a/b|c/d|hs|bx)\b", " ", s)
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def tag_grades_from_sequence(courses, sequence, source_label):
    if not sequence:
        return
    for c in courses:
        t = norm_title(c["title"])
        grades = []
        for g in ("9", "10", "11", "12"):
            items = [norm_title(x) for x in sequence.get(g, [])]
            if any(it and (it == t or it.startswith(t + " ") or t.startswith(it + " ") or
                           t.split(" ")[:3] == it.split(" ")[:3]) for it in items):
                grades.append(int(g))
        if grades:
            c["grades"] = grades
            c["gradeSource"] = source_label


def tag_grades_from_title(courses):
    for c in courses:
        if c["grades"]:
            continue
        m = re.search(r"\b(?:English|Math|Science|Social Studies|Art|"
                      r"Culinary Essentials|ALO [A-Za-z ]*?) (9|10|11|12)\b", c["title"])
        if m:
            c["grades"] = [int(m.group(1))]
            c["gradeSource"] = "Grade in course title (source PDF)"


def parse_pathway(doc, printed):
    """Departmental grade-level pathway chart (pp.18/27/32/37)."""
    ls = lines_of(page_words(doc, printed))
    header_y, header_x = None, None
    for y, ws in ls:
        t = line_text(ws)
        if "GRADE 9" in t and "GRADE 12" in t:
            header_y, header_x = y, ws[0][0]
            break
    if header_y is None:
        return None
    bounds = [(0, 155), (155, 285), (285, 415), (415, 612)] if header_x < 85 \
        else [(0, 173), (173, 303), (303, 433), (433, 612)]
    seq = {9: [], 10: [], 11: [], 12: []}
    for y, ws in ls:
        if y <= header_y + 4 or is_footer(y, line_text(ws)):
            continue
        t = line_text(ws)
        if "COURSE TITLE" in t:
            break
        for gi, (x0, x1) in enumerate(bounds):
            col = [w for w in ws if x0 <= w[0] < x1]
            if not col:
                continue
            text = clean(line_text(col).replace("", "•"))
            if not text:
                continue
            grade = 9 + gi
            if text.startswith("•") or text == "OR" or not seq[grade]:
                seq[grade].append(text)
            else:
                seq[grade][-1] = clean(seq[grade][-1] + " " + text)
    out = {}
    for g, v in seq.items():
        items = []
        for s in v:
            s = re.sub(r"\s*GC\* H\}.*$", "", s.replace("•", "")).strip()
            if s and s not in ("COURSE", "CREDIT"):
                items.append(s)
        out[str(g)] = items
    return out


def parse_dept_intro(doc, first, last):
    """Intro text before the first pathway chart / course table."""
    parts = []
    for printed in range(first, min(last, first + 1) + 1):
        anchors = find_anchors(page_words(doc, printed))
        first_anchor_y = anchors[0]["y"] if anchors else 9999
        for y, ws in lines_of(page_words(doc, printed)):
            t = line_text(ws)
            if is_footer(y, t) or y >= first_anchor_y - 20:
                continue
            if "GRADE-LEVEL" in t or "COURSE TITLE" in t or "COURSE CREDIT" in t:
                return re.sub(r"\s*COURSE CREDIT.*$", "", clean(" ".join(parts)))
            if len(re.findall(r"\b[A-Z]\b", t)) >= 5:
                continue  # spaced section heading
            if t in ("Health Education",):
                continue
            parts.append(t)
        if parts:
            break
    return re.sub(r"\s*COURSE CREDIT.*$", "", clean(" ".join(parts)))


def parse_cte_meta(doc, first, last, qa, name):
    """CTE header block: availability, cluster, grades served, credential,
    program purpose, sequence lines, program status."""
    ls = lines_of(page_words(doc, first))
    texts = [(y, line_text(ws), ws) for y, ws in ls]
    # availability: AVAILABLE AT ... (or "... ONLY" line) until CAREER CLUSTER
    raw_avail, schools = "", []
    for i, (y, t, ws) in enumerate(texts):
        if t.startswith("AVAILABLE AT") or (t.endswith(" ONLY") and "POS IN" not in t
                                           and i < 12):
            parts = [t]
            for y2, t2, ws2 in texts[i + 1:]:
                if "CAREER CLUSTER" in t2:
                    break
                if t2 == t2.upper() and re.search(r"[A-Z]", t2):
                    parts.append(t2)
                else:
                    break
            raw_avail = clean(" ".join(parts))
            break
    if raw_avail:
        schools, unmatched = parse_school_list(raw_avail)
        if unmatched:
            qa.append(f"CTE {name}: unmatched schools {unmatched} raw={raw_avail!r}")
    # cluster / grades / credential columns between header and PROGRAM PURPOSE
    cluster_parts, credential_parts, grades_served = [], [], ""
    in_meta, meta_header_y = False, 0
    for y, t, ws in texts:
        if "CAREER CLUSTER" in t and "GRADES" in t:
            in_meta, meta_header_y = True, y
            continue
        if in_meta and y > meta_header_y + 30:
            break
        if in_meta and ("PROGRAM PURPOSE" in t or "GRADE-LEVEL" in t):
            break
        if in_meta:
            for w in ws:
                if re.fullmatch(r"\d{1,2}-\d{1,2}", w[4]):
                    grades_served = w[4]
                elif w[0] < 255:
                    cluster_parts.append(w[4])
                elif w[0] >= 380:
                    credential_parts.append(w[4])
                elif 255 <= w[0] < 380 and w[4] not in ("Program", "entry", "begins",
                                                        "in", "grade", "11", "10", "9", "12"):
                    credential_parts.append(w[4])
    # program purpose
    purpose, in_purpose = [], False
    for y, t, ws in texts:
        if t.startswith("PROGRAM PURPOSE"):
            in_purpose = True
            continue
        if in_purpose and ("GRADE-LEVEL" in t or "COURSE TITLE" in t or
                           t.startswith("PROGRAM STATUS")):
            break
        if in_purpose and not is_footer(y, t):
            purpose.append(t)
    # sequence + status lines across the intro/status pages (before courses)
    seq_lines, status_lines = [], []
    mode = None
    for printed in range(first, last + 1):
        for y, ws in lines_of(page_words(doc, printed)):
            t = clean(line_text(ws))
            if not t or is_footer(y, t):
                continue
            if "COURSE TITLE" in t:
                mode = None; continue
            if "GRADE-LEVEL COURSE SEQUENCES" in t:
                mode = "seq"; continue
            if t.startswith("PROGRAM STATUS"):
                mode = "status"; continue
            if "INDUSTRY-RECOGNIZED" in t:
                mode = "status"
            if mode == "seq":
                seq_lines.append(t)
            elif mode == "status":
                status_lines.append(t)
    return {
        "availableRaw": raw_avail,
        "schools": schools,
        "careerCluster": re.sub(r" Program$", "", clean(" ".join(cluster_parts))),
        "gradesServed": grades_served,
        "credential": clean(" ".join(credential_parts)),
        "description": clean(" ".join(purpose)),
        "sequenceText": seq_lines,
        "programStatus": status_lines,
    }


ALO_GROUPS = [
    # (category, page, [(title, code)], shared description or None)
    ("English", 68, [("ALO English 9", "ENG2009"), ("ALO English 10", "ENG2010"),
                     ("ALO English 11", "ENG2011"), ("ALO English 12", "ENG2012")], True),
    ("Math", 68, [("ALO Math 9", "MAT2071"), ("ALO Math 10", "MAT2072"),
                  ("ALO Math 11", "MAT2073"), ("ALO Math 12", "MAT2074")], True),
    ("Financial Literacy", 68, [("ALO Consumer Math", "MAT2076")], True),
    ("Science", 68, [("ALO Science 9", "SCI2091"), ("ALO Science 10", "SCI2092"),
                     ("ALO Science 11", "SCI2093"), ("ALO Science 12", "SCI2094"),
                     ("ALO Science 12 Plus", "SCI2095")], True),
    ("Social Studies", 68, [("ALO Social Studies 9", "SOC2009"),
                            ("ALO Social Studies 10", "SOC2010"),
                            ("ALO Social Studies 11", "SOC2011"),
                            ("ALO Social Studies 12", "SOC2012"),
                            ("ALO Social Studies 12 Plus", "SOC2013")], True),
    ("Health/Physical Education", 69, [("ALO HS Physical Education", "HPE2041"),
                                       ("ALO HS Health A", "HPE2063A"),
                                       ("ALO HS Health B", "HPE2063B")], True),
    ("Art", 69, [("ALO Art 9", "ART2025"), ("ALO Art 10", "ART2026"),
                 ("ALO Art 11", "ART2027"), ("ALO Art 12", "ART2028")], True),
    ("Culinary Essentials", 69, [("ALO Culinary Essentials 9", "CHT2020"),
                                 ("ALO Culinary Essentials 10", "CHT2020"),
                                 ("ALO Culinary Essentials 11", "CHT2022"),
                                 ("ALO Culinary Essentials 12", "CHT2023")], True),
]


def parse_alo(doc, qa):
    """ALO tables (pp.68-69): title | code | shared group description.
    Life Skills block uses the standard full-width description layout."""
    courses = []
    # shared descriptions: right-column text (x>=260) per group page region,
    # keyed by the y of the group's first row title
    for category, printed, rows, _shared in ALO_GROUPS:
        words = page_words(doc, printed)
        # find y of first row code
        code_y = {}
        for w in words:
            for _t, code in rows:
                if w[4] == code and w[0] < 280:
                    code_y.setdefault(code, []).append(w[1])
        first_y = min(min(v) for v in code_y.values())
        # description column lines from just above first row until the next
        # category heading (font>=14) below
        heads = [(y, t) for y, t in headings_on_page(doc, printed)]
        end_y = 9999
        for hy, ht in heads:
            if hy > first_y + 5:
                end_y = hy
                break
        desc = []
        for y, ws in lines_of(words):
            if y < first_y - 25 or y >= end_y - 5 or is_footer(y, line_text(ws)):
                continue
            right = [w for w in ws if w[0] >= 260]
            if right:
                desc.append(line_text(right))
        description = re.sub(r"^COURSE DESCRIPTION\s*", "", clean(" ".join(desc)))
        for title, code in rows:
            courses.append({
                "title": title, "code": code,
                "creditPerSemester": "Not specified in the source PDF",
                "courseInfo": "", "prerequisites": "",
                "level": "Not specified in the source PDF", "levelMarker": "",
                "description": description, "page": printed,
                "category": category, "kind": "", "grades": [], "gradeSource": "",
            })
    # Life Skills standard rows on p.69 (anchors x>=205 already standard)
    life = parse_courses(doc, 69, 69, [])
    life = [c for c in life if c["code"] in
            ("EDU2001", "EDU2002", "ITC2026", "NSS2007", "NSS2048", "ENR2037")]
    for c in life:
        c["category"] = "Life Skills"
    courses.extend(life)
    tag_grades_from_title(courses)
    return courses


def eld_seminar_courses():
    """ELD Seminar co-requisite courses named (with codes) in the ELD table's
    co-requisites column, p.23; no separate table row/credit/description."""
    out = []
    for level, code in [("I", "ESL2069A/B"), ("II", "ESL2070A/B"),
                        ("III", "ESL2071A/B")]:
        out.append({
            "title": f"English Language Development Seminar for EMLs {level}",
            "code": code,
            "creditPerSemester": "Not specified in the source PDF",
            "courseInfo": "",
            "prerequisites": "Co-requisite listed with English for EMLs courses (p.23)",
            "level": "Not specified in the source PDF", "levelMarker": "",
            "description": "Named as a co-requisite in the English Language "
                           "Development table on p.23. No separate course "
                           "description or credit is printed in the source PDF.",
            "page": 23, "category": "ELD Seminar (co-requisite)",
            "kind": "", "grades": [], "gradeSource": "",
        })
    return out


AUDIT_CODE_RE = re.compile(
    r"\b[A-Z]{3}\s?\d{4}(?:\s?A\s?/\s?BX|\s?A\s?/\s?B\s?/\s?BX|\s?A\s?/\s?B\s?/\s?X|\s?A\s?/\s?B|"
    r"\s?BX|[A-Z](?:\s?/\s?[A-Z])?)?\b")
MENTIONED_ONLY_NOTES = {
    "HPE2004A": "Mentioned in a course description on p.25 ('Foundations of "
                "Personal Fitness and Sport (HPE 2004A)'); the course table "
                "row is listed as HPE2050 'Found Fitness Sport PE'. No "
                "separate table row for HPE2004A.",
    "HPE2017": "Named only in the Dance pathway chart on p.44 ('Dance "
               "*HPE2017 PE credit'); no course table row in the PDF.",
    "HPE2047A/B": "Intro reference on p.24; table rows are HPE2047A and "
                  "HPE2047B, both extracted.",
}


def completeness_audit(doc, programs):
    """Reconcile every code-like token in the PDF text (pp.16-252) with
    extracted course codes."""
    in_pdf = {}
    for printed in range(16, 253):
        txt = doc[printed + PRINTED_OFFSET - 1].get_text()
        for m in AUDIT_CODE_RE.finditer(txt):
            code = re.sub(r"\s+", "", m.group())
            in_pdf.setdefault(code, []).append(printed)
    extracted = {}
    for p in programs:
        for c in p["courses"]:
            extracted.setdefault(c["code"], []).append(
                {"collection": p["name"], "page": c["page"]})
    missing = []
    for code in sorted(set(in_pdf) - set(extracted)):
        base = re.match(r"^[A-Z]{3}\d{4}", code).group()
        variants = sorted(c for c in extracted if c.startswith(base))
        if code in MENTIONED_ONLY_NOTES:
            explanation = MENTIONED_ONLY_NOTES[code]
        elif variants:
            explanation = ("Suffix variant of extracted code(s) " +
                           ", ".join(variants) +
                           " (reference shorthand in text/prerequisites).")
        else:
            explanation = "UNEXPLAINED — not extracted and no variant found."
        missing.append({"code": code, "pages": sorted(set(in_pdf[code])),
                        "mentions": len(in_pdf[code]),
                        "explanation": explanation})
    return {
        "method": "Regex over PyMuPDF-extracted text of printed pp.16-252 for "
                  "course-code tokens ([A-Z]{3} + 4 digits + optional suffix, "
                  "allowing printed spaces and BX suffixes), reconciled "
                  "against extracted course codes.",
        "uniqueCodesInPdfText": len(in_pdf),
        "uniqueCodesExtracted": len(extracted),
        "codesInPdfNotExtracted": missing,
        "unexplainedMisses": [m["code"] for m in missing
                              if m["explanation"].startswith("UNEXPLAINED")],
        "extractedNotInPdfText": sorted(set(extracted) - set(in_pdf)),
    }


def slugify(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def base_collection(**kw):
    d = {"id": "", "name": "", "section": "", "center": None, "group": "",
         "pages": [0, 0], "availableRaw": "", "schools": [], "regions": [],
         "description": "", "sequence": None, "sequenceNote": "",
         "sequenceText": [], "electives": [], "courses": [],
         "careerCluster": "", "gradesServed": "", "credential": "",
         "programStatus": [], "availabilityNote": ""}
    d.update(kw)
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent.parent))
    args = ap.parse_args()
    doc = pymupdf.open(args.pdf)
    qa = []
    programs = []

    # ---- Centers (pp.210-252) ----
    for i, (center, name, first) in enumerate(PROGRAMS):
        last = (PROGRAMS[i + 1][2] - 1) if i + 1 < len(PROGRAMS) else LAST_PAGE
        raw_avail, schools = parse_available(doc, first)
        if name == "Middle College":
            schools = ["James Hubert Blake", "Northwest", "Northwood", "Rockville",
                       "Watkins Mill", "Charles W. Woodward", "Clarksburg"]
            raw_avail = ("Offered at Blake, Northwest, Northwood, Rockville, Watkins Mill, "
                         "and Woodward high schools (MC2) and Clarksburg High School "
                         "(P-TECH Middle College) — p.252")
        unmatched = [s for s in schools if s.startswith("UNMATCHED")]
        if unmatched:
            qa.append(f"{name}: unmatched schools {unmatched} raw={raw_avail!r}")
        schools = [s for s in schools if not s.startswith("UNMATCHED")]
        courses = parse_courses(doc, first, last, qa) if name != "Middle College" else []
        sequence = SEQUENCE_OVERRIDES.get(name) or parse_sequence(doc, first)
        if sequence:
            sequence = {str(k): v for k, v in sequence.items()}
        tag_grades_from_sequence(courses, sequence,
                                 "Grade sequence grid (source PDF)")
        tag_grades_from_title(courses)
        programs.append(base_collection(
            id=slugify(name), name=name, section="centers", center=center,
            group=center + " Center", pages=[first, last],
            availableRaw=raw_avail, schools=school_objs(schools),
            regions=regions_of(schools),
            description=parse_intro(doc, first, name),
            sequence=sequence, sequenceNote=SEQUENCE_NOTES.get(name, ""),
            electives=parse_electives(doc, first, last), courses=courses))
        print(f"CENTER {center:6} {name:55} pp.{first}-{last} "
              f"schools={len(schools)} courses={len(courses)}")

    # ---- Departmental (pp.16-69) ----
    for name, first, last in DEPARTMENTS:
        if name == "Alternative Learning Outcomes (ALO)":
            courses = parse_alo(doc, qa)
            description = ("Designed for students receiving special education "
                           "services who, with parent consent, are working toward "
                           "Alternate Learning Outcomes (ALO) and a Maryland "
                           "Certificate of Program Completion, these courses "
                           "provide modified instruction scaffolded to each "
                           "student's instructional level and aligned with "
                           "Alternate Academic Achievement Standards (AAAS). "
                           "(p.68)")
            sequence = None
        else:
            courses = parse_courses(doc, first, last, qa, with_categories=True)
            if name == "English Language Development (ELD) Program":
                courses = courses + eld_seminar_courses()
            if name == "Career Connected Learning":
                for c in courses:
                    if not c["kind"]:
                        c["kind"] = "elective"
            description = parse_dept_intro(doc, first, last)
            sequence = parse_pathway(doc, PATHWAY_PAGES[name]) \
                if name in PATHWAY_PAGES else None
            tag_grades_from_sequence(
                courses, sequence,
                f"Grade-level pathway chart, p.{PATHWAY_PAGES[name]} (source PDF)"
                if name in PATHWAY_PAGES else "")
            tag_grades_from_title(courses)
        programs.append(base_collection(
            id="dept-" + slugify(name), name=name, section="departmental",
            group="Departmental Course Offerings", pages=[first, last],
            description=description, sequence=sequence, courses=courses,
            availabilityNote="Availability by school/region: not specified in "
                             "the source PDF for departmental courses — check "
                             "with your school."))
        print(f"DEPT   {name:55} pp.{first}-{last} courses={len(courses)} "
              f"intro={len(description)} seq={'yes' if sequence else 'no'}")

    # ---- CTE Programs of Study (pp.70-209) ----
    for i, (name, first) in enumerate(CTE_PROGRAMS):
        last = (CTE_PROGRAMS[i + 1][1] - 1) if i + 1 < len(CTE_PROGRAMS) \
            else CTE_LAST_PAGE
        meta = parse_cte_meta(doc, first, last, qa, name)
        courses = parse_courses(doc, first, last, qa)
        tag_grades_from_title(courses)
        schools = meta.pop("schools")
        programs.append(base_collection(
            id="cte-" + slugify(name), name=name, section="cte",
            group="CTE Programs of Study", pages=[first, last],
            schools=school_objs(schools), regions=regions_of(schools),
            courses=courses, **meta))
        print(f"CTE    {name:55} pp.{first}-{last} schools={len(schools)} "
              f"courses={len(courses)} grades={meta['gradesServed'] or '?'} "
              f"cluster={meta['careerCluster'][:30]!r}")

    audit = completeness_audit(doc, programs)
    sections = {}
    for sec in ("departmental", "cte", "centers"):
        ps = [p for p in programs if p["section"] == sec]
        sections[sec] = {
            "collections": len(ps),
            "courseListings": sum(len(p["courses"]) for p in ps),
            "uniqueCodes": len({c["code"] for p in ps for c in p["courses"]}),
        }
    grade_tagged = sum(1 for p in programs for c in p["courses"] if c["grades"])
    total_listings = sum(len(p["courses"]) for p in programs)
    data = {
        "source": {
            "title": "MCPS High School Program of Study 2027–2028",
            "file": "hs-pos-v.21.pdf",
            "url": "https://www.montgomeryschoolsmd.org/siteassets/district/curriculum/programs-of-study/hs-pos-v.21.pdf",
            "scopePages": "Printed pages 16–252: Departmental Course Offerings "
                          "(pp.16–69), CTE Programs of Study (pp.70–209), and "
                          "The Centers of Montgomery County (pp.210–252), with "
                          "regional listings and application text from pp.8–10.",
        },
        "regions": [{"name": r, "schools": ss} for r, ss in REGIONS],
        "centers": [{"id": c, "name": c + " Center", "expansion": e} for c, e in CENTERS],
        "sections": [
            {"id": "centers", "name": "Centers (Regional Programs)",
             "pages": "pp.210–252"},
            {"id": "departmental", "name": "Departmental Course Offerings",
             "pages": "pp.16–69"},
            {"id": "cte", "name": "CTE Programs of Study", "pages": "pp.70–209"},
        ],
        "overview": {
            "centersIntro": "In addition to the highly engaging and rigorous cornerstone "
                "offerings at a student's local high school, MCPS offers programs in five "
                "centers in each of six regions. (p.210)",
            "application": "Students apply to the center programs as part of the eighth "
                "grade high school possibility process. Students may apply to center "
                "programs within their home region. (p.210) MCPS also states that various "
                "programs are offered through an application process via the High School "
                "Possibility Process in the fall of Grade 8 for the four-year programs "
                "during high school. (p.8)",
            "middleCollegeNote": "In addition to the five centers, MCPS offers dual "
                "enrollment options through Middle College (MC2). (pp.8, 252)",
            "departmentalIntro": "Departmental Course Offerings (pp.16–69) list the "
                "courses in each subject area, including electives. The source PDF "
                "does not specify which schools or regions offer each departmental "
                "course — check with your school. Grade-level pathway charts are "
                "printed for English (p.18), Mathematics (p.27), Science (p.32), "
                "and Social Studies (p.37).",
            "cteIntro": "Career and Technical Education (CTE) Programs of Study (POS) "
                "are designed to prepare high school students for the 21st century "
                "global economy and its rapidly changing workforce needs. Many POS "
                "provide opportunities for students to earn industry recognized "
                "credentials, college credit, and/or career-connected learning "
                "experiences through internships or apprenticeships. These "
                "state-approved programs satisfy the elective option graduation "
                "requirement. (p.70) Some CTE POS are offered through a regional "
                "model at Edison, Seneca Valley, or Gaithersburg high schools with "
                "limited seats for students from designated regions, by application; "
                "students in grades 9–11 may apply for programs applicable to their "
                "current grade level. (p.8) Each CTE program page in this guide "
                "lists the schools where the PDF says it is available.",
        },
        "programs": programs,
    }
    out = Path(args.out)
    (out / "data.json").write_text(json.dumps(data, indent=1, ensure_ascii=False))
    (out / "data.js").write_text(
        "// Generated by tools/extract.py from hs-pos-v.21.pdf — do not edit by hand.\n"
        "window.MCPS_DATA = " + json.dumps(data, ensure_ascii=False) + ";\n")
    (out / "tools" / "qa-report.json").write_text(json.dumps(
        {"flags": qa,
         "collections": len(programs),
         "courseListings": total_listings,
         "uniqueCodesExtracted": audit["uniqueCodesExtracted"],
         "bySection": sections,
         "gradeTaggedListings": grade_tagged,
         "gradeUnspecifiedListings": total_listings - grade_tagged,
         "completenessAudit": audit},
        indent=1, ensure_ascii=False))
    print("\nSections:", json.dumps(sections))
    print(f"Total listings {total_listings}, grade-tagged {grade_tagged}")
    print(f"Audit: {audit['uniqueCodesInPdfText']} codes in PDF text, "
          f"{audit['uniqueCodesExtracted']} extracted, "
          f"{len(audit['codesInPdfNotExtracted'])} not extracted, "
          f"unexplained {audit['unexplainedMisses']}")
    for m in audit["codesInPdfNotExtracted"]:
        print(" -", m["code"], m["pages"], m["explanation"][:110])
    print("\nQA flags:", len(qa))
    for q in qa:
        print(" -", q)


if __name__ == "__main__":
    main()
