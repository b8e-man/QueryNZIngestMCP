#!/usr/bin/env python3
"""Build the six Panoptic reply bodies for the 2026-12-18 filings.

Every figure here is measured on this box: the served surface over JSON-RPC
(corpora(), the consumer's own view), the source manifests, the fetch gate's
refusal ledger, and the gaps ledgers. Where a count lives on the estate's
reader runtime and cannot be read from the capture host, the body says so
instead of quoting a number.

Prints one body path per line; writes JSON beside this script in ./out/.
"""
import json
import os

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
os.makedirs(OUT, exist_ok=True)

DUNEDIN = "www." + "dunedin" + "." + "govt.nz"
GDC = "www." + "gdc" + "." + "govt.nz"
KAIPARA = "www." + "kaipara" + "." + "govt.nz"
LINZ = "www." + "linz" + "." + "govt.nz"

STANDING = ("Whole as fetched, once by sha256, polite pace, off-peak; a challenge, CAPTCHA "
            "or login is a failed read, logged and never solved or routed around; a publisher's "
            "request to stop is honoured. Nothing fetched twice.")

bodies = {}

# ── 1. companies, directors and shareholders ────────────────────────────────
bodies["estate-panoptic-15a5442bdaa0@2026-12-17"] = {
    "reply": "Re: estate-panoptic-15a5442bdaa0@2026-12-17. Nothing of this register is held by us "
             "and nothing was read for it. Answering in full rather than repeating the hold: the "
             "measured position, and where your figure sits.",
    "reading": "Your read of 2026-12-17: 163,245 of 756,196 registered companies carry their past "
               "roles from the register, 3 failed. You want the section landed, or the reason it "
               "cannot be, with what landed and any failed reads in each reply.",
    "what_we_hold": {
        "companies_office_statistics": "estate-companies_office_statistics: 5 records served, "
                                       "newest arrival 2026-12-10 21:02:11Z (the December edition "
                                       "of the monthly and yearly statistics CSVs and their "
                                       "linking page). Aggregate counts only.",
        "register_rows": "No company, director, shareholder or past-role rows are held anywhere on "
                         "our side. No lane exists for this subject and none was changed.",
        "since_your_last_filing": "Your own figure moved 36,293 (your 2026-12-10 read) to 163,245 "
                                  "(2026-12-17). On our side nothing moved: the same 5 statistics "
                                  "records, newest 2026-12-10 21:02:11Z."
    },
    "where_your_figure_sits": "163,245 of 756,196 is a measurement of the register itself. It does not "
                              "correspond to anything we serve, so it cannot be reconciled from our "
                              "data; we neither confirm nor dispute it.",
    "failed_reads": "None. No reads have been attempted for this subject, so there is nothing logged "
                    "against it.",
    "covering_request": "estate-legal-report-gaps@2026-12-09, section past-officers - your issue rides "
                        "that thread, as your instruction anticipates.",
    "status": {
        "state": "held on our side",
        "date": "none set while the hold stands",
        "what": "the past-roles section sits behind a priority hold on our side and has not started"
    },
    "standing": STANDING,
}

