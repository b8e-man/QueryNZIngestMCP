#!/usr/bin/env python3
"""Build the 2026-12-05 wave report body for hermes-courts-waves@2026-12-05."""
import datetime
import json

state = json.load(open('/opt/data/querynz-estate/outbox-bodies/_wave_retry_state.json'))
meta = [json.loads(l) for l in
        open('/opt/data/querynz-estate/sources/courts-era/small_gaps_wave_meta.jsonl')]
body = {
    "kind": "report",
    "request": "hermes-courts-waves@2026-12-05",
    "amends": "estate-small-gaps@2026-11-30d",
    "date": datetime.date.today().isoformat(),
    "summary": {
        "ledger": "gaps/small_gaps_courts_20261201.jsonl (last row per url wins)",
        "open_before_wave": 50,
        "re_attempted_this_wave": 50,
        "served": 50,
        "failed_again": 0,
        "challenge_or_refusal": 0,
        "new_landings": 0,
        "byte_identical_to_held": 50,
        "still_open": 0,
        "note": ("listed lowercase filenames answered 404; the uppercase filename "
                 "variants served 200 application/pdf for all 50; bytes "
                 "byte-identical to already-held copies (0 new hashes)"),
        "address_range": ("determinations.era.govt.nz elawpdf 2026, "
                          "2026-nzera-448..502 excluding 474, 482, 484, 485, 486 "
                          "(no such numbers listed)"),
        "ledger_state_after": {"unique": 60, "resolved": 10, "closed": 50, "open": 0},
    },
    "items": [
        {"url": m["url"], "served_as": m["landed_as"], "http_status": m["status"],
         "sha256": m["sha256"], "size": m["size"],
         "last_modified": m["last_modified"], "etag": m["etag"], "new": r["new"]}
        for m, r in zip(meta, state["landed_rows"])
    ],
}
out = '/opt/data/querynz-estate/outbox-bodies/hermes-courts-waves-20261205-body.json'
with open(out, 'w', encoding='utf-8') as f:
    json.dump(body, f, ensure_ascii=False, indent=1)
json.load(open(out))
print('written', out, len(body['items']), 'items')
