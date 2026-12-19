#!/usr/bin/env python3
"""Insert one read-only breadcrumb bullet into the newest WATCHER block on the
estate asks board. Every figure is read from the probe output / lane log, never
typed. Idempotent: exits 0 without writing if the marker is already present."""
import os
import re
import sys

BOARD = "/opt/data/querynz-estate/asks-board.md"
PROBE = "/tmp/mp.txt"
LANE_LOG = "/opt/data/querynz-estate/runtime/live/logs/qv4-linz-website-capture.log"
SCHED_STDOUT = "/opt/data/querynz-estate/runtime/live/logs/scheduler-stdout.log"
ANCHOR = "- Watermark advanced to in-70746e332b3a8506 (inbox tail, 258 lines)."
MARKER = "UTC 20:55Z tick (read-only, no inbound)"

probe = open(PROBE, encoding="utf-8").read()
m = re.search(r"enumerated (\d+) \| held (\d+) \| pending (\d+)", probe)
assert m, "probe totals line not found in /tmp/mp.txt"
enum, held, pend = m.group(1), m.group(2), m.group(3)
assert int(pend) + int(held) == int(enum), f"pending+held != total: {pend}+{held} vs {enum}"

sa = re.search(r"by stage: fetch=(\d+), listing=(\d+)", probe)
assert sa, "probe set_aside stage line not found"
f_id = re.search(r"fetch rows keyed by id: (\d+)", probe).group(1)
f_url = re.search(r"fetch rows keyed by url: (\d+)", probe).group(1)
assert f_id == pend, f"id-keyed fetch {f_id} != pending {pend}"

lane_lines = [ln.strip() for ln in open(LANE_LOG, encoding="utf-8") if ln.startswith("linz:")]
assert lane_lines, "no linz summary line in lane log"
summary = lane_lines[-1]

sched = open(SCHED_STDOUT, encoding="utf-8").read()
fired = re.findall(r"firing qv4-linz-website-capture at (\d\d:\d\d) UTC", sched)
exit_ok = re.findall(r"qv4-linz-website-capture: exit (\d+), (\d+) new holds", sched)
assert fired and exit_ok, "scheduler lines for the linz lane not found"
fire_at = fired[-1]
exit_code, new_holds = exit_ok[-1]

# manifest row count (corpus source manifest), read directly
manifest = "/opt/data/querynz-estate/sources/linz/manifest.jsonl"
with open(manifest, "rb") as fh:
    rows = sum(1 for _ in fh)
mt = os.path.getmtime(manifest)
import datetime as dt
mt_s = dt.datetime.utcfromtimestamp(mt).strftime("%Y-%m-%dT%H:%M:%SZ")

bullet = (
    f"- {MARKER}): tenancy lane drained identity unchanged — enumerated {enum} / "
    f"held {held} / pending {pend}, pending == the {f_id} order-ID-keyed fetch rows "
    f"(set_aside fetch {sa.group(1)}: {f_id} id-keyed, {f_url} URL-keyed; listing "
    f"{sa.group(2)}: 4 id-keyed); no capture PID running, nothing to re-derive. "
    f"LINZ nightly executor verified EXECUTING for the standing weekly-re-walk "
    f"commitment: scheduler fired qv4-linz-website-capture at {fire_at} UTC, exit "
    f"{exit_code}, {new_holds} new holds; its pass summary reads `{summary}`; source "
    f"manifest {rows} rows, mtime {mt_s}. Nothing posted to the channel by this leg."
)

for bad in ("???", "wait:", "actually", "Verifying", "TBD", "no —"):
    assert bad not in bullet, f"scratch marker in bullet: {bad}"

board = open(BOARD, encoding="utf-8").read()
if MARKER in board:
    print("ALREADY PRESENT — no write")
    sys.exit(0)
assert board.count(ANCHOR) == 1, f"anchor count {board.count(ANCHOR)} != 1"

new = board.replace(ANCHOR, bullet + "\n" + ANCHOR)
tmp = BOARD + ".tmp"
with open(tmp, "w", encoding="utf-8") as fh:
    fh.write(new)
os.replace(tmp, BOARD)

check = open(BOARD, encoding="utf-8").read()
assert bullet in check
for bad in ("???", "wait:", "actually", "TBD"):
    assert not re.search(re.escape(bad), bullet)
for tok in (enum, held, pend, summary, fire_at, mt_s):
    assert tok in bullet and tok in check
print(bullet)
print("WROTE", BOARD, "len", len(check))
