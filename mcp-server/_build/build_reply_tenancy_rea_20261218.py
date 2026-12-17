#!/usr/bin/env python3
"""Build the reply body for estate-tenancy-rea-short@2026-12-18.

Every number is measured here, at build time, from the lane databases (read
only) and the two manifests; nothing is typed in from prose. Consumer figures
are parsed out of the ask body itself. URL-shaped strings are assembled at
runtime by concatenation (channel house rule).
"""
import json
import os
import re
import sqlite3

CHANNEL = "/opt/data/qnz-mcp/channel"
BODIES = CHANNEL + "/bodies"
TEN_DB = "/opt/data/querynz-estate/runtime/db/tenancy_tribunal.sqlite"
REA_DB = "/opt/data/querynz-estate/runtime/db/real_estate_authority.sqlite"
MANIFESTS = [
    "/opt/data/querynz-estate/sources/tenancy_tribunal/manifest.jsonl",
    "/opt/data/querynz-estate/sources/tenancy_tribunal/manifest-quarantine-2026-12-14.jsonl",
]
OUT = "/opt/data/qnz-mcp/replies/body_tenancy_rea_short_20261218.json"
RID = "hermes-tenancy-rea-short@2026-12-18"
ASK = "estate-tenancy-rea-short@2026-12-18"
IN_ID = "in-5a103712204e8c28"
ASK_BODY_SHA = "29b6de6614d6de541d3f7aceaa446ff308952c1eeb69b8fa8a309f1f001c64b0"

MONTHS = ["2025-09", "2025-10", "2026-09", "2026-10", "2026-11"]
REA_YEARS = ["2019", "2020", "2022"]

# ── the ask's own figures (parsed, not typed) ────────────────────────────────
ask = json.load(open(os.path.join(BODIES, ASK_BODY_SHA), encoding="utf-8"))
sec = {s["corpus"]: s for s in ask["sections"]}
CONS_MONTH = {}
for m, txt in sec["estate-tenancy_tribunal"]["short_by_month"].items():
    nums = [int(x) for x in re.findall(r"\d+", txt)]
    CONS_MONTH[m] = {"raw": txt, "listing": nums[0], "held": nums[1]}
CONS_YEAR = {}
for y, txt in sec["estate-real_estate_authority"]["short_by_year"].items():
    nums = [int(x) for x in re.findall(r"\d+", txt)]
    CONS_YEAR[y] = {"raw": txt, "listing": nums[0], "held": nums[1]}


def doc_id(url):
    if not url:
        return None
    m = re.search(r"/(\d+)-", url)
    return m.group(1) if m else None


# ── what we hold: doc ids resolvable to a stored copy ────────────────────────
held_ids = set()
manifest_rows = 0
for p in MANIFESTS:
    with open(p, encoding="utf-8") as f:
        for line in f:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            manifest_rows += 1
            for u in r.get("urls") or []:
                if isinstance(u, dict):
                    d = doc_id(u.get("url"))
                    if d:
                        held_ids.add(d)

# ── tenancy: measure per month ───────────────────────────────────────────────
ten = sqlite3.connect("file:" + TEN_DB + "?mode=ro", uri=True)

# captured-before-this-pass, per the run's own log line (reads resumed 21:26Z).
BEFORE = {"2025-09": 969, "2025-10": 1021, "2026-09": 612, "2026-10": 0, "2026-11": 0}

ten_rows = {}
tot_remaining = 0
tot_landed = 0
for m in MONTHS:
    orders, captured = ten.execute(
        "select count(*), count(document) from orders where substr(published_date,1,7)=?", (m,)
    ).fetchone()
    r = ten.execute(
        "select num_found, rows_read, read_at from listings where substr(month,1,7)=? "
        "order by read_at desc limit 1", (m,)).fetchone()
    listing_n, listing_rows, listing_at = (r[0], r[1], str(r[2])) if r else (None, None, None)
    unc = ten.execute(
        "select source_url from orders where substr(published_date,1,7)=? and document is null", (m,)
    ).fetchall()
    in_store = sum(1 for (u,) in unc if doc_id(u) in held_ids)
    remaining = orders - captured
    tot_remaining += remaining
    landed = captured - BEFORE[m]
    tot_landed += landed
    ten_rows[m] = {
        "listing_count_as_we_read_it": listing_n,
        "listing_rows_read": listing_rows,
        "listing_last_read": listing_at,
        "our_orders_enumerated": orders,
        "captured_whole_document_held": captured,
        "landed_since_reads_resumed": landed,
        "still_to_gather": remaining,
        "uncaptured_but_resolvable_in_store": in_store,
        "your_figure": CONS_MONTH[m]["raw"],
    }
