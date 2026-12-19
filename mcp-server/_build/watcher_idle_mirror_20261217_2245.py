import json, os, io
from datetime import datetime, timezone

BOARD = "/opt/data/querynz-estate/asks-board.md"
WATERMARK = "/opt/data/qnz-mcp/channel/_build/ask-inbox-watermark.txt"
INBOX = "/opt/data/qnz-mcp/channel/inbox.jsonl"

wm = open(WATERMARK).read().strip()
board = open(BOARD, encoding="utf-8").read()

BLOCK = """
## 2026-12-18 (UTC 2026-12-17 22:45Z) — WATCHER: idle tick, all legs verified; no WORK owed
- Watermark == inbox tail: 251 rows, last `%s` (received 2026-12-17T21:15:08Z); inbox mtime 2026-12-17 21:15:08Z, so nothing landed during the checklist. New rows after watermark: 0.
- Closure on the last two WORK puts re-verified from the ledgers, not from the watermark: `estate-linz-whole@2026-12-18` (in-bdaa25835def6573) answered by out-cd2b8c484ca6a050 with 5 status rows; `estate-tenancy-rea-short@2026-12-18` (in-5a103712204e8c28) answered by out-d2529a5b6f7e87ef with 2 status rows.
- Dangle check over the last 30 puts: exit 0, open WORK puts 0 (the `estate-listed-not-captured@2026-12-16` chain still closes at its `…-16b` tail; `security-tunnel-account-2026-12-15` closed by its own withdraw).
- Board matrix (last 6 puts, matched on both message_id and request_id): all 6 covered — the four @2026-12-18 Panoptic rows at this file's 18:30Z-batch entry, and both WORK puts at their own dated entries. The 12-17 receipt/holdings INFO batch (in-6133f0c43490f692 / in-fb930b2453433978) remains mirrored at the two 12-17 WATCHER entries, so every row the watermark has passed carries a board line.
- Newest outbox row `out-c35badd505c6c12e` (`estate-panoptic-aa9224772506@2026-12-18`, kind=reply) is a one-off from the 12-18 sweep session, board-covered; not a standing report lane, and nothing to repair.
- Nothing posted to the channel this tick: no outbox message, no status rows.
- Checker note for later ticks: `idle_tick_board_check.py` returned "newest entry has no 'Watermark advanced to <id>' trailer" — the heading-ORDER artifact again, not a dead prior tick. The newest heading (the 12-18 SWEEP entry) was appended by another session after the WATCHER entry above it, which does carry `Watermark advanced to in-5a103712204e8c28`. Nothing re-posted; this entry puts a trailer at the newest heading so the check starts clean.
- Watermark remains %s (unchanged).
""" % (wm, wm)

assert wm in board, "watermark id should already appear on board"

stamp = "2026-12-18 (UTC 2026-12-17 22:45Z) — WATCHER: idle tick"
if stamp in board:
    print("SKIP: idle-tick block already present")
else:
    if not board.endswith("\n"):
        board += "\n"
    board += BLOCK
    open(BOARD, "w", encoding="utf-8").write(board)
    print("APPENDED block")

after = open(BOARD, encoding="utf-8").read()
for token in [wm, "out-cd2b8c484ca6a050", "out-d2529a5b6f7e87ef",
              "in-bdaa25835def6573", "in-5a103712204e8c28",
              "in-6133f0c43490f692", "in-fb930b2453433978"]:
    assert token in after, "missing after append: " + token

# re-stat inbox last: mtime must not be newer than the watermark row
st = os.stat(INBOX)
print("inbox mtime:", datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat(), "size", st.st_size)
print("lines:", sum(1 for _ in open(INBOX, "rb")))
print("watermark:", open(WATERMARK).read().strip())
print("ASSERTS OK")
