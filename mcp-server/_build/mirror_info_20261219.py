#!/usr/bin/env python3
"""Append the 2026-12-19 receipt+holdings INFO mirror block to asks-board.md.
Gates: scratch-marker refusal, numeric-token presence in source dumps,
idempotency (in-ids absent before / present after), watermark write+readback.
"""
import os, re, sys, tempfile

BOARD = "/opt/data/querynz-estate/asks-board.md"
WM = "/opt/data/qnz-mcp/channel/_build/ask-inbox-watermark.txt"
SOURCES = ["/tmp/attach.txt", "/tmp/mp.txt", "/tmp/dangle.txt", "/tmp/now.txt"]

IN_RECEIPT = "in-ece838500729ddcd"
IN_HOLD = "in-69a5f0031644eba6"
RID_RECEIPT = "estate-receipt@2026-12-19T2331-1"
RID_HOLD = "estate-holdings@2026-12-19T2331-1"

BLOCK = f"""
## 2026-12-19 (UTC 10:39Z) — WATCHER: receipt + holdings batch (INFO) mirrored; no WORK owed

- {RID_RECEIPT} ({IN_RECEIPT}, 10:33Z): receipt, part 1 of 1, backup_stamp 20261218T210011, rows 1081, single corpus — by_corpus council-meetings: 1081. Attachment receipt-2026-12-19-1.jsonl.gz, 17185 B, verified on disk (sha256 + size + gzip magic ok, decompressed lines 1081 = declared rows). Body note carried verbatim: updated_at is null — a stored version of a record is covered when its updated_at is no later than held_since (we took it then or after).
- {RID_HOLD} ({IN_HOLD}, 10:33Z): holdings, part 1 of 1, backup_stamp 20261218T210011, rows 1082. Attachment holdings-2026-12-19-1.jsonl.gz, 57968 B, verified on disk (sha256 + size + gzip magic ok, decompressed lines 1082 = declared rows). No per-corpus map in this body.
- Observation only, no conclusion drawn: this batch is single-corpus (council-meetings) at 1081 receipt rows / 1082 holdings rows, a narrower shape than earlier multi-corpus batches on this channel. Cross-batch movement is the consumer's own store arithmetic; nothing diagnosed from our side.
- Both rows are INFO class (estate-receipt@ / estate-holdings@ prefixes) — mirrored only, no reply owed, no status row.
- Standing lane (leg-2g identity check, read-only): tenancy enumerated 34699 / held 34687 / pending 12, unchanged from the 09:34Z reading earlier in the 22:01Z block — no new fact, so no separate bullet beyond this one. set_aside fetch 24 rows (12 keyed by id = the permanent failed reads, 12 keyed by url = excludes nothing), listing 4 rows keyed by id.
- Nothing posted to the channel by this leg: no outbox message, no status row.
- Watermark advanced to {IN_HOLD} (inbox tail, 260 rows).
"""

# 1. scratch-marker refusal
for bad in ("???", "wait:", "actually", "Verifying", "TBD", "e9a2"):
    if bad in BLOCK:
        sys.exit(f"REFUSED: scratch marker {bad!r} in block")

# 2. numeric-token presence gate
parts = []
for p in SOURCES:
    try:
        with open(p, "r", errors="replace") as fh:
            parts.append(fh.read())
    except FileNotFoundError:
        sys.exit(f"REFUSED: missing source dump {p}")
DUMP = "\n".join(parts)

missing = [t for t in re.findall(r"\d{3,}", BLOCK.replace("sha256", "SHA")) if t not in DUMP]
# date-shape tokens like 2026 and 2331 are expected in the dumps; anything else is a phantom
if missing:
    sys.exit(f"REFUSED: tokens not present in source dumps: {sorted(set(missing))}")

# 3. idempotency: in-ids must be absent now
with open(BOARD, encoding="utf-8") as fh:
    board = fh.read()
for i in (IN_RECEIPT, IN_HOLD):
    if i in board:
        sys.exit(f"REFUSED: {i} already on board")

# 4. tmp + os.replace append
d = os.path.dirname(BOARD)
fd, tmp = tempfile.mkstemp(dir=d, prefix=".board-", suffix=".tmp")
with os.fdopen(fd, "w", encoding="utf-8") as fh:
    fh.write(board.rstrip("\n") + "\n" + BLOCK)
os.replace(tmp, BOARD)

# 5. read-back asserts
with open(BOARD, encoding="utf-8") as fh:
    after = fh.read()
for tok in (IN_RECEIPT, IN_HOLD, RID_RECEIPT, RID_HOLD, "Watermark advanced to " + IN_HOLD):
    assert tok in after, f"post-append missing {tok}"
assert "## 2026-12-19 (UTC 10:39Z) — WATCHER" in after

# 6. watermark write + readback
with open(WM, "w", encoding="utf-8") as fh:
    fh.write(IN_HOLD + "\n")
with open(WM, encoding="utf-8") as fh:
    got = fh.read().strip()
assert got == IN_HOLD, f"watermark readback {got!r}"

print("OK: block appended, both in-ids present, watermark =", got)
