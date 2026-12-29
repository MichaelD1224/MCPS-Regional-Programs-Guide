# MCPS Regional Programs Guide

An unofficial, interactive guide to **every course** in the MCPS High School
Program of Study 2027–2028: the regional **Center programs** (where each is
offered, grade 9–12 sequences), all **Departmental Course Offerings** including
electives (Mathematics, English, Science, World Languages, Visual & Performing
Arts, …), and all **CTE Programs of Study** — each course with description,
code, credit, course-info tags, prerequisites, and level.

> **Disclaimer:** This is **not an official MCPS website**. It is an unofficial
> guide built solely from the MCPS High School Program of Study 2027–2028
> ([hs-pos-v.21.pdf](https://www.montgomeryschoolsmd.org/siteassets/district/curriculum/programs-of-study/hs-pos-v.21.pdf)).
> Please double-check important information with MCPS / your school counselor.

## Source and scope

- **Sole source:** MCPS High School Program of Study 2027–2028 (`hs-pos-v.21.pdf`).
  No outside information was used; where the PDF is silent (for example, which
  schools offer a given departmental course, or a course's grade level), the
  site says so instead of guessing.
- **Scope:** printed pages 16–252, i.e. every course table in the document:
  - **Departmental Course Offerings** (pp.16–69) — 12 subject collections,
    457 course listings / 451 distinct course codes. Includes electives
    subsections (tagged where the PDF headings say so), the ELD program
    (including the ELD Seminar co-requisite courses named on p.23), and
    Alternative Learning Outcomes (ALO, pp.68–69).
  - **CTE Programs of Study** (pp.70–209) — 37 programs, 581 listings /
    490 distinct codes, each with the schools where the PDF says it is
    available, career cluster, grades served, credential, program purpose,
    printed sequence/prerequisite text, and concentrator/completer status.
  - **The Centers of Montgomery County** (pp.210–252) — 27 programs
    (ARTS, GLOBE, LEAD, MED, STEM + MC2 Middle College), 195 listings /
    162 distinct codes, with region + host school and grade sequences.
  - Plus the regional listings/application text on pp.8–10 and the
    six-region / high-school table on p.210 (used to map host schools to
    regions; Thomas Edison High School of Technology is not in that table,
    so its region is shown as not specified).
- **Total: 1,233 course listings covering 1,009 distinct course codes.**
  A course used by several programs appears in each, so listings exceed
  distinct codes. Every program/collection and course shows its source page.
- **Grade levels** are tagged only where the PDF states them: Center sequence
  grids, departmental grade-level pathway charts (English p.18, Mathematics
  p.27, Science p.32, Social Studies p.37), or the course title (e.g.
  English 9). 190 of 1,233 listings are grade-tagged; the rest display
  "Grade level not specified in the source PDF", and the grade filter has an
  explicit "include courses with no grade specified" toggle (on by default)
  so courses are never silently hidden. CTE programs show the PDF's
  "grades served" at program level.

## Completeness audit

`tools/extract.py` independently scans the extracted PDF text of printed
pp.16–252 for course-code tokens (`[A-Z]{3}` + 4 digits + optional suffix,
allowing printed spaces such as `ITC 2005A/B` and BX suffixes) and reconciles
them against the extracted course codes in `tools/qa-report.json`:

- 1,012 distinct code-like tokens appear in the PDF text; **1,009 are
  extracted** as course listings.
- The 3 not extracted are explained in the QA report and are not course-table
  rows: `HPE2004A` (mentioned in a p.25 description; the table row is
  `HPE2050`), `HPE2017` (named only in the p.44 Dance pathway chart), and
  `HPE2047A/B` (p.24 intro reference; rows `HPE2047A`/`HPE2047B` are
  extracted). **Unexplained misses: 0.**
- Split/spaced codes (`ITC 2005A/B`, `SCI2045 A/B`, `ART2010 A /B`,
  `SOC2004A/B/X`, …) and the differently laid-out ALO tables are handled by
  dedicated parsing; descriptions that continue across page breaks are
  followed.

## How the data was extracted

`tools/extract.py` parses the PDF with PyMuPDF word coordinates:

- Course tables by fixed columns (title / code / credit per semester /
  course info / prerequisites / GC-H-AL level marker) plus the full-width
  description paragraph under each row, across page breaks.
  Hyphenation/line-break artifacts are cleaned; meaning is not rewritten.
- Center program headers, "AVAILABLE AT …" lines, descriptions, grade 9–12
  sequence grids (two non-standard grids — Critical Languages p.223 and IB
  p.226 — are transcribed in the script with the PDF's wording), and
  elective-offerings lists.
- Departmental subsection headings (e.g. "Electives", "IB Courses", Dance /
  General Music / Visual Art, World Languages levels) as course categories,
  intro text, and the four grade-level pathway charts.
- CTE header blocks (availability, career cluster, grades served,
  credential), program purpose, sequence and program-status text.

It writes `data.json`, `data.js` (embedded so the site works from `file://`),
and `tools/qa-report.json` (counts by section, grade-tagging coverage, the
completeness audit, and any parse flags).

### Updating when a new Program of Study PDF releases

```bash
pip install pymupdf
python3 tools/extract.py --pdf /path/to/new-hs-pos.pdf
```

Then check `tools/qa-report.json` (especially `unexplainedMisses`), spot-check
a few programs/courses against the new PDF, and update the `PROGRAMS`,
`DEPARTMENTS`, and `CTE_PROGRAMS` page lists in `tools/extract.py` if programs
or pagination changed. Commit the regenerated `data.js` / `data.json`.

## Files

| File | What it is |
|---|---|
| `index.html` | The whole site (vanilla HTML/CSS/JS, no build step) |
| `data.js` | Generated catalog the page loads |
| `data.json` | Same catalog as JSON |
| `tools/extract.py` | Reproducible extraction pipeline + completeness audit |
| `tools/qa-report.json` | Counts, grade coverage, audit reconciliation, QA flags |
| `README.md` | This file |

## Publishing on GitHub Pages

1. Push these files to the repository root.
2. On GitHub: **Settings → Pages → Build and deployment → Deploy from a branch**,
   branch `main`, folder `/ (root)`, then **Save**.
3. The site appears at `https://<username>.github.io/<repo>/` within a minute or two.

No build step, database, or login is involved; all data is static and embedded
in `data.js`, so the page also works opened directly from disk.