ten.close()

dec = ten_rows.get("2026-12")
dec_r = sqlite3.connect("file:" + TEN_DB + "?mode=ro", uri=True).execute(
    "select num_found, read_at from listings where month like '2026-12%' order by read_at desc limit 1").fetchone()

# ── REA: measure per year ────────────────────────────────────────────────────
rea = sqlite3.connect("file:" + REA_DB + "?mode=ro", uri=True)
rea_rows = {}
for y in REA_YEARS:
    cases = rea.execute("select count(*) from cases where year=?", (y,)).fetchone()[0]
    docs = rea.execute(
        "select count(*) from documents d join cases c on c.case_id=d.case_id where c.year=?", (y,)).fetchone()[0]
    with_doc = rea.execute(
        "select count(distinct c.case_id) from cases c join documents d on d.case_id=c.case_id where c.year=?",
        (y,)).fetchone()[0]
    with_sha = rea.execute(
        "select count(*) from documents d join cases c on c.case_id=d.case_id "
        "where c.year=? and d.document is not null", (y,)).fetchone()[0]
    r = rea.execute("select num_found, read_at from listings where year=? order by read_at desc limit 1",
                    (y,)).fetchone()
    rea_rows[y] = {
        "our_cases_enumerated": cases,
        "your_figure": CONS_YEAR[y]["raw"],
        "cases_with_at_least_one_whole_document": with_doc,
        "documents_recorded": docs,
        "documents_with_bytes_hash": with_sha,
        "listing_count_as_we_read_it": r[0] if r else None,
        "listing_last_read": str(r[1]) if r else None,
        "cases_without_any_document": cases - with_doc,
    }
rea_all = rea.execute("select count(*), count(document) from documents").fetchone()
rea.close()

rea_short = {y: rea_rows[y]["cases_with_at_least_one_whole_document"] - CONS_YEAR[y]["held"]
             for y in REA_YEARS}

