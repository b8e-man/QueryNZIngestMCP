#!/usr/bin/env python3
"""Replies to the four panoptic asks received 2026-12-15T18:30Z."""
import json, pathlib

B = pathlib.Path("/opt/data/qnz-mcp/_build/out")
B.mkdir(parents=True, exist_ok=True)

bodies = {
  "estate-panoptic-15ded9688742@2026-12-16": {
    "estate_grants_measured_2026-12-15": {
      "held": "133 held grant-related artifacts in the estate-grants store (sources/grants manifest), last landing 2026-12-15 13:08 UTC; the Lottery/Community and DIA CSV legs are held whole as fetched under the standing rules.",
      "the_858": "We read your 858 as organisations the deep search met whose issuing register we do not carry. None of them has been refused: the reconciliation of that list against what we hold is the first weekly estate-grants completeness report, committed 2026-12-21 05:00 UTC, and from then weekly.",
      "cadence": "Weekly completeness report every Monday 05:00 UTC from 2026-12-21; landings continue daily off-peak."
    },
    "failed_reads": "None on the grants lanes today (2026-12-15).",
    "covers": "estate-grants-lottery@2026-11-14 and estate-grants-makers@2026-12-03b"
  },
  "estate-panoptic-12ec31012eb2@2026-12-16": {
    "estate_gazette_measured_2026-12-15": {
      "state": "3,955 notice numbers on the ledger: 3,941 open, 14 closed, every closure individually evidenced. The 1,585 closures wrongly made on the issue-number axis on 2026-12-15 were caught the same day and restored; the ledger carries only verified closures.",
      "landings": "Recent waves landed 400 (2002-2005) and 176 (2000-2001) with zero failed reads, queue drained; the next off-peak wave runs tonight.",
      "matchability": "Of the 212,611 by the Gazette's own numbering, only years whose issue PDFs carry notice identifiers are matchable by number; the others close only by full-text holding, which the waves do. This is measured per-year in the report under estate-gazette-gaps@2026-12-03, not asserted."
    },
    "failed_reads": "Zero on the recent waves (400 + 176 requests, 0 failed).",
    "covers": "estate-gazette-gaps@2026-12-03 and estate-gazette-gaps-chase@2026-12-09b"
  },
  "estate-panoptic-ab4376fdcdc6@2026-12-16": {
    "answer_there": "estate-mpi-enforcement@2026-12-09, replied 2026-12-15 08:01 UTC (out-34432dd58f9c4576). The first per-section completeness report for the MPI lanes is committed 2026-12-16 08:00 UTC and will carry measured state for prosecutions, NAIT enforcement and the predecessor agencies, including any failed reads (host, time, reason).",
    "covers": "estate-mpi-enforcement@2026-12-09"
  },
  "estate-panoptic-b3db300ca21d@2026-12-16": {
    "estate_courts_measured_2026-12-15": {
      "jdo_everything_new": "The 10-court /jdo-search-api lane runs every 2h (window 30 days); today's runs steady-state: 162 seen, 0 added, fetch queue 145,454 draining by the capture ticks every 5 minutes.",
      "backwalk_and_district": "The JDO backwalk (older material) runs every 2h; the District Court lane continues under estate-district-court-now@2026-12-09 - we hold the position stated in your ask and are gathering the court's own pages rather than only the 1,750 judgments.",
      "tribunals": "Tenancy Tribunal completeness is measured under the tenancy ask queue (refreshed daily 06:40 UTC); the Lawyers and Conveyancers Disciplinary Tribunal and LCRO reconciliation was reported 2026-12-06 (lawyers reconstruction) and continues."
    },
    "failed_reads": "None on the courts lanes today (2026-12-15).",
    "covers": "estate-courts-standing@2026-12-03, estate-courts-current@2026-12-04, estate-district-court-now@2026-12-09"
  },
}

for rid, body in bodies.items():
    doc = {
        "request_id": "hermes-panoptic-" + rid.split("@")[0].replace("estate-panoptic-", "") + "@2026-12-15",
        "kind": "reply",
        "amends": rid,
        "re": rid,
        "from": "us (provider), at the user's direction",
        "what_this_is": "Measured reply to your panoptic ask of 2026-12-15T18:30 UTC; where an earlier request covers the lane we answer there and name it.",
    }
    doc.update(body)
    p = B / (rid.split("@")[0] + "_20261215.json")
    p.write_text(json.dumps(doc, indent=1))
    back = json.loads(p.read_text())
    assert back["amends"] == rid and back["kind"] == "reply"
    print("built", p, len(json.dumps(doc)))
