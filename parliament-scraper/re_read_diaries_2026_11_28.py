#!/usr/bin/env python3
"""Day-first re-read of nine ministerial diary releases (2026-11-28).

Consumer put estate-diaries-day-month@2026-11-29: entries were served with
day and month exchanged, and entries after the 12th were missing in six
releases. Ground truth = the retained PDFs. This script:

1. parses every entry out of the PDF's table (column geometry from the page
   header words, wrapped cells rejoined),
2. resolves each entry's TRUE date: the PDF's date column is rendered in
   BOTH slot orders (row-dependent), so both readings are computed and the
   release's named month decides (flags rows where neither reading lands in
   the release month),
3. computes the date the upstream reader would have served (strict
   first-slot-is-day reading — verified against every served row),
4. matches served rows to PDF entries (expected-served-date + normalised
   time + normalised meeting; ordered fallback tiers), and emits:
   - corrections.jsonl: full served rows with corrected `date`, carrying
     `_correction: true` (loader contract: later row is the newer truth),
   - additions.jsonl: entries the PDF holds that were never served,
   - report.json: per-release numbers for the reply pack.

`--apply` appends both streams to data/diaries_records.jsonl after the
assertions pass. Nothing is deleted; the record file stays append-only.
"""
import argparse
import collections
import hashlib
import json
import os
import re
import sys
import time

BASE = "/opt/data/parliament-scraper"
DATA = os.path.join(BASE, "data")
DIARIES = os.path.join(DATA, "diaries_records.jsonl")
PDFDIR = os.path.join(DATA, "diary_pdfs")

MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july",
     "august", "september", "october", "november", "december"], 1)}

DATE_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")
TIME_RE = re.compile(r"\d{1,2}:\d{2}")

# release = (source_url suffix match, pdf file name) — month/year derived
# from the PDF file name words (no scheme-ful literals anywhere).
RELEASES = [
    ("/2026-01/September%202025.pdf", "September_2025.pdf"),
    ("/2026-01/October%202025.pdf", "October_2025.pdf"),
    ("/2025-03/Proactive%20Diary%20Release%20January%202025.pdf",
     "Proactive_Diary_Release_January_2025.pdf"),
    ("/2024-03/Proactive%20Diary%20Release%20Hon%20Tama%20Potaka%20February%202024.pdf",
     "Proactive_Diary_Release_Hon_Tama_Potaka_February_2024.pdf"),
    ("/2024-11/Hon%20Karen%20Chhour%20Diary%20Summary%20October%202024.pdf",
     "Hon_Karen_Chhour_Diary_Summary_October_2024.pdf"),
    ("/2025-11/Hon%20Nicola%20Grigg%20Proactive%20Diary%20-%20October%202025.pdf",
     "Hon_Nicola_Grigg_Proactive_Diary_-_October_2025.pdf"),
    ("/2023-05/Hon%20Nanaia%20Mahuta%20Proactive%20Diary%20March%202023.pdf",
     "Hon_Nanaia_Mahuta_Proactive_Diary_March_2023.pdf"),
    ("/2023-05/Hon.%20Dr%20Megan%20Woods%20-%20Ministerial%20Diary%20April%202023.pdf",
     "Hon._Dr_Megan_Woods_-_Ministerial_Diary_April_2023.pdf"),
    ("/2023-05/Minister%20Prime%20April%202023%20Diary_0.pdf",
     "Minister_Prime_April_2023_Diary_0.pdf"),
]


def release_month_year(fname):
    stem = os.path.splitext(fname)[0].replace("_", " ").lower()
    month = next((n for w in stem.split() for n in [MONTHS.get(w)] if n), None)
    year = next((int(w) for w in stem.split() if re.fullmatch(r"\d{4}", w)), None)
    return month, year


def norm(s):
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


def mnorm(s):
    """matching normalisation: case/space/punctuation-insensitive"""
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())


