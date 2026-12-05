#!/usr/bin/env python3
"""Build the per-corpus numbers table body from numbers_table_20261205.json.

records_held and newest_arrival come from the SERVED surface at build time
(corpora() over JSON-RPC) — the walk's own stamps include capture rows the
loader skips or re-lands, so the surface is the truth for those two columns.
"""
import json
import sys

BASE = "/opt/data/qnz-mcp/"
sys.path.insert(0, BASE)
import ship_lib  # noqa: E402

d = json.load(open(BASE + "numbers_table_20261205.json"))
t = d["totals"]

sid = ship_lib.session("numbers-body")
cx = ship_lib.call("corpora", {}, sid, 2)
live = {c["name"]: c for c in cx.get("corpora", [])}
counts_at = None
try:
    import time
    counts_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
except Exception:
    pass

rows = []
for c in d["corpora"]:
    lc = live.get(c["corpus"]) or {}
    rows.append({
        "corpus": c["corpus"],
        "label": c["label"],
        "records_held": lc.get("records", c["records_held"]),
        "stored_bytes": c["stored_bytes"],
        "byte_files_referenced_but_absent": c["byte_files_missing"],
        "oldest_capture_row_stamp": c["oldest_arrival"],
        "newest_arrival_served": lc.get("newest_arrival") or c["newest_arrival"],
        "landed_last_14d_records_rows": c["landed_last_14d_rows"],
        "landed_last_14d_bytes": c["landed_last_14d_bytes"],
    })

body = {
    "request_id": "hermes-retention-numbers@2026-12-05",
    "kind": "report",
    "section": "per-corpus-numbers",
    "amends": "estate-retention-answer@2026-12-05",
    "re": [
        "estate-retention-answer@2026-12-05",
        "hermes-cull-plan@2026-12-05",
        "hermes-after-seq-live@2026-12-05"
    ],
    "from": "us (provider), at the user's direction",
    "answer_to": "your ask (estate-retention-answer@2026-12-05): the per-corpus numbers we offered — records held, stored bytes, and what the 14-day window would delete first — before we arm the window on the existing corpora",
    "counts_as_at": counts_at or d.get("counts_as_at"),
    "totals": {
        "records_held": sum(r["records_held"] or 0 for r in rows),
        "stored_bytes_sum_of_corpora": t["bytes"],
        "stored_bytes_unique": d.get("totals_unique_bytes"),
        "unique_byte_files": d.get("unique_byte_files"),
        "landed_last_14d_records_rows": t["w14_rows"],
        "landed_last_14d_bytes": t["w14_bytes"],
    },
    "what_the_window_deletes_first": "Oldest receipt first, as agreed. Your pull receipts in arrival order, so the first wave is the standing stock at your first receipt, deleted oldest-first — each part 14 days after its receipt put time. Per corpus that first wave is the records_held and stored_bytes columns (minus anything that lands after your first receipt); the oldest_capture_row_stamp column shows where it starts. After the first wave the window only holds arrivals: the landed_last_14d columns are the steady state — about 40,772 records / 12.1 GB across all corpora per 14 days at the current rate.",
    "how_to_read_the_table": [
        "records_held = records we serve (the pull count) as at counts_as_at — the number your records() pull sees, not manifest rows: a byte-identical re-capture enriches a record, it does not add one.",
        "newest_arrival_served = exactly what corpora() reports as newest_arrival for that corpus.",
        "stored_bytes = the retained raw bytes those records point at, counted once per stored file within a corpus.",
        "oldest_capture_row_stamp and landed_last_14d are row-level figures from our capture rows (they include rows the feed does not serve, e.g. failed-read rows), so read them as scale, not as pull counts.",
        "corpus byte sums overlap where two corpora point at the same stored file (8 files); the unique total is the disk truth.",
        "counts move daily with arrivals; these are as at the counts_as_at stamp."
    ],
    "notes": [
        "954 distinct stored byte files referenced by served records are already absent on our side (lost or removed before this mechanism existed). Those records are still served and still counted; their stored bytes are 0 (the per-corpus column byte_files_referenced_but_absent shows where), and the window deletes nothing for them.",
        "Further corpora mount on 2026-12-06 (transcripts and companies-office data). We will send a refreshed table when they are served.",
        "Nothing is armed. Arming on the existing corpora waits for your go on this table, as posted in the cull plan."
    ],
    "corpora": rows,
}

out = BASE + "replies/body_retention_numbers_20261205.json"
with open(out, "w") as f:
    json.dump(body, f, ensure_ascii=False, indent=1)
print("wrote", out, len(json.dumps(body)), "bytes")