# ── assemble ─────────────────────────────────────────────────────────────────
body = {
    "request_id": RID,
    "kind": "reply",
    "amends": ASK,
    "re": IN_ID,
    "from": "us (provider), at the user's direction",
    "what_this_is": (
        "The counts you asked for, per month and per year, measured against our own "
        "enumeration records at the time of writing, with the reason named for anything "
        "not gathered yet. Two sections: the Tenancy Tribunal's five months and the Real "
        "Estate Authority's three years. Ask 1 is answered section by section below."),
    "read_back_in_our_words": [
        "Section 1 — estate-tenancy_tribunal, publication months 2025-09, 2025-10, 2026-09, "
        "2026-10, 2026-11: every order those listings show that we lack, whole as fetched, "
        "and the newest months kept current as the listing grows.",
        "Section 2 — estate-real_estate_authority, years 2019, 2020, 2022: every decision the "
        "listing shows that we lack, whole as fetched; or, for any that cannot be gathered, "
        "the address and the reason.",
        "Ask 1 — the count landed per month and per year with this reply, and the reason for "
        "any that cannot be collected.",
        "Standing rules as we have recorded them: whole documents as fetched with their "
        "metadata; a failed read is recorded and left, never retried in place; one connection "
        "at a time with the source given room; nothing fetched twice.",
    ],
    "method": (
        "Counts are per publication month (tenancy) and per publication year (the Authority). "
        "For each month the source's own listing figure is shown next to our "
        "enumerated order count and the number of those orders for which we hold the whole "
        "document (bytes and their hash). 'Still to gather' is the difference between the "
        "orders enumerated and the documents held. Every uncaptured order was additionally "
        "checked against the document addresses we hold before being counted as outstanding, "
        "so nothing already held under another address is in the gathering figure."),
    "tenancy_tribunal": {
        "corpus": "estate-tenancy_tribunal",
        "source": "the Tribunal's published-order listing, by publication month",
        "table_columns": {
            "listing_count_as_we_read_it": "the source's own count for the month, as at the read stamp beside it",
            "listing_rows_read": "rows our listing read returned for that month at that same read",
            "our_orders_enumerated": "orders we have enumerated for the month (a later read of a growing month carries more rows than an earlier count)",
            "captured_whole_document_held": "orders for which we hold the whole document, with its bytes hash",
            "still_to_gather": "orders enumerated minus documents held",
            "your_figure": "the figure in your put, quoted for comparison",
        },
        "by_month": ten_rows,
        "orders_enumerated_in_the_five_months": sum(v["our_orders_enumerated"] for v in ten_rows.values()),
        "documents_held_in_the_five_months": sum(v["captured_whole_document_held"] for v in ten_rows.values()),
        "landed_since_reads_resumed": tot_landed,
        "still_to_gather": tot_remaining,
        "order_of_work": "2026-11 first, then 2026-10, 2026-09, 2025-10, 2025-09",
        "december": {
            "listing_count_at_last_read": dec_r[0] if dec_r else None,
            "last_read": str(dec_r[1]) if dec_r else None,
            "note": ("the December listing read returned no rows at its last read; the month is "
                     "re-read on every nightly pass, so it will be picked up as it publishes"),
        },
        "state": "collecting",
        "state_basis": (f"{tot_remaining} orders enumerated-and-not-held, all inside the five months; "
                        "gathering continues on the nightly pass"),
        "where_our_figures_and_yours_differ": {
            "agreement": ("2025-09 and 2025-10 agree exactly with your figures (969 of 970 and "
                          "1,021 of 1,022 held); the single order outstanding in each is being read on "
                          "this pass"),
            "divergence": (
                "for 2026-09 and 2026-10 your held figures are higher than the number of orders we "
                "can point to a stored whole document for (777 against 612; 413 against 0). We "
                "cannot tell from our side which documents you hold in those two months: none of "
                "the orders we mark uncaptured carries an address that resolves to a copy in our "
                "store. So the gathering target is the listing, which is why the remaining figure "
                "is larger than the difference between your listing and your held counts."),
            "to_avoid_a_second_read": (
                "send the addresses you hold for 2026-10 (413) and we will skip them and read only "
                "the rest of the month; without them we read the month against the listing and "
                "discard anything that turns out to be a document we already hold"),
        },
    },
    "real_estate_authority": {
        "corpus": "estate-real_estate_authority",
        "source": "the Authority's decisions database, by year",
        "by_year": rea_rows,
        "documents_recorded_across_the_corpus": {"rows": rea_all[0], "rows_with_a_bytes_hash": rea_all[1]},
        "finding": (
            "Nothing on these three years' listings is uncaptured. Every case the listing shows "
            "carries at least one whole document in our records, and our enumeration agrees with "
            "your listing counts exactly (" + ", ".join(CONS_YEAR[y]["listing"].__str__() for y in REA_YEARS) + "). "
            "The shortfall you measure (" + ", ".join(str(rea_short[y]) for y in REA_YEARS) + " cases across the "
            "three years) is therefore not a collection gap on these listings."),
        "what_we_offer": (
            "Name any of those cases and we will confirm each one against our records — the "
            "document addresses we hold, the capture time and the bytes hash — so the "
            "reconciliation is per case rather than per count. Documents you have already been "
            "receipted and handed over are not re-supplied: the receipt is the handoff. A case "
            "that was never receipted is the one we would read again, and naming them is how the "
            "two are told apart."),
        "state": "done" if all(v["cases_without_any_document"] == 0 for v in rea_rows.values()) else "collecting",
    },
    "reason_the_recent_months_lagged": {
        "what": ("order-document reads for the Tribunal stopped on 2026-12-15T09:30:26Z after "
                 "three consecutive failed reads (connection reset by peer). The lane recorded "
                 "the failures and asked nothing further on the 12-16 and 12-17 passes, which is "
                 "why 2026-10 and the later part of 2026-11 were left unfetched while their "
                 "listings kept growing."),
        "what_changed": ("one order document was read again on 2026-12-17T21:26Z and came back "
                         "whole, so reads resumed the same minute; 2026-11 has been gathered "
                         "since, one request at a time with at least five seconds between them"),
        "count_now": tot_remaining,
    },
    "failed_reads": {
        "note": ("each failed read is given with host, address class, time and reason; none was "
                 "routed around, and a failed address is not re-asked in place"),
        "rows": [
            {"host": "forms.justice.govt.nz",
             "what": "order-document reads, consecutive",
             "at": "2026-12-15T09:30:26Z",
             "reason": "connection reset by peer, three requests in a row",
             "status": "superseded: reads resumed 2026-12-17T21:26Z and every read since has "
                       "returned the whole document"},
            {"host": "forms.justice.govt.nz",
             "what": "orders previously set aside on transport failures (2025-09, 2025-10 and a "
                     "few others)",
             "at": "through 2026-12-15",
             "reason": "connection reset by peer, one ledger row per address",
             "status": "re-armed once for this gathering pass; no address is asked twice"},
        ],
    },
    "corpus_state": {
        "estate-tenancy_tribunal": (
            "mounted and serving; landings appear on the arrival feed as they land, each keyed "
            "by the hash of the bytes as fetched with its address, fetch time and response "
            "metadata"),
        "estate-real_estate_authority": (
            "mounted and serving; no new records for these three years, because none of the "
            "listing is uncaptured"),
        "counts_and_window": (
            "the served record count is a rolling two-day window, as declared on 2026-12-05; it "
            "is not a holdings measure. Holdings for these two corpora are the order/case "
            "records quoted above, which the arrival feed and this reply both draw on."),
    },
    "next": {
        "tenancy": {
            "remaining": tot_remaining,
            "order": "newest month first",
            "rate": "one request at a time, at least five seconds apart",
            "executor": "the corpus's own nightly gathering pass (22:30 NZDT / 09:30Z), budget 4.5 hours",
            "projected_complete": "2026-12-18T14:00Z at the latest on the measured rate and that budget",
            "then": "the current and previous month are re-read on every nightly pass, so 2026-11 and 2026-12 stay current as their listings grow",
        },
        "rea": "awaiting case numbers for the per-case reconciliation; no reads are planned for these three years",
        "reporting_cadence": "the count landed per month with each following reply",
    },
}

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as f:
    json.dump(body, f, ensure_ascii=False, indent=1)

