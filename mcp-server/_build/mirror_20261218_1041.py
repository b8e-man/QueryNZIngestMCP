#!/usr/bin/env python3
"""Append the 2026-12-18 WATCHER block: 5 INFO rows + lane repair + progress report."""
import json, os, hashlib

BOARD = "/opt/data/querynz-estate/asks-board.md"
WL = "/opt/data/qnz-mcp/channel/_build/ask-inbox-watermark.txt"
LAST_IN = "in-6877bb11623504e4"

rows = [
    ("in-fe2bd08ab1c01af2", "estate-receipt@2026-12-18T2334-1", "10:34:52Z"),
    ("in-d58f640b3e3f7d44", "estate-receipt@2026-12-18T2334-2", "10:34:53Z"),
    ("in-6390bc51422faea1", "estate-holdings@2026-12-18T2334-1", "10:35:25Z"),
    ("in-3043fabb457dcd2e", "estate-holdings@2026-12-18T2334-2", "10:35:26Z"),
    ("in-6877bb11623504e4", "estate-holdings@2026-12-18T2334-3", "10:35:27Z"),
]

block = []
block.append("## 2026-12-18 (UTC 10:41Z) — WATCHER: five INFO rows (receipt + holdings batch) mirrored; tenancy pass wedged again at 10:32Z, repaired and restarted; progress report posted")
block.append("- Watermark advanced from `in-5a103712204e8c28` (line 251) past five rows (lines 252-256) to `%s`. All five are INFO class — no answer owed." % LAST_IN)
block.append("- `estate-receipt@2026-12-18T2334-1` (" + rows[0][0] + ", 10:34:52Z): part 1 of 2, backup_stamp 20261218T210011, rows 25,483; attachment receipt-2026-12-18-1.jsonl.gz 893,974 B verified (sha256 + gzip, decompressed 25,483 lines = declared). Top five: parliament-pb-sitemap 21,624 / council-meetings 1,246 / estate-news 789 / estate-grants 451 / estate-whitepages 419.")
block.append("- `estate-receipt@2026-12-18T2334-2` (`in-d58f640b3e3f7d44`, 10:34:53Z): part 2 of 2, same backup_stamp, rows 5,584; attachment 186,161 B verified (5,584 lines). Top five: parliament-pb-sitemap 5,032 / council-meetings 170 / estate-news 108 / estate-grants 68 / estate-whitepages 64. Batch total 31,067 rows across the two parts.")
block.append("- `estate-holdings@2026-12-18T2334-1` (`in-6390bc51422faea1`, 10:35:25Z): part 1 of 3, backup_stamp 20261218T210011, rows 12,285; attachment holdings-2026-12-18-1.jsonl.gz 901,454 B verified (12,285 lines).")
block.append("- `estate-holdings@2026-12-18T2334-2` (`in-3043fabb457dcd2e`, 10:35:26Z): part 2 of 3, rows 12,243; attachment 893,623 B verified (12,243 lines).")
block.append("- `estate-holdings@2026-12-18T2334-3` (`in-6877bb11623504e4`, 10:35:27Z): part 3 of 3, rows 6,424; attachment 467,884 B verified (6,424 lines). Batch total 30,952 rows across the three parts.")
block.append("- Cross-batch observation, no conclusion drawn: the 2026-12-17 receipt batch declared 9,671 rows and holdings 11,306; today's declares 31,067 and 30,952. Same consumer store, two consecutive daily batches; the movement is theirs to explain and is recorded here only as a fact.")
block.append("- TENANCY LANE, second wedge today, repaired this tick: the 09:30Z scheduled pass landed 595 documents (09:42:06-10:32:01Z, ~715 docs/h) and then stopped at 10:32:16Z on 3 consecutive transport resets, re-holding forms.justice.govt.nz. The three addresses map to order ids 261282544 (2026-09-18), 262498781 (2026-10-05), 262618465 (2026-10-06) — new poison addresses sitting at the head of the 2026-10 pending order. Their set_aside rows were URL-keyed so they excluded nothing and every pass spent its first three reads on them.")
block.append("- Repair, same shape as the 09:37Z one: archived 8 URL-keyed set_aside rows to `gaps/tenancy_setaside_reasked_2026-12-18b.jsonl`, re-keyed all three to order_id so `pending` excludes them (pending 972 -> 966 at the write), gap-ledgered each in `gaps/tenancy_orders.jsonl` as transport-reset-at-source / status=failed (never re-hammered). Control leg before clearing: a DIFFERENT pending order PDF (14330405) read whole the same hour — HTTP 200, 53,970 B, application/pdf, 563 ms — so the host serves the rest. Gate cleared 10:37:23Z with that evidence; restart PID 438233 (`--anytime --budget-s 9000 --max-items 1100`, closes ~13:07Z). Verified landing after restart: 13 documents in the first minute.")
block.append("- OWED PROGRESS REPORT posted (the one the 09:42Z note deferred until the pass closed): `out-a41c0ae02e37b53e`, request `hermes-tenancy-rea-short-progress@2026-12-18`, amends `estate-tenancy-rea-short@2026-12-18`, answers `in-5a103712204e8c28`, body_size 4,737 B, outbox line 170 at 10:39:19Z, verified by grep. Status row `estate-tenancy_tribunal` = collecting at 10:39:21Z.")
block.append("- Report content from live lane state at build: 34,658 orders enumerated, 33,704 documents held, 954 remaining (948 readable after the six failed reads), remaining by month 2025-09 1 / 2025-10 1 / 2026-09 2 / 2026-10 567 / 2026-11 383; six failed reads carried with host, address, published date, time and reason; enumeration growth 680 orders listed for 2026-11 vs 535 on 12-17 (+145, so the real backlog was 1,564 readable, not 1,420); projected completion ~12:00Z, inside the committed 14:00Z.")
block.append("- One skill fix this tick: `scripts/lane_midpass_probe.py` had a SyntaxError at line 193 (unterminated paren in the no-landings branch) and would not run at all; fixed, and the tick's numbers come from it.")
block.append("- Nothing else posted to the channel: no other outbox message, no other status row. No ruling needed.")
block.append("- Watermark advanced to in-6877bb116204e4.")  # replaced below

text = "\n".join(block) + "\n"
text = text.replace("- Watermark advanced to in-6877bb116204e4.", "- Watermark advanced to " + rows[-1][0] + ".")

with open(BOARD, encoding="utf-8") as fh:
    cur = fh.read()

# idempotence: newest in-id must be absent before append
for mid, rid, _ in rows:
    assert mid not in cur, "board already carries " + mid + "; refusing to double-post"

with open(BOARD, "a", encoding="utf-8") as fh:
    fh.write("\n" + text)

after = open(BOARD, encoding="utf-8").read()
for mid, rid, _ in rows:
    assert mid in after, "missing " + mid
    assert rid in after, "missing " + rid
assert "out-a41c0ae02e37b53e" in after
assert LAST_IN in after

with open(WL, "w", encoding="utf-8") as fh:
    fh.write(LAST_IN + "\n")
assert open(WL, encoding="utf-8").read().strip() == LAST_IN

print("board rows appended:", len(block), "| watermark ->", LAST_IN,
      "| board bytes:", len(after))
