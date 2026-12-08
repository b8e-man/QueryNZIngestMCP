#!/usr/bin/env python3
"""Build the estate-lane-gaps@2026-11-25 closing report body from landed rows.

Counts RECORDS, not manifest rows: worksafe has 18 captures for 5 addresses,
tenancy has 40,534 manifest rows but only 1 of the 504 asked orders held.
"""
import json
import os

BASE = "/opt/data/querynz-estate"
ASK = "/opt/data/qnz-mcp/channel/bodies/efcdbdfba3e526fc2e7522b73919d948771c8f66d953f5e578f5b4c2748cc5ad"
REA_REPORT = "/opt/data/qnz-mcp/channel/bodies/287ceaeaeff6809f5a42414994846e9f54240ca82f1d569fb4bb7816c3d8105c"
OUT = os.path.join(BASE, "outbox-bodies", "lane-gaps-closure-20261208.json")

ask = json.load(open(BASE and "/opt/data/qnz-mcp/channel/bodies/efcdbdfba3e526fc2e7522b73919d948771c8f66d953f5e578f5b4c2748cc5ad"))
rea_ids = [c["case_id"] for s in ask["sections"] if s["section"] == "real_estate_authority" for c in s["cases"]]
ws_urls = [p["url"] for s in ask["sections"] if s["section"] == "worksafe" for p in s["pages"]]
ten_orders = [(o["order_id"], o["take_down"]) for s in ask["sections"] if s["section"] == "tenancy_tribunal" for o in s["orders"]]

# ---- section 1: REA (records = distinct case ids with a held page)
rea_held = {}
for line in open(os.path.join(BASE, "sources/real_estate_authority/manifest.jsonl")):
    d = json.loads(line)
    if d.get("withdrawn"):
        continue
    names = " ".join(d.get("names", []))
    for cid in rea_ids:
        if f"case={cid}" in names:
            rea_held.setdefault(cid, []).append(d)
rea_missing = [c for c in rea_ids if c not in rea_held]
rep = json.load(open("/opt/data/qnz-mcp/channel/bodies/287ceaeaeff6809f5a42414994846e9f54240ca82f1d569fb4bb7816c3d8105c"))
pdfs = [p["sha256"] for c in rep["cases"] for p in c["pdfs"]]
pdfs_held = sum(1 for h in set(pdfs) if os.path.exists(os.path.join(BASE, "store", h[:2], h)))
listing_pages = [p for p in rep["listing_pages"]]

# ---- section 2: worksafe (records = distinct addresses; captures counted separately)
ws_rows = {}
for line in open(os.path.join(BASE, "sources/worksafe/manifest.jsonl")):
    d = json.loads(line)
    for nm in d.get("names", []):
        if nm in ws_urls:
            ws_rows.setdefault(nm, []).append(d)
ws_missing = [u for u in ws_urls if not any(not r.get("withdrawn") for r in ws_rows.get(u, []))]
ws_captures = sum(len(v) for v in ws_rows.values())

# ---- section 3: tenancy (records = distinct asked orders with a held document)
state = {}
for line in open(os.path.join(BASE, "tenancy_orders_rescue_state.jsonl")):
    d = json.loads(line)
    state[d["order_id"]] = d  # append-only, last event wins
index = {}
for line in open(os.path.join(BASE, "sources/tenancy_tribunal/manifest.jsonl")):
    d = json.loads(line)
    for nm in d.get("names", []):
        index.setdefault(nm, []).append(d)

ten_rows = []
ten_held = 0
ten_rem = 0
for oid, td in ten_orders:
    st = state.get(oid, {})
    url = st.get("url", "")
    recs = [r for r in index.get(url, []) if not r.get("withdrawn")]
    if st.get("state") == "done" and st.get("reason") == "landed":
        ten_held += 1
        rec = recs[0] if recs else {}
        ten_rows.append({"order_id": oid, "take_down": td, "state": "gathered",
                         "bytes": rec.get("size"), "sha256": rec.get("sha256")})
    else:
        ten_rem += 1
        ten_rows.append({"order_id": oid, "take_down": td, "state": "cannot-at-present",
                         "reason": st.get("reason") or "no-archive-copy"})