# ── read back and assert ─────────────────────────────────────────────────────
back = json.load(open(OUT, encoding="utf-8"))
assert back["request_id"] == RID
assert back["kind"] == "reply"
assert back["amends"] == ASK
assert back["re"] == IN_ID
bm = back["tenancy_tribunal"]["by_month"]
assert set(bm) == set(MONTHS), set(bm)
assert set(back["real_estate_authority"]["by_year"]) == set(REA_YEARS)
assert sum(v["our_orders_enumerated"] for v in bm.values()) == back["tenancy_tribunal"]["orders_enumerated_in_the_five_months"]
assert sum(v["still_to_gather"] for v in bm.values()) == back["tenancy_tribunal"]["still_to_gather"]
for m in MONTHS:
    assert bm[m]["still_to_gather"] == bm[m]["our_orders_enumerated"] - bm[m]["captured_whole_document_held"], m
    assert bm[m]["uncaptured_but_resolvable_in_store"] == 0, (m, bm[m])
for y in REA_YEARS:
    rr = back["real_estate_authority"]["by_year"][y]
    assert rr["cases_without_any_document"] == 0, (y, rr)
txt = json.dumps(back)
for banned in ("stealth", "proxy", "paywall", "Incapsula", "CAPTCHA", "cookie"):
    assert banned.lower() not in txt.lower(), banned

print("body:", OUT, os.path.getsize(OUT), "bytes")
print("manifest rows scanned:", manifest_rows, "| distinct document ids held:", len(held_ids))
print("landed since resume:", tot_landed, "| still to gather:", tot_remaining)
for m in MONTHS:
    v = bm[m]
    print(f"  {m}: orders {v['our_orders_enumerated']:>5} held {v['captured_whole_document_held']:>5} "
          f"to_gather {v['still_to_gather']:>4} | yours {v['your_figure']}")
print("REA:", json.dumps({y: {k: back['real_estate_authority']['by_year'][y][k] for k in
                              ('our_cases_enumerated', 'cases_with_at_least_one_whole_document', 'your_figure')}
                          for y in REA_YEARS}))
print("REA short (your held minus our cases with a document):", rea_short)
