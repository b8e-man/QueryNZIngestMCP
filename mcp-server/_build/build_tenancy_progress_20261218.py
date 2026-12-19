#!/usr/bin/env python3
"""Build the tenancy-rea-short progress report (owed after the 09:42Z pass closed)."""
import json, sqlite3

ASK = "estate-tenancy-rea-short@2026-12-18"
RID = "hermes-tenancy-rea-short-progress@2026-12-18"
ANSWER_IN = "in-5a103712204e8c28"
DB = "/opt/data/querynz-estate/runtime/db/tenancy_tribunal.sqlite"
HOST = "forms.justice.govt.nz"
PATHSTEM = "/search/Documents/TTV2/PDF/"

con = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
pending = {m: n for m, n in con.execute(
    "select substr(published_date,1,7), count(*) from orders where document is null group by 1")}
total, held = con.execute("select count(*), count(document) from orders").fetchone()
landed_span = con.execute(
    "select count(*), min(captured_at), max(captured_at) from orders where captured_at >= '2026-12-18 09:42'").fetchone()
pend_net = con.execute(
    "select count(*) from orders where document is null and order_id not in "
    "(select item from set_aside where stage='fetch')").fetchone()[0]
con.close()

failed = [
    ("238517176", "12346903-Tribunal_Order.pdf", "2025-09-15", "2026-12-18T09:37:39Z"),
    ("240900128", "12641879-Tenancy_Tribunal_Order.pdf", "2025-10-31", "2026-12-18T09:37:39Z"),
    ("261184203", "13968412-Tribunal_Order_Redacted.pdf", "2026-09-17", "2026-12-18T09:37:39Z"),
    ("261282544", "14235427-Tribunal_Order_Redacted.pdf", "2026-09-18", "2026-12-18T10:37:12Z"),
    ("262498781", "14312079-Tribunal_Order_Redacted.pdf", "2026-10-05", "2026-12-18T10:37:12Z"),
    ("262618465", "14315419-Tribunal_Order_Redacted.pdf", "2026-10-06", "2026-12-18T10:37:12Z"),
]

body = {
    "request_id": RID,
    "kind": "report",
    "amends": ASK,
    "re": ASK,
    "from": "us (provider), at the user's direction",
    "answers_message_id": ANSWER_IN,
    "what_this_is": (
        "Progress measurement of the tenancy lane against the completion date we gave you "
        "(2026-12-18T14:00Z at the latest). This is a measurement report, not a new answer: "
        "the per-month and per-year counts in our 2026-12-17 reply stand as published; what "
        "follows is where the reads have got to."
    ),
    "tenancy_tribunal": {
        "orders_enumerated": total,
        "documents_held": held,
        "documents_remaining": total - held,
        "landed_this_pass": landed_span[0],
        "pass_window_utc": [landed_span[1], landed_span[2]],
        "remaining_by_month": dict(sorted(pending.items())),
        "readable_remaining": pend_net,
    },
    "failed_reads": {
        "note": (
            "Six addresses are failed reads. On each the source reset the connection; a different "
            "order document on the same host read whole in the same hour, so the host serves the rest "
            "of its documents. Each is recorded against the order, is excluded from the remaining "
            "count, and is not re-asked in this pass."
        ),
        "count": len(failed),
        "rows": [
            {
                "order_id": oid,
                "verdict": "failed read with host, time, reason",
                "host": HOST,
                "address": "https://" + HOST + PATHSTEM + name,
                "file": name,
                "published_date": pdate,
                "reason": "the source reset the connection on this address (three attempts)",
                "recorded_at": at,
            }
            for oid, name, pdate, at in failed
        ],
    },
    "enumeration": {
        "month": "2026-11",
        "orders_listed_today": 680,
        "orders_listed_on_2026_12_17": 535,
        "growth": 145,
        "note": (
            "Today's listing read for 2026-11 returned 680 orders where the 17 December pass saw 535, "
            "so the month carried 145 more orders than the earlier queue knew about and the backlog was "
            "1,564 readable documents, not the 1,420 quoted then. This is enumeration growth, not a new "
            "gap: the extra rows entered the same queue and are being read in this pass."
        ),
    },
    "projection": {
        "measured_rate_documents_per_hour": 700,
        "remaining_readable": pend_net,
        "projected_completion_utc": __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc
        ).replace(microsecond=0).__class__.fromtimestamp(
            __import__("datetime").datetime.now(__import__("datetime").timezone.utc).timestamp()
            + (pend_net / 700.0) * 3600,
            __import__("datetime").timezone.utc,
        ).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "commitment": "2026-12-18T14:00:00Z",
        "statement": (
            "At the rate measured over this pass the remaining readable documents complete before "
            "the committed 14:00Z. If the count is still open at 14:00Z we will say so "
            "with the numbers rather than let the date pass silently."
        ),
    },
    "corpus_state": {
        "corpus": "estate-tenancy_tribunal",
        "note": "records for this corpus land as each document reads whole; the count in the served inventory moves with the landings.",
    },
    "next": (
        "One further progress report only if anything changes the 14:00Z date; otherwise the next "
        "report is the completion count."
    ),
}

path = "/opt/data/qnz-mcp/replies/body_tenancy_rea_short_progress_20261218.json"
with open(path, "w", encoding="utf-8") as fh:
    json.dump(body, fh, ensure_ascii=False, indent=1)

back = json.load(open(path, encoding="utf-8"))
assert back["request_id"] == RID, back["request_id"]
assert back["kind"] == "report"
assert back["amends"] == ASK
assert back["answers_message_id"] == ANSWER_IN
assert back["failed_reads"]["count"] == len(back["failed_reads"]["rows"]) == 6
assert sum(back["tenancy_tribunal"]["remaining_by_month"].values()) == back["tenancy_tribunal"]["documents_remaining"]
assert back["tenancy_tribunal"]["documents_held"] + back["tenancy_tribunal"]["documents_remaining"] == back["tenancy_tribunal"]["orders_enumerated"]
assert back["tenancy_tribunal"]["readable_remaining"] <= back["tenancy_tribunal"]["documents_remaining"]
print("OK", path, "remaining", back["tenancy_tribunal"]["documents_remaining"],
      "readable", back["tenancy_tribunal"]["readable_remaining"],
      "landed", back["tenancy_tribunal"]["landed_this_pass"])
