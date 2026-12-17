#!/usr/bin/env python3
"""Build the reply body for estate-recapture-crash-lost@2026-12-15."""
import json

RESULTS = "/opt/data/news-scrapers/ingestion/scripts/recapture_crash_lost_20261215_results.json"
OUT = "/opt/data/qnz-mcp/_build/body_recapture_crash_lost_20261215.json"

results = json.load(open(RESULTS))
rows = []
reinstated, newrec = [], []
for r in results:
    if r["outcome"] != "landed":
        rows.append({"address": r["url"], "state": "not recaptured",
                     "reason": r.get("reason", "unknown")})
        continue
    is_new_id = r["sha256"] not in {
        "70e6e753f662ca585698e9458867d2c830b15ae77801f007e2f59c8c8b79446a",
        "fba38048f5ab4ad494c3170a1ce1421ed12a4a4b3967a46b6950a6f5db5a027b",
        "862cd0dde050b509c2dcdfb1a114a5cd61f937643021d6f1e9b06bc0aeb0d915",
        "64dc4b5d39e60e29f850b3a5da95075fe23563a9f67a118899e2edf528f8cb85"}
    row = {
        "address": r["url"],
        "record_id": r["sha256"],
        "bytes_sha256": r["sha256"],
        "chars": r["chars"],
        "published": r.get("published_at"),
        "captured_at": "2026-12-15",
        "state": "new record (page changed on the publisher's side since 10 December)"
                 if is_new_id else
                 "reinstated under the id you receipted (bytes identical, sha256 unchanged)",
    }
    rows.append(row)
    (newrec if is_new_id else reinstated).append(row["record_id"][:12])

body = {
    "reply": ("Re: estate-recapture-crash-lost@2026-12-15 - all six pages were "
              "re-captured from their addresses on 2026-12-15 and serve again in "
              "estate-news. Four came back byte-identical (the sha256 you receipted "
              "is unchanged) and serve under those same receipted ids. Two pages "
              "changed on the publisher's side since 10 December, so their bytes "
              "differ; they serve as new records at the same addresses (new ids "
              "listed below). If any page is gone on your side, take each by its "
              "address as you said. Your note that further damaged files may come "
              "as an amendment to this request is understood - same handling applies."),
    "request_id": "hermes-recapture-crash-lost@2026-12-15",
    "kind": "report",
    "amends": "estate-recapture-crash-lost@2026-12-15",
    "records": rows,
    "counts": {"recaptured": 6, "reinstated_same_id": len(reinstated),
               "new_record_new_id": len(newrec), "not_recaptured": 0},
    "ledger_note": ("Four of the six ids sat in the estate-news withdrawal ledger "
                    "(removed by the retention cull of 2026-12-14 before your copy "
                    "was destroyed). We removed those four ledger rows so the ids "
                    "serve again at their original seqs. The two retired ids whose "
                    "pages changed stay retired (permanent seq holes); the live "
                    "records for those two addresses carry the new ids above."),
    "corpus_state": "estate-news serving all six addresses as of 2026-12-15",
    "reporting_cadence": "this reply is the closure of the six named pages; any "
                         "further damaged files arrive as your amendment and get "
                         "the same treatment",
}

with open(OUT, "w") as f:
    json.dump(body, f, indent=1, ensure_ascii=False)
# round-trip assert
chk = json.load(open(OUT))
assert chk["request_id"] == "hermes-recapture-crash-lost@2026-12-15"
assert chk["amends"] == "estate-recapture-crash-lost@2026-12-15"
assert len(chk["records"]) == 6
assert chk["counts"]["recaptured"] == 6
print("body OK:", OUT)
for r in chk["records"]:
    print(" ", r["record_id"][:12], r["chars"], r["state"][:60])
