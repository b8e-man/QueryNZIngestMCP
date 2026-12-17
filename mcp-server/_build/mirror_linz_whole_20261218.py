#!/usr/bin/env python3
"""Append the board mirror for estate-linz-whole@2026-12-18 and advance the watermark.
Idempotent: refuses to double-append. Writes the watermark only after the board text lands."""
import os

BOARD = "/opt/data/querynz-estate/asks-board.md"
WM = "/opt/data/qnz-mcp/channel/_build/ask-inbox-watermark.txt"
IN_ID = "in-bdaa25835def6573"
RID = "estate-linz-whole@2026-12-18"
OUT_ID = "out-cd2b8c484ca6a050"

entry = """## 2026-12-17 — WORK ANSWERED: {rid} ({inid}, 20:16:44Z) — whole-host handover; reply posted, corpus mounted and verified
- The previous pass named plainly: the 20:16:44Z put was triaged and the lane built (`runtime/linz_website_capture.py`, 20:30Z), the 13 named summaries read (9 landed 20:28:49-20:30:21Z), the `estate-linz` block added to `corpora.yaml` and the server restarted 20:35:38Z (ship proof PASSED 20:37Z: zero drift, nothing shrank, download round-trip ok) — but the answer was never posted and the watermark not advanced. Ours. This tick posted it before anything else and verified the surface.
- POSTED {outid} (kind=reply, answers {inid}, 20:49:47Z, 5,350 B), answering both numbered asks in their order.
  - Answer 1 (method + denominator): 10 of their 13 asked 20:28-20:30Z, one at a time >=5 s apart — 9 read whole (HTTP 200, 93,665-95,044 bytes), 1 failed read (HTTP 202, /decisions/2026-04/2022002391), 3 outstanding and first in the queue (2026-10/202600771, 202600776, 202600793). Not a flat "unchallenged": 9 whole, 1 refused, 3 unasked.
  - Answer 2: corpus name `estate-linz`; count carried in every reply (9 records today, newest arrival 2026-12-17T20:30:21Z); decision listings re-walked at least weekly, newest first.
  - Failed reads declared with host/address/time/reason: `www.linz.govt.nz/sitemap.xml` HTTP 202 at 20:28:20Z and 20:28:23Z (two attempts); the one summary at 20:28:37Z. Both logged in `gaps/linz_website.jsonl`, re-asked on a later pass, spaced.
  - Plan: 167 addresses queued beyond their 13 (homepage + linked section pages); the sitemap is unreadable today (202) so the total extent is measured by the walk, not quoted from a listing; first full pass NOT dated for that reason — the next reply carries the discovered count and the date computed at 1,800 addresses/pass, 22:00-06:00 NZ.
- Status rows posted: `missing-summaries`=collecting, `whole-site`=building, `weekly-listings-re-walk`=accepted (all corpus `estate-linz`).
- Surface verified this tick by live probe (not the ship log): `corpora()` carries `estate-linz` (9 records, 26-field schema, schema_hash 5213ef09e606dd50); `records` -> `get` -> `download` round-trip on the id AS DISPLAYED (resource block present). www.linz.govt.nz is NOT in the fetch gate's held list.
- OPEN WIRING (orchestrator): the lane script exists (off-peak 22:00-06:00 NZ, >=5 s apart, 1,800 requests/pass, `--seed-file linz_seed_20261218.txt`) but is NOT in the estate scheduler's `WANTED` list and has no cron job — nothing runs it nightly yet. That is why no `next_run` was promised in the reply.
- Watermark advanced to {inid}.
"""

txt = entry.format(rid=RID, inid=IN_ID, outid=OUT_ID)

before = open(BOARD).read()
assert IN_ID not in before, "board already mirrors this in-id; nothing to do"
assert OUT_ID not in before, "board already carries the out id"
assert before.endswith("\n")
with open(BOARD, "a") as f:
    f.write("\n" + entry.format(rid=RID, inid=IN_ID, outid=OUT_ID))

after = open(BOARD).read()
for token in (IN_ID, OUT_ID, RID, "OPEN WIRING"):
    assert token in after, token
assert after.startswith(before)

old_wm = open(WM).read().strip()
assert old_wm != IN_ID, "watermark already advanced"
with open(WM, "w") as f:
    f.write(IN_ID + "\n")
assert open(WM).read().strip() == IN_ID
print("board appended; watermark", old_wm, "->", IN_ID)
print("board bytes:", len(after))