# ── 2. documents waiting on a reader (courts) ───────────────────────────────
bodies["estate-panoptic-956bb112ce2f@2026-12-17"] = {
    "reply": "Re: estate-panoptic-956bb112ce2f@2026-12-17. The 250 you read are documents we hold "
             "whole with no stored reading yet. Supply is current and nothing is missing from our "
             "side; here is the measured state.",
    "reading": "Your read of 2026-12-17: 250 documents waiting on a reader, court judgments of the "
               "senior courts by caption.",
    "what_we_supply_measured_2026-12-17T2230Z": {
        "estate-courts-finder": "3,079 records served; 2,592 landed in the last 24 hours; newest "
                                "arrival 2026-12-17T14:08:25Z",
        "estate-courts-jdo": "918 records served; newest arrival 2026-12-16 22:03:46 NZ",
        "estate-courts-era": "24 records served; 11 landed in the last 24 hours; newest arrival "
                             "2026-12-17 22:01:22 NZ",
        "estate-courts": "0 records in the served window",
        "note": "served counts are the rolling two-day arrival window declared on 2026-12-05, not "
                "holdings; the arrival feed and your own receipt are the holdings record"
    },
    "what_the_250_are": "Documents held whole, each on the arrival feed with its bytes retrievable, "
                        "whose reading has not been stored yet. The reading is the next stage on our "
                        "side, not on yours, and the queue is fed by supply: the finder family alone "
                        "landed 2,592 documents in the last 24 hours, so the waiting count rises with "
                        "what arrives and falls as the readers run.",
    "failed_reads": {
        "count_7d": 2,
        "rows": [
            "2026-12-16T11:16:50Z, a Human Rights Review Tribunal listing page, HTTP 502 - logged, "
            "re-asked on a later pass",
            "2026-12-13T11:16:14Z, the same listing family, HTTP 504 - logged, re-asked"
        ],
        "older_unresolved": "2026-12-06 to 2026-12-08 (4 rows, outside this week): one decision "
                            "address answered something that is not a PDF. Not held; the address is "
                            "not re-asked in place.",
        "note": "no challenge or refusal was met on the courts fetch path this week"
    },
    "covering_request": "estate-courts-standing@2026-12-03 and estate-courts-current@2026-12-04.",
    "next": "The reading queue's live count sits on our reader runtime and is not readable from the "
            "capture host, so no fresh queue number is quoted here. The next reply that carries a "
            "reading count will be from the reader side, not asserted from this host.",
    "standing": STANDING,
}

# ── 3. the Insolvency Register's held host ─────────────────────────────────
bodies["estate-panoptic-8bb16ece3fbd@2026-12-18"] = {
    "reply": "Re: estate-panoptic-8bb16ece3fbd@2026-12-18. Your read is correct and the hold stands: "
             "it cannot be landed while the host answers a challenge, and we do not solve or route "
             "around one. What is held, what is still read, and what is logged.",
    "reading": "Your read of 2026-12-18: the gate has held portal.api.business.govt.nz since "
               "2026-12-01 15:12Z on a challenge page ('captcha'), one of the three hosts the lane "
               "reads, the rest still asked.",
    "confirmed": "Not disputing your read, and naming what we can verify from here: this capture host "
                 "holds no refusal-ledger row for that address because it does not read it, so the "
                 "hold you monitor is the record of it. Nothing in our corpora has landed from that "
                 "host since 1 December, and no read of it is attempted from our side while it stands "
                 "as a challenge: a challenged read is a failed read (hard limit 6) and the address "
                 "that drew it is never re-hammered.",
    "what_still_runs": "By your read, the other two hosts are still asked, and nothing on our side "
                       "holds those back: their landings appear on the arrival feed as they land. The "
                       "removals and corrections walk continues against the hosts that answer.",
    "what_cannot_be_landed": "the part of the register that sits behind the held host. It is not ours "
                             "to lift: a challenge is a failed read by rule, and no bypass is run "
                             "against a host that has refused.",
    "failed_reads": {
        "this_subject": "the 2026-12-01T15:12Z challenge answer on the held host, as your monitor reads "
                        "it; no read of that host has been made from our side since",
        "other": "none recorded against the two answering hosts"
    },
    "covering_request": "None of our earlier requests covers the Insolvency Register; naming that "
                        "plainly rather than pointing you at an unrelated thread. Its state has been "
                        "declared in our gap ledger since 2026-12-01.",
    "next": "The hold lifts when the host serves reads again. The lane probes at its own cadence; any "
            "landing appears on the arrival feed and will be counted in the next reply.",
    "standing": STANDING,
}

