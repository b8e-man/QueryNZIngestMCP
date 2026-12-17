#!/usr/bin/env python3
"""One local pass over every landed gazette issue PDF (no network).

Per issue: page count, per-page printed page number (running headers),
per-page notice ids of the form <year>-<code><n> where the year matches
the issue's year (2014+ PDFs print these; earlier years print none -
measured on samples 2026-12-15, confirmed across every issue here).

Output: runtime/gazette_issue_scan.jsonl, one row per issue:
  {url, url_id, issue_no, no_in_year, year, date, sha256, pages,
   page_nos: [int per page or null], ids: [[code, n, page_idx], ...]}
Resume-safe: skips issues already in the output (keyed by url+sha256).
"""
import json
import logging
import os
import re
import sys
import tempfile
import warnings

logging.getLogger("pypdf").setLevel(logging.CRITICAL)
warnings.filterwarnings("ignore")
import pypdf  # noqa: E402

RUNTIME = "/opt/data/querynz-estate/runtime"
QUEUE = os.path.join(RUNTIME, "gazette_issues_queue.jsonl")
OUT = os.path.join(RUNTIME, "gazette_issue_scan.jsonl")
MANIFEST = "/opt/data/querynz-estate/sources/gazette/manifest.jsonl"

ID_RE = re.compile(r"\b((?:19|20)\d\d)-([a-z]{1,4})(\d{1,6})\b")
# page number in a running header: leading or trailing integer on the
# first text line of the page, 3-5 digits, near the gazette masthead words
HEAD_NUM = re.compile(r"^\s*(\d{2,5})\b|\b(\d{2,5})\s*$")


def manifest_index():
    man = {}
    with open(MANIFEST, encoding="utf-8") as f:
        for line in f:
            m = json.loads(line)
            if m.get("withdrawn"):
                continue
            for u in m.get("names", []):
                man[u] = m
    return man


def page_number(first_line: str, year: str):
    """Printed per-year page number from the page's first text line."""
    t = first_line.replace("\u2014", " ").replace("|", " ")
    m = HEAD_NUM.search(t.strip())
    if not m:
        return None
    v = int(m.group(1) or m.group(2))
    if v < 1 or v > 40000:  # outside any gazette year's page span
        return None
    return v


def scan_issue(path: str, year: str):
    r = pypdf.PdfReader(path)
    page_nos = []
    ids = []
    for i, pg in enumerate(r.pages):
        try:
            text = pg.extract_text() or ""
        except Exception:  # noqa: BLE001
            text = ""
        first = text.split("\n", 1)[0] if text else ""
        page_nos.append(page_number(first, year))
        for mo in ID_RE.finditer(text):
            yy, code, n = mo.groups()
            if yy == year:
                ids.append([code, int(n), i])
    return page_nos, ids, len(r.pages)


def main() -> int:
    man = manifest_index()
    done_keys = set()
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except Exception:  # noqa: BLE001
                    continue
                done_keys.add((row["url"], row["sha256"]))
    todo = []
    with open(QUEUE, encoding="utf-8") as f:
        for line in f:
            q = json.loads(line)
            if q.get("status") != "done":
                continue
            m = man.get(q["url"])
            if not m or not os.path.exists(m.get("file", "")):
                continue
            if (q["url"], m["sha256"]) in done_keys:
                continue
            todo.append((q, m))
    print(f"issues to scan: {len(todo)}", flush=True)
    fd, tmp = tempfile.mkstemp(dir=RUNTIME, prefix=".gazscan-")
    with os.fdopen(fd, "w", encoding="utf-8") as out:
        for k, (q, m) in enumerate(todo):
            try:
                page_nos, ids, npages = scan_issue(m["file"], str(q["year"]))
            except Exception as e:  # noqa: BLE001
                out.write(json.dumps({
                    "url": q["url"], "sha256": m["sha256"],
                    "error": str(e)[:200]}) + "\n", )
                out.flush()
                print(f"[{k+1}/{len(todo)}] ERROR {q['url']}: {e}", flush=True)
                continue
            row = {
                "url": q["url"], "url_id": q["url_id"],
                "issue_no": q["issue_no"], "no_in_year": q["no_in_year"],
                "year": q["year"], "date": q["date"], "sha256": m["sha256"],
                "file": m["file"], "pages": npages, "page_nos": page_nos,
                "ids": ids,
            }
            out.write(json.dumps(row) + "\n")
            out.flush()
            if (k + 1) % 50 == 0:
                print(f"[{k+1}/{len(todo)}] scanned", flush=True)
    with open(OUT, "a", encoding="utf-8") as f:
        with open(tmp, encoding="utf-8") as t:
            f.write(t.read())
    os.remove(tmp)
    print("scan done", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