def parse_pdf(path):
    """Return entries: date_token, time, meeting, location, with, portfolio.
    Row segmentation: a row starts at a Date-column word matching the date
    pattern; columns partition by x against the header word positions found
    on ANY page of the document (continuation pages carry no header)."""
    import pymupdf
    doc = pymupdf.open(path)
    pages = [p.get_text("words") for p in doc]
    # canonical column indices for the diary table vocab
    CANON = {"date": 0, "schedule": 1, "time": 1, "meeting": 2,
             "location": 3, "with": 4, "attendees": 4, "portfolio": 5}
    bounds = {}                       # canonical index -> x start
    for words in pages:
        bands = collections.defaultdict(list)
        for w in words:
            k = w[4].strip().lower().rstrip(":")
            if k in CANON:
                bands[round(w[1], 0)].append((w[0], CANON[k]))
        for y in sorted(bands):
            got = bands[y]
            canons = {c for _, c in got}
            # the real header row carries the Date column word — a title
            # line can collect 3+ other vocab words (measured on the
            # October 2025 release) and must not be taken for the header
            if 0 in canons and len(canons) >= 3:
                for x, c in sorted(got):
                    bounds.setdefault(c, x)
                break
        if len(bounds) >= 5:
            break
    date_x = bounds.get(0, 63.0)
    # ascending x with the canonical column index — bounds.items() is
    # (canon, x) and must NOT be sorted as-is (measured: every word landed
    # in one float key and all cells came back empty)
    starts = sorted((x, c) for c, x in bounds.items())

    def col_of(x):
        c = starts[0][1] if starts else 0
        for sx, sc in starts:
            if x >= sx - 2:
                c = sc
        return c

    entries = []
    for words in pages:
        # footer cut: the running footer is two bands at the page foot —
        # the `Page N of M` line and (usually) the title/date-range line
        # just above it. Measured identical across all four templates; the
        # line above is only cut when it carries a year (a real date-range
        # footer), so a last-row wrap can never be eaten.
        bands = collections.defaultdict(list)
        for w in words:
            bands[round(w[1], 0)].append(w)
        drop = set()
        for y in sorted(bands):
            if re.search(r"\bpage\s+\d+\s+of\s+\d+\s*$",
                         " ".join(w[4] for w in bands[y]), re.I):
                drop.add(y)
                above = [b for b in bands if b < y]
                if above and re.search(r"\b(19|20)\d{2}\b",
                                       " ".join(w[4] for w in bands[max(above)])):
                    drop.add(max(above))
        if drop:
            words = [w for w in words if round(w[1], 0) not in drop]
        rows = []
        cur = None
        for w in sorted(words, key=lambda w: (round(w[1], 1), w[0])):
            x0, y0, txt = w[0], w[1], w[4]
            if abs(x0 - date_x) < 12 and DATE_RE.match(txt) and (
                    not cur or y0 > cur["y"] + 0.1):
                if cur:
                    rows.append(cur)
                cur = {"y": y0, "date": txt,
                       "cols": collections.defaultdict(list)}
                continue
            if cur is not None:
                cur["cols"][col_of(x0)].append((y0, x0, txt))
        if cur:
            rows.append(cur)
        for r in rows:
            def cell(i):
                return " ".join(t for _, _, t in
                                sorted(r["cols"].get(i, []))).strip()
            e = {"date_token": r["date"], "time": cell(1), "meeting": cell(2),
                 "location": cell(3), "with": cell(4), "portfolio": cell(5),
                 "ncols": len(starts)}
            entries.append(e)
    return entries


def true_date(tok, month, year):
    """Both readings; the release's named month decides. Returns (iso, how)."""
    a, b, y = (int(v) for v in tok.split("/"))
    cand = {}
    if a <= 12:
        cand["M/D"] = (y, a, b)      # first slot = month
    if b <= 12:
        cand["D/M"] = (y, b, a)      # second slot = month
    if not cand:
        return None, "both slots invalid"
    inm = {k: v for k, v in cand.items() if v[1] == month and v[0] == year}
    if len(inm) == 1:
        (how, (yy, mm, dd)), = inm.items()
        return f"{yy:04d}-{mm:02d}-{dd:02d}", how
    if len(inm) == 2:                # both readings land in-month -> equal
        (yy, mm, dd) = next(iter(inm.values()))
        return f"{yy:04d}-{mm:02d}-{dd:02d}", "both"
    if len(cand) == 1:
        (how, (yy, mm, dd)), = cand.items()
        return f"{yy:04d}-{mm:02d}-{dd:02d}", how + "-out-of-month"
    return None, "ambiguous out-of-month"