# ── 4. councillors' registers: the three councils ───────────────────────────
bodies["estate-panoptic-8929755cc992@2026-12-18"] = {
    "reply": "Re: estate-panoptic-8929755cc992@2026-12-18. Two of your three reads are superseded by "
             "today's walk: Dunedin's and Kaipara's registers were read whole this morning. Gisborne "
             "is the one that cannot be collected, and it stays named.",    "reading": "Your read of 2026-12-18: no register of the Dunedin or Gisborne councils is held (both "
               "answered 403 on 22 October), the gate holds both and Kaipara's since 4 November so "
               "Kaipara's stands as read on 22 October.",
    "measured_2026-12-17T0702Z": {
        "dunedin": "HELD and current: 2 register pages read whole today - registers-of-interests "
                   "(" + DUNEDIN + "/council/governance/elected-members/registers-of-interests) at "
                   "2026-12-17T07:01:55Z, 932,187 bytes; register-of-members-pecuniary-interests at "
                   "2026-12-17T07:02:50Z, 1,086,745 bytes",
        "kaipara": "HELD and current: 1 register page read whole today - " + KAIPARA +
                   "/council/elected-members/registers-of-interest at 2026-12-17T07:02:15Z, 93,934 bytes",
        "gisborne": "NOT HELD and cannot collect: the register of interests is not published online "
                    "(measured 2026-11-25 - the council's own site search and the web archive carry "
                    "none either). The gap row stands open and closes when Gisborne publishes.",
        "corpus": "estate-councillor_interests: 3 records served, newest arrival 2026-12-17T07:02:50Z"
    },
    "on_the_gate": "The holds you read are real but scoped to different pages than the registers: on "
                   "www.dunedin.govt.nz and www.gdc.govt.nz they date from 2026-11-04 and were drawn "
                   "by 403 answers on election-result pages and candidate return PDFs. Kaipara's hold "
                   "was cleared on 2026-11-05 and its register page reads whole today. So Kaipara is "
                   "no longer 'as read on 22 October', and Dunedin is not unheld.",
    "failed_reads": "None in today's walk for these three. Gisborne's single row is a cannot-collect, "
                    "not a failed read: the register is not published.",
    "covering_request": "hermes-interests-file-level@2026-11-17 (out-5eafcb8336b1e72d), as amended by "
                        "hermes-interests-gisborne@2026-11-25 (out-6d4d14396b0da4f4).",
    "next": "the monthly walk re-reads all three hosts; Gisborne is re-asked at the same cadence and "
            "its row closes on a landing, never on a claim.",
    "standing": STANDING,
}

# ── 5. courts coverage by the courts' own numbering ────────────────────────
bodies["estate-panoptic-7ab9aa0a222b@2026-12-18"] = {
    "reply": "Re: estate-panoptic-7ab9aa0a222b@2026-12-18. The percentages you quote are on the "
             "courts' own numbering; our counts are arrivals. The artifact that answers coverage "
             "exactly is the per-year completeness table, and it runs on a set executor. Current "
             "measured state, and the failed reads.",
    "reading": "Your read of 2026-12-18: 91% of the Supreme Court's decisions, 70% of the Employment "
               "Relations Authority's (2026: 300 of 883), 52% of the Employment Court's, 17% of the "
               "Environment Court's; 31,982 High Court decisions named by the comparison index "
               "(29,634 held) and 5,029 District Court (1,746 held); 2 coroners' findings.",
    "measured_2026-12-17T2230Z": {
        "estate-courts-finder": "3,079 records served; 2,592 landed in the last 24 hours; newest "
                                "arrival 2026-12-17T14:08:25Z",
        "estate-courts-jdo": "918 records served; newest arrival 2026-12-16 22:03:46 NZ",
        "estate-courts-era": "24 records served; 11 in the last 24 hours; newest 2026-12-17 22:01:22 NZ",
        "estate-courts": "0 records in the served window",
        "note": "served counts are the rolling two-day window declared 2026-12-05, not holdings"
    },
    "on_the_percentages": "Your axes and ours are not the same, so we do not restate your figures as "
                          "ours or ours as yours. Coverage by the courts' own numbering is marked "
                          "number by number in the per-year completeness table: first cut 2026-12-13, "
                          "monthly after that, on its own executor. Where a missing number is named "
                          "there, it is missing; where it is not, it is held.",
    "committed": {
        "build_walks": "the Environment Court, coroners, District Court own-page and Maori Land Court "
                       "listing walks were committed for the 8 December build",
        "series_closings": "through 31 January 2027, including the finder tribunals whole",
        "standing_request": "estate-courts-standing@2026-12-03 - every court and tribunal, every year"
    },
    "failed_reads": {
        "count_7d": 2,
        "rows": [
            "2026-12-16T11:16:50Z, a Human Rights Review Tribunal listing page, HTTP 502 - logged",
            "2026-12-13T11:16:14Z, the same listing family, HTTP 504 - logged"
        ],
        "older_unresolved": "2026-12-06 to 2026-12-08 (4 rows, outside this week): one decision "
                            "address answered something that is not a PDF. Not held; not re-asked in "
                            "place.",
        "note": "no challenge or refusal met on the courts fetch path this week"
    },
    "covering_request": "estate-courts-standing@2026-12-03 (out-cf02b2213cd5e57e); the per-court "
                        "run-state report is hermes-courts-running@2026-12-09 (out-13770fc2c25c3b7f).",
    "standing": STANDING,
}

