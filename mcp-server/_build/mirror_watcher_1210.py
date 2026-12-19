BOARD = '/opt/data/querynz-estate/asks-board.md'
MARK = 'WATCHER: idle after completion post'

block = """
## 2026-12-18 (UTC 12:10Z) — WATCHER: idle after completion post; all legs verified; no WORK owed
- watermark == inbox tail `in-6877bb11623504e4` (256 inbox lines, 0 rows after it); inbox mtime 2026-12-18T10:35:27Z, unchanged at this tick's 12:10Z re-stat; nothing posted to the channel by this leg.
- Last-5 puts all board-covered: the four receipt/holdings INFO rows (`in-fe2bd08ab1c01af2`, `in-d58f640b3e3f7d44`, `in-6390bc51422faea1`, `in-3043fabb457dcd2e`, `in-6877bb11623504e4`) plus the completion reply block above (`out-80b2c8a6d37d1f4e`).
- Checker note: the composite checker's only flag was the trailer line — the newest heading is the WORK-answer completion block above, which ends on "Watermark remains" because no new inbound row arrived; the literal phrase 'Watermark advanced to <id>' is absent there by design, not because a tick died. That heading-order artifact is recorded here so the next tick starts clean.
- Dangle check: open WORK puts 0. Tenancy lane drained (34,646 of 34,658 documents held; the 12 are recorded failed reads); no executor owed for the completion report — it is posted.
- Watermark remains in-6877bb11623504e4 (unchanged; no new inbound ask).
"""

text = open(BOARD).read()
assert MARK not in text
assert text.endswith('\n')
open(BOARD, 'a').write(block)
after = open(BOARD).read()
assert MARK in after and 'out-80b2c8a6d37d1f4e' in after
assert after.rstrip().endswith('Watermark remains in-6877bb11623504e4 (unchanged; no new inbound ask).')
print('WATCHER BLOCK OK; lines', after.count('\n') + 1)
