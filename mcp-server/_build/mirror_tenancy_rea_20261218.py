"""Append the watcher's mirror block for estate-tenancy-rea-short@2026-12-18.

Idempotent + self-verifying: refuses to append twice, asserts every id lands,
writes and re-reads the watermark in the same run.
"""
import json
import os

BOARD = "/opt/data/querynz-estate/asks-board.md"
BLOCK = "/tmp/board_block_tenance.txt"
WM = "/opt/data/qnz-mcp/channel/_build/ask-inbox-watermark.txt"
IN_ID = "in-5a103712204e8c28"
RID = "estate-tenancy-rea-short@2026-12-18"
OUT_ID = "out-d2529a5b6f7e87ef"
ASK_SHA = "29b6de6614d6de541d3f7aceaa446ff308952c1eeb69b8fa8a309f1f001c64b0"

board = open(BOARD, encoding="utf-8").read()
block = open(BLOCK, encoding="utf-8").read().rstrip() + "\n"

if IN_ID in board or OUT_ID in board:
    raise SystemExit("already mirrored: refusing a second append")

need = [IN_ID, RID, OUT_ID, ASK_SHA[:0] or "hermes-tenancy-rea-short@2026-12-18",
        "1,420", "2026-12-18T14:00Z"]
missing = [n for n in need if n not in block]
assert not missing, ("block is missing facts", missing)

with open(BOARD, "a", encoding="utf-8") as f:
    f.write("\n" + block)

after = open(BOARD, encoding="utf-8").read()
assert after.count(OUT_ID) == 1, after.count(OUT_ID)
assert after.count(IN_ID) == 1
for rid in ("hermes-tenancy-rea-short@2026-12-18", RID):
    assert rid in after, rid
assert after.endswith("Watermark advanced to " + IN_ID + ".\n"), repr(after[-90:])

with open(WM, "w", encoding="utf-8") as f:
    f.write(IN_ID + "\n")
assert open(WM, encoding="utf-8").read().strip() == IN_ID

print("board appended:", os.path.getsize(BOARD), "bytes")
print("watermark:", open(WM).read().strip())
print("outbox answers in-id:", OUT_ID)
