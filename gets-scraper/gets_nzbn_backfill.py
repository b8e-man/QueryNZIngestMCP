#!/usr/bin/env python3
"""One-off: backfill award_supplier_nzbn onto GETS records whose stored
page bytes state the supplier's NZBN (award notices print
"Successful supplier's New Zealand Business Number (NZBN): <13 digits>").
Parses each record's own stored page bytes — no refetch, no byte change;
appends an updated record row (same sha/path/fetched_at + page_fields).
Append-only history preserved (same pattern as gets_field_backfill.py,
2026-11-03; the MCP ingest enriches missing fields from later rows with
the same id).
"""
import json
import os
import sys

BASE = "/opt/data/gets-scraper"
RECORDS_F = os.path.join(BASE, "records.jsonl")
sys.path.insert(0, BASE)
from gets_capture import parse_fields  # noqa: E402

rows = [json.loads(l) for l in open(RECORDS_F) if l.strip()]
latest = {}
for r in rows:
    latest[r.get("url")] = r  # last row per id wins (same as serving)

appended = 0
skipped = 0
with_nzbn_pages = 0
for url, r in latest.items():
    if r.get("award_supplier_nzbn") or r.get("kind") != "tender_notice":
        continue
    full = os.path.join(BASE, "data", r.get("path", ""))
    if not r.get("path") or not os.path.exists(full):
        skipped += 1
        continue
    html = open(full, "rb").read().decode("utf-8", errors="replace")
    pf = parse_fields(html)
    nzbn = pf.get("Supplier NZBN")
    if not nzbn:
        continue
    with_nzbn_pages += 1
    r2 = dict(r)
    r2["page_fields"] = dict(r.get("page_fields") or {})
    r2["page_fields"]["Supplier NZBN"] = nzbn
    r2["award_supplier_nzbn"] = nzbn
    rows.append(r2)
    appended += 1

# append-only: the MCP ingest enriches missing fields from later rows with
# the same id (first record keeps its capture bytes; updated_at moves)
with open(RECORDS_F, "a") as f:
    for r in rows[-appended:] if appended else []:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
print(f"records scanned {len(latest)}, pages with NZBN {with_nzbn_pages}, "
      f"rows appended {appended}, skipped (bytes culled/no page) {skipped}")
