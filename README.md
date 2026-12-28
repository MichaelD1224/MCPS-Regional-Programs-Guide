# MCPS Regional Programs Guide

An unofficial, interactive guide to MCPS regional **Center programs** — what each
program is, where it is offered (region + host school), its grade 9–12 course
sequence, and every course in its course table with description, code, credit,
course-info tags, prerequisites, and level.

> **Disclaimer:** This is **not an official MCPS website**. It is an unofficial
> guide built solely from the MCPS High School Program of Study 2027–2028
> ([hs-pos-v.21.pdf](https://www.montgomeryschoolsmd.org/siteassets/district/curriculum/programs-of-study/hs-pos-v.21.pdf)).
> Please double-check important information with MCPS / your school counselor.

## Source and scope

- **Sole source:** MCPS High School Program of Study 2027–2028 (`hs-pos-v.21.pdf`).
  No outside information was used; where the PDF is silent, the site says so.
- **Scope:** printed pages 210–252, *The Centers of Montgomery County*
  (ARTS, GLOBE, LEAD, MED, STEM centers + the MC2 Middle College center),
  the six-region / high-school table on p.210, and the regional program
  listings and application text on printed pages 8–10.
- Host schools are mapped to regions using the p.210 table. Every program and
  course shows its source page number.

## How the data was extracted

`tools/extract.py` parses the PDF with PyMuPDF word coordinates:

- Program headers, "AVAILABLE AT …" lines, and description paragraphs.
- Grade 9–12 sequence grids (four fixed columns; two non-standard grids —
  Critical Languages p.223 and IB p.226 — are transcribed in the script with
  the PDF's wording).
- Course tables by fixed columns (title / code / credit per semester /
  course info / prerequisites / GC-H-AL level marker) plus the full-width
  description paragraph under each row. Hyphenation/line-break artifacts are
  cleaned; meaning is not rewritten.
- Elective-offerings lists printed in program sections.

It writes `data.json`, `data.js` (embedded so the site works from `file://`),
and `tools/qa-report.json` (counts + any parse flags).

### Updating when a new Program of Study PDF releases

```bash
pip install pymupdf
python3 tools/extract.py --pdf /path/to/new-hs-pos.pdf
```

Then check `tools/qa-report.json`, spot-check a few programs against the new
PDF, and update the `PROGRAMS` page list in `tools/extract.py` if programs or
pagination changed. Commit the regenerated `data.js` / `data.json`.

## Files

| File | What it is |
|---|---|
| `index.html` | The whole site (vanilla HTML/CSS/JS, no build step) |
| `data.js` | Generated catalog the page loads |
| `data.json` | Same catalog as JSON |
| `tools/extract.py` | Reproducible extraction pipeline |
| `tools/qa-report.json` | Extraction counts and QA flags |
| `README.md` | This file |

## Publishing on GitHub Pages

1. Push these files to the repository root.
2. On GitHub: **Settings → Pages → Build and deployment → Deploy from a branch**,
   branch `main`, folder `/ (root)`, then **Save**.
3. The site appears at `https://<username>.github.io/<repo>/` within a minute or two.

No build step, database, or login is involved; all data is static and embedded
in `data.js`, so the page also works opened directly from disk.