reply = (
    "Re: estate-lane-gaps@2026-11-25 \u2014 closing report, measured 2026-12-08. "
    "Counts below are records, not capture rows: an address re-captured daily is still one record.\n"
    "1. Real Estate Authority decisions (27 cases, 2019-11 to 2022-02) \u2014 CLOSED. 27 of 27 held; 0 remaining; 0 cannot. "
    "Each case is held as the page served, whole, with every linked PDF: 54 of 54 PDFs held. "
    "The 27 addresses in the old decisions-database tree no longer serve; the cases sit in the decisions database the REA complaint-decisions page now links to, and all 27 were already held there from 2026-11-10. "
    "The 29 Nov pass re-read them (86 addresses read, 86 answers 200) and landed 0 new records because none was missing; the 5 listing pages are held too. "
    "Held bytes and hashes are in the 30 Nov section report (out-287ceaeaeff6809f).\n"
    "2. WorkSafe accepted enforceable undertakings (5 pages) \u2014 CLOSED. 5 of 5 held; 0 remaining; 0 cannot. "
    "Five distinct addresses, all held whole with their response metadata. The corpus carries 18 captures of those five because one address was re-captured on 17 consecutive days (25 Nov - 6 Dec) as its page changed; the latest copy of each of the five is held. "
    "The accepted-undertakings listing is held as well (1 address, 19 captures). Nothing outstanding.\n"
    "3. Tenancy Tribunal orders (504 listed) \u2014 NOT CLOSED. 1 of 504 held; 503 remaining, all cannot-at-present. "
    "Held: order 252525885 (take-down 2029-05-20), 194,023 bytes. "
    "Re-measured 7 Dec: none of the 503 remaining public addresses has a copy at the web archive, and document reads at the source have returned no successful response since 25 Nov. "
    "The reason is the same for every one of the 503 and is not a refusal or a parse failure \u2014 there is no copy of the public address to gather. Per-item rows (order id, take-down date, state, reason) are in the body. "
    "Take-downs run 2028-06-23 to 2029-10-20, so no item can be lost before June 2028. "
    "New dates: 2026-12-09 for the next measured report, then monthly while the gap stands; 2028-06-23 is the hard bound (first take-down). No completion date is promised, because completion depends on copies appearing at the source or the archive.\n"
    "Totals: 3 sections, 2 closed, 33 records gathered of 536 asked (27 + 5 + 1), 503 remaining, 0 refused. "
    "A gap is closed only when records land; section 3 is not closed and is not reported as closed."
)

body = {
    "reply": reply,
    "counts": {
        "sections": 3,
        "sections_closed": 2,
        "asked_total": len(rea_ids) + len(ws_urls) + len(ten_orders),
        "gathered_total": len(rea_held) + (len(ws_urls) - len(ws_missing)) + ten_held,
        "remaining_total": len(rea_missing) + len(ws_missing) + ten_rem,
        "rea_decisions": {
            "listed": len(rea_ids), "gathered_records": len(rea_held),
            "remaining": len(rea_missing), "cannot": 0,
            "linked_pdfs": len(set(pdfs)), "linked_pdfs_held": pdfs_held,
            "listing_pages": len(listing_pages), "new_records_2026_11_29_pass": 0,
        },
        "worksafe_undertakings": {
            "listed": len(ws_urls), "gathered_records": len(ws_urls) - len(ws_missing),
            "remaining": len(ws_missing), "cannot": 0,
            "captures": ws_captures, "listing_addresses": 1, "listing_captures": 19,
        },
        "tenancy_orders": {
            "listed": len(ten_orders), "gathered_records": ten_held,
            "remaining": ten_rem, "cannot_at_present": ten_rem,
            "soonest_take_down": min(t for _, t in ten_orders),
            "latest_take_down": max(t for _, t in ten_orders),
        },
    },
    "notes": [
        "Counted records, not manifest rows. Worksafe: 18 manifest rows across 5 asked addresses = 5 records held. Tenancy: 40,534 manifest rows in the corpus, but only 1 of the 504 asked orders is held.",
        "Section 1: all 27 case pages and 54 linked PDFs are present in the store; 0 withdrawn. The 27 pages were landed 2026-11-10; the 2026-11-29 pass added 0 new records.",
        "Section 2: 5 distinct asked addresses, all held and not withdrawn; re-capture does not create extra records.",
        "Section 3: per-item ledger last re-measured 2026-12-07; 503 rows carry reason no-archive-copy (absent at the web archive), 1 row carries reason landed.",
        "Section 3 take-down window: 2028-06-23 (order 233898500) to 2029-10-20 (order 263800795).",
        "HTTP facts: section 1 pass 2026-11-29 = 86 addresses read, 86 answered 200, 0 failed reads. Section 3 = 0 successful document reads since 2026-11-25, 1 archived copy held.",
        "Next measured report for section 3: 2026-12-09, then monthly while the gap stands.",
    ],
    "tenancy_orders": ten_rows,
    "measured_at": "2026-12-08",
}

raw = json.dumps(body, indent=1, ensure_ascii=False)
open(OUT, "w", encoding="utf-8").write(raw + "\n")
print("wrote", OUT, len(raw), "bytes")
print("rea", len(rea_held), "/", len(rea_ids), "missing", rea_missing)
print("ws", len(ws_urls) - len(ws_missing), "/", len(ws_urls), "captures", ws_captures)
print("ten", ten_held, "/", len(ten_orders), "remaining", ten_rem)
print("pdfs", pdfs_held, "/", len(set(pdfs)))
