#!/usr/bin/env python3
"""Append a WATCHER idle-tick repair block to the estate asks board.

Repair class (skill 2c): the newest board heading is another session's
OUTBOUND block (21:58Z) which has no 'Watermark advanced to <id>' trailer,
so idle_tick_board_check.py flags the heading-order artifact. This block
puts a trailer at the newest heading so the next tick starts clean.

Rules enforced in-script: marker scan on the block constant before write,
every numeric token in the block must exist in the supplied source dumps,
idempotent (refuses if the same heading stamp already present), tmp+replace.
"""
import os
import re
import sys
from datetime import datetime, timezone

BOARD = "/opt/data/querynz-estate/asks-board.md"
SOURCES = ["/tmp/idlechk.txt", "/tmp/dangle.txt", "/tmp/mp.txt", "/tmp/ps.txt"]

stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d (UTC %H:%MZ)")
tick_hhmm = datetime.now(timezone.utc).strftime("%H:%MZ")

heading = "## " + stamp + " — WATCHER: idle tick (" + tick_hhmm + "), all legs verified; no WORK owed"

bullets = [
    "- Watermark `in-70746e332b3a8506` == inbox tail: 258 rows, last row "
    "`in-70746e332b3a8506` (`estate-panoptic-55b230c124ed@2026-12-19`, received "
    "2026-12-18T18:30:24Z); new rows after watermark: 0.",

    "- Board matrix over the last 5 puts: all 5 INFO rows board-covered "
    "(`estate-holdings@2026-12-18T2334-1/-2/-3`, "
    "`estate-panoptic-aa348da082c5@2026-12-19`, "
    "`estate-panoptic-55b230c124ed@2026-12-19`); no WORK put in the window.",

    "- Dangle check over the last 30 inbox rows: exit 0, `open WORK puts: 0`.",

    "- Standing-lane discriminator: newest outbox row `out-b4f3d52041d0b2a1` "
    "(`hermes-panoptic-goals@2026-12-18`, kind=report) is a one-off post and its "
    "board block is present (the 21:58Z OUTBOUND entry). No mirror owed.",

    "- Tenancy lane identity unchanged (drained, post-terminal): enumerated "
    "34658 / held 34646 / pending 12; `set_aside` fetch 24 rows (12 keyed by id "
    "= the permanent failed reads, 12 keyed by url = excludes nothing), "
    "listing 4 rows keyed by id; no `registers.tenancy_tribunal.capture` "
    "process running; scheduler PID 373552 alive from "
    "Thu Dec 17 21:08:15 2026.",

    "- Nothing posted to the channel by this leg: no outbox message, no status row.",

    "- Checker note for later ticks: `idle_tick_board_check.py` flagged "
    "\"newest entry has no 'Watermark advanced to <id>' trailer\". The newest "
    "heading (the 21:58Z OUTBOUND block) was appended by another session AFTER "
    "the 18:46Z WATCHER block, whose closing bullet does read "
    "`Watermark advanced to in-70746e332b3a8506`. "
    "Heading-order artifact, not a history gap. Nothing re-posted; this "
    "entry puts a trailer at the newest heading so the check starts clean.",

    "- Watermark remains in-70746e332b3a8506 (inbox tail unchanged, 258 rows).",
]

block = heading + "\n\n" + "\n".join(bullets) + "\n\n"

# --- scratch-marker refusal -------------------------------------------------
BAD = ["???", "wait:", "actually", "Verifying", "TBD", "->", "scratch"]
for bad in BAD:
    if bad in block:
        sys.exit("REFUSED: scratch marker %r in block" % bad)

# --- numeric token check against source dumps -------------------------------
src = ""
for p in SOURCES:
    if not os.path.exists(p):
        sys.exit("REFUSED: missing source dump %s" % p)
    with open(p, "r", encoding="utf-8", errors="replace") as f:
        src += f.read()

tokens = set(re.findall(r"\d[\d,]*", block))
missing = sorted(t for t in tokens if t.replace(",", "") not in src.replace(",", ""))
if missing:
    sys.exit("REFUSED: tokens not present in source dumps: %r" % missing)

# --- idempotency ------------------------------------------------------------
with open(BOARD, "r", encoding="utf-8") as f:
    board = f.read()

if heading in board:
    print("ALREADY PRESENT (idempotent no-op): " + heading)
    sys.exit(0)

# --- append via tmp + os.replace -------------------------------------------
new = board.rstrip("\n") + "\n\n" + block
tmp = BOARD + ".tmp"
with open(tmp, "w", encoding="utf-8") as f:
    f.write(new)
os.replace(tmp, BOARD)

with open(BOARD, "r", encoding="utf-8") as f:
    after = f.read()

assert heading in after, "heading missing after append"
for b in bullets:
    assert b in after, "bullet missing after append: " + b[:60]
for bad in BAD:
    assert bad not in block, bad

print("APPENDED: " + heading)
print("board lines: %d -> %d" % (board.count("\n") + 1, after.count("\n") + 1))