def upstream_served_date(tok):
    """The strict D/M reading the upstream reader applied (verified against
    every served row: first slot = day). None = the entry was dropped."""
    a, b, y = (int(v) for v in tok.split("/"))
    if b <= 12 and a <= 31:
        return f"{y:04d}-{b:02d}-{a:02d}"
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    rows = [json.loads(l) for l in open(DIARIES)]
    by_url = collections.defaultdict(list)
    for r in rows:
        by_url[r.get("source_url", "")].append(r)

    corrections, additions, report = [], [], {}
    total_swapped = 0
    for suf, fname in RELEASES:
        month, year = release_month_year(fname)
        assert month and year, fname
        url = next((u for u in by_url if u.endswith(suf)), None)
        assert url, f"no served rows for {fname}"
        served = by_url[url]
        entries = parse_pdf(os.path.join(PDFDIR, fname))

        # resolve + expected served date per entry
        resolved = []
        for e in entries:
            iso, how = true_date(e["date_token"], month, year)
            resolved.append({**e, "true_date": iso, "how": how,
                             "upstream": upstream_served_date(e["date_token"])})

        # match served rows -> entries (expected-served-date + time + meeting)
        def key_served(r):
            return (r.get("date"), mnorm(r.get("time")), mnorm(r.get("meeting")))
        def key_entry(e):
            return (e["upstream"], mnorm(e["time"]), mnorm(e["meeting"]))
        pool = collections.defaultdict(list)
        for i, e in enumerate(resolved):
            pool[key_entry(e)].append(i)
        used = set()
        unmatched_served = []
        order_entries = [i for i in range(len(resolved))]
        tier_hits = collections.Counter()
        for r in served:
            ks = key_served(r)
            hit = None
            tier = 1
            for cand in pool.get(ks, []):
                if cand not in used:
                    hit = cand
                    break
            if hit is None:   # tier 2: date + time, any meeting text
                tier = 2
                for i in order_entries:
                    if i in used:
                        continue
                    if (resolved[i]["upstream"] == r.get("date")
                            and mnorm(resolved[i]["time"]) == mnorm(r.get("time"))):
                        hit = i
                        break
            if hit is None:   # tier 3: date only, content-ranked in pool
                tier = 3
                best, best_score = None, -1
                for i in order_entries:
                    if i in used or resolved[i]["upstream"] != r.get("date"):
                        continue
                    a, b = mnorm(resolved[i]["meeting"]), mnorm(r.get("meeting"))
                    score = 2 * (a == b) + (a[:20] == b[:20]) + (
                        mnorm(resolved[i]["time"]) == mnorm(r.get("time")))
                    if score > best_score:
                        best, best_score = i, score
                hit = best
            if hit is None:
                unmatched_served.append(r.get("rowid"))
                continue
            used.add(hit)
            tier_hits[tier] += 1
            e = resolved[hit]
            if e["true_date"] and e["true_date"] != r.get("date"):
                corrections.append({
                    "row": dict(r),
                    "true_date": e["true_date"],
                    "was_served": r.get("date"),
                    "how": e["how"],
                })
        unmatched_entries = [resolved[i] for i in range(len(resolved))
                             if i not in used]
        # additions: entries never served (rowid minted stably from content)
        for e in unmatched_entries:
            base = served[0]
            m = hashlib.sha1(
                (url + "|" + e["date_token"] + "|" + e["time"] + "|"
                 + e["meeting"]).encode()).hexdigest()[:12]
            row = {
                "rowid": "pd-" + m,
                "minister": base.get("minister"),
                "date": e["true_date"],
                "year": str(year),
                "time": e["time"],
                "meeting": e["meeting"],
                "location": e["location"],
                "attendees": e["with"],
                "portfolio": e["portfolio"],
                "source_url": url,
                "_collected": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "path": base.get("path"),
                "sha256": base.get("sha256"),
                "pdf_fetched_at": base.get("pdf_fetched_at"),
            }
            additions.append(row)
        swapped = sum(1 for c in corrections
                      if c["row"].get("source_url") == url)
        total_swapped += swapped
        import pymupdf as _pm
        _txt = "\n".join(p.get_text()
                         for p in _pm.open(os.path.join(PDFDIR, fname)))
        tokens = re.findall(r"\b\d{1,2}/\d{1,2}/\d{4}\b", _txt)
        report[fname] = {
            "release_month": f"{year:04d}-{month:02d}",
            "date_tokens_in_text": len(tokens),
            "pdf_entries": len(entries),
            "served_rows": len(served),
            "matched": len(used),
            "swapped_dates": swapped,
            "unserved_entries": len(unmatched_entries),
            "unmatched_served_rows": unmatched_served,
            "tier_hits": dict(tier_hits),
            "how_counts": dict(collections.Counter(e["how"] for e in resolved)),
            "flags": [e["date_token"] for e in resolved if e["how"].endswith("month")]
                      or [e["how"] for e in resolved if e["true_date"] is None],
        }

    print(json.dumps(report, indent=1))
    print(f"TOTAL swapped-date corrections: {total_swapped}")
    print(f"TOTAL additions (never served): {len(additions)}")
    ok = all(not v["unmatched_served_rows"] for v in report.values())
    print("all served rows matched to a PDF entry:", ok)
    if not ok:
        print("NOT APPLYING — unmatched served rows present")
        sys.exit(1)

    os.makedirs("/opt/data/querynz-estate/outbox-bodies", exist_ok=True)
    with open("/opt/data/parliament-scraper/data/diaries-corrections-2026-11-28.jsonl", "w") as f:
        for c in corrections:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    with open("/opt/data/parliament-scraper/data/diaries-additions-2026-11-28.jsonl", "w") as f:
        for a in additions:
            f.write(json.dumps(a, ensure_ascii=False) + "\n")
    with open("/opt/data/parliament-scraper/data/diaries-reread-report-2026-11-28.json", "w") as f:
        json.dump({"report": report, "swapped": total_swapped,
                   "additions": len(additions)}, f, indent=1)

    if args.apply:
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        with open(DIARIES, "a") as f:
            for c in corrections:
                r = dict(c["row"])
                r["date"] = c["true_date"]
                r["year"] = c["true_date"][:4]
                r["_correction"] = True
                r["_collected"] = now
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            for a in additions:
                f.write(json.dumps(a, ensure_ascii=False) + "\n")
        print(f"APPLIED: {len(corrections)} corrections + "
              f"{len(additions)} additions appended to diaries_records.jsonl")
    else:
        print("dry run — pass --apply to append")


if __name__ == "__main__":
    main()
