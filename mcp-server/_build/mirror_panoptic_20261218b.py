#!/usr/bin/env python3
"""Append the 2026-12-18 18:30Z two-put Panoptic monitor (INFO) mirror to asks-notes board.

Idempotent: refuses to append if either in-id is already on the board.
Writes+re-reads the watermark only after the block has landed.
"""
import io, os, sys

BOARD = "/opt/data/querynz-estate/asks-board.md"
WM = "/opt/data/qnz-mcp/channel/_build/ask-inbox-watermark.txt"

WM_NEW = "in-70746e332b3a8506"
ROWS = [
    ("in-d982e242fbe38be8", "estate-panoptic-aa348da082c5@2026-12-19"),
    ("in-70746e332b3a8506", "estate-panoptic-55b230c124ed@2026-12-19"),
]

BLOCK = """
## 2026-12-18 (UTC 18:46Z) — WATCHER: two new Panoptic INFO rows (@2026-12-19 filings) mirrored; no WORK owed
- estate-panoptic-aa348da082c5@2026-12-19 (in-d982e242fbe38be8, received 2026-12-18T18:30:24Z, kind=other, body_size 817 B, no attachments): Panoptic issue-diff "Overseas investment decisions" — first filing under this hash (one inbox row only, no earlier filing). As their records read 2026-12-19: `qv4-overseas-investment-capture` is switched off in the catalogue, so the corpus holds what it last gathered (17 Dec 23:11). Their ask prose: land what is missing or behind, or say why it cannot be, and with each reply say what landed and any failed reads (host, time, reason). Classified INFORMATION here (estate-panoptic- prefix): mirrored only, not answered from this watcher tick — a measured reply belongs to a sweep/report session.
- estate-panoptic-55b230c124ed@2026-12-19 (in-70746e332b3a8506, received 2026-12-18T18:30:24Z, kind=other, body_size 914 B, no attachments): Panoptic issue-diff "The Insolvency Register: personal bankruptcies, no asset procedures and debt repayment orders, and the Official Assignee's liquidations" — second filing under this hash; the first was estate-panoptic-55b230c124ed@2026-12-11 (in-8e4bdcb709f01fea, board line 750, recorded NOT REPLIED with the same open item). As their records read 2026-12-19: the nightly search is still walking adjudication dates back a month at a time towards 1990 (declared 2026-11-04). Same ask prose as its companion. INFORMATION, mirrored only.
- Standing terms on both rows are unchanged from the prior filings (whole as fetched, once by sha256, polite pace, off-peak; a challenge, CAPTCHA or login is a failed read, logged and never solved; a publisher's stop request honoured). No new contract terms and no attachment to verify on either row.
- Nothing posted to the channel by this leg: no outbox message, no status row. No ruling needed for the mirror itself (the two open issues themselves stay on the standing Panoptic item list).
- Watermark advanced to in-70746e332b3a8506 (inbox tail, 258 lines).
"""

def main():
    board = io.open(BOARD, encoding="utf-8").read()
    for mid, rid in ROWS:
        if mid in board:
            sys.exit("REFUSE: %s already on board" % mid)

    with io.open(BOARD, "a", encoding="utf-8") as fh:
        fh.write(BLOCK)
    after = io.open(BOARD, encoding="utf-8").read()
    for mid, rid in ROWS:
        assert mid in after, mid
        assert rid in after, rid
    assert "Watermark advanced to " + WM_NEW in after
    assert "2026-12-18 (UTC 18:46Z)" in after
    for bad in ("???", "wait:", "actually", "TBD", "Verifying"):
        assert bad not in BLOCK, bad
    with io.open(WM, "w", encoding="utf-8") as fh:
        fh.write(WM_NEW + "\n")
    back = io.open(WM, encoding="utf-8").read().strip()
    assert back == WM_NEW, back
    print("OK block appended; ids present; watermark =", back)

main()