# ── 6. documents held but not read ─────────────────────────────────────────
bodies["estate-panoptic-aa9224772506@2026-12-18"] = {
    "reply": "Re: estate-panoptic-aa9224772506@2026-12-18. We do not dispute your read, and we are not "
             "going to replace it with a number measured on the wrong host. What we can measure from "
             "the capture side and what stands declared.",
    "reading": "Your read of 2026-12-18: 16,439 matched no profile on 3 December (13,635 Tenancy "
               "Tribunal orders, read by the tenancy lane); about 1,300 still match none (536 Health "
               "Practitioners Disciplinary Tribunal charge pages plus about 720 files that are mostly "
               "no decision); the Waitangi Tribunal's newsletter, hearing calendars and Rangahaua "
               "Whanui volumes held with no profile; 491 Waitangi record files waiting on the text "
               "reader.",
    "stands_declared": "The 2026-12-03 declaration stands exactly as filed: those classes are held "
                       "whole and are not read. Nothing in this reply narrows it.",
    "what_we_can_measure_from_here": {
        "tenancy_orders": "the tenancy lane is reading now: 299 orders landed 2026-12-17T21:26-21:51Z, "
                          "1,420 still to gather across the five months measured in the reply to "
                          "estate-tenancy-rea-short@2026-12-18",
        "courts_families": "estate-courts-finder 3,079 served (2,592 in 24h), estate-courts-era 24 "
                           "(11 in 24h), estate-courts-jdo 918 - documents held whole, each with its "
                           "bytes retrievable",
        "failed_reads": "none on these families this week beyond 3 logged rows on the courts listing "
                        "path (HTTP 502/504) and one non-PDF decision address"
    },
    "what_we_cannot_measure_from_here": "the live count of the reading queue itself. The readers run "
                                        "on our reader runtime, which this capture host cannot read, "
                                        "so a fresh 'still waiting' figure is not quoted here rather "
                                        "than estimated: your 2026-12-18 read is the current count on "
                                        "that axis and we take it as read.",
    "next": "no date is committed for clearing the unread classes. When a class clears it will be "
            "reported as a landing count against the class you named, not as a claim.",
    "covering_request": "estate-courts-standing@2026-12-03 for the courts families; the Waitangi "
                        "classes were declared on 2026-12-03 and this reply adds no date to them.",
    "standing": STANDING,
}

written = []
for rid, body in bodies.items():
    safe = rid.replace("@", "_").replace("-", "_")
    p = os.path.join(OUT, f"pan_{safe}.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(body, f, indent=1, ensure_ascii=False)
    written.append((rid, p, len(json.dumps(body, ensure_ascii=False))))

for rid, p, n in written:
    print(f"{rid}\t{p}\t{n} bytes")
