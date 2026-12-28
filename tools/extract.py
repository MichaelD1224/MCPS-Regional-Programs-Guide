#!/usr/bin/env python3
"""Extract MCPS Regional (Centers) program + course data from hs-pos-v21.pdf.

SOLE SOURCE: MCPS High School Program of Study 2027-2028 (hs-pos-v.21.pdf).
Scope: printed pages 210-252 (The Centers of Montgomery County) plus the
regional listings / application text on printed pages 8-10.

Method: PyMuPDF word coordinates. Course tables have fixed columns
(title | code | credit | info | prerequisites | level marker) and a
full-width description paragraph under each row. The grade 9-12 sequence
grids are four fixed columns with bullet items.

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


def parse_courses(doc, first, last, qa):
    courses = []
    for printed in range(first, last + 1):
        words = page_words(doc, printed)
        anchors = [w for w in words
                   if CODE_RE.match(w[4]) and 205 < w[0] < 280]
        anchors.sort(key=lambda w: w[1])
        ls = lines_of(words)
        for ai, aw in enumerate(anchors):
            ay = aw[1]
            next_y = anchors[ai + 1][1] if ai + 1 < len(anchors) else 740
            title_parts, prereq_parts, desc_parts = [], [], []
            credit, info, marker = "", "", ""
            for y, ws in ls:
                if y < ay - 18 or y >= next_y - 14 and y > ay + 20:
                    if y >= next_y - 14 and y > ay + 20:
                        continue
                    if y < ay - 18:
                        continue
                t = line_text(ws)
                if "COURSE TITLE" in t or "PER SEMESTER" in t or is_footer(y, t):
                    continue
                left = [w for w in ws if w[0] < 212]
                right = [w for w in ws if 400 <= w[0] < 520]
                if ay - 13 <= y <= ay + 11:
                    if left:
                        title_parts.append(line_text(left))
                    if right:
                        prereq_parts.append(line_text(right))
                    for w in ws:
                        if 270 <= w[0] < 330 and abs(y - ay) <= 3:
                            credit = w[4]
                        if 330 <= w[0] < 400 and abs(y - ay) <= 3:
                            info = (info + " " + w[4]).strip()
                        if w[0] >= 520 and w[4] in LEVELS and ay - 9 <= y <= ay + 3:
                            marker = w[4]
                elif ay + 11 < y < next_y - 13:
                    if left and left[0][0] < 80:
                        desc_parts.append(t)
                    elif right and not left:
                        prereq_parts.append(line_text(right))
            course = {
                "title": clean(" ".join(title_parts)),
                "code": aw[4],
                "creditPerSemester": credit or "Not specified in the source PDF",
                "courseInfo": clean(info),
                "prerequisites": clean(" ".join(prereq_parts)),
                "level": LEVELS.get(marker, "Not specified in the source PDF"),
                "levelMarker": marker,
                "description": clean(" ".join(desc_parts)),
                "page": printed,
            }
            if not course["title"] or not course["description"]:
                qa.append(f"p.{printed} {course['code']}: title={course['title']!r} "
                          f"desc_len={len(course['description'])}")
            courses.append(course)
    return courses


def slugify(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent.parent))
    args = ap.parse_args()
    doc = pymupdf.open(args.pdf)
    qa = []
    programs = []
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
        programs.append({
            "id": slugify(name),
            "name": name,
            "center": center,
            "pages": [first, last],
            "availableRaw": raw_avail,
            "schools": [{"name": s, "region": SCHOOL_REGION.get(s, "Not specified in the source PDF")}
                        for s in schools],
            "regions": sorted({SCHOOL_REGION[s] for s in schools if s in SCHOOL_REGION},
                              key=lambda r: [x[0] for x in REGIONS].index(r)),
            "description": parse_intro(doc, first, name),
            "sequence": SEQUENCE_OVERRIDES.get(name) or parse_sequence(doc, first),
            "sequenceNote": SEQUENCE_NOTES.get(name, ""),
            "electives": parse_electives(doc, first, last),
            "courses": courses,
        })
        print(f"{center:6} {name:60} pp.{first}-{last} schools={len(schools)} "
              f"courses={len(courses)} seq={'yes' if programs[-1]['sequence'] else 'NO'} "
              f"desc={len(programs[-1]['description'])}")
    data = {
        "source": {
            "title": "MCPS High School Program of Study 2027–2028",
            "file": "hs-pos-v.21.pdf",
            "url": "https://www.montgomeryschoolsmd.org/siteassets/district/curriculum/programs-of-study/hs-pos-v.21.pdf",
            "scopePages": "Printed pages 210–252 (The Centers of Montgomery County), "
                          "with regional listings and application text from printed pages 8–10.",
        },
        "regions": [{"name": r, "schools": ss} for r, ss in REGIONS],
        "centers": [{"id": c, "name": c + " Center", "expansion": e} for c, e in CENTERS],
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
         "programs": len(programs),
         "coursesTotal": sum(len(p["courses"]) for p in programs),
         "perCenter": {c: {"programs": sum(1 for p in programs if p["center"] == c),
                           "courses": sum(len(p["courses"]) for p in programs if p["center"] == c)}
                       for c, _ in CENTERS}},
        indent=1, ensure_ascii=False))
    print("\nQA flags:", len(qa))
    for q in qa:
        print(" -", q)


if __name__ == "__main__":
    main()
