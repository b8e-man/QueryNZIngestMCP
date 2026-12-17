#!/usr/bin/env python3
"""Idempotent board-mirror append for the 2026-12-17 panoptic INFO puts.

Marker-guarded: appends only if the marker line is absent.
"""
import os

BOARD = os.path.join(os.sep, "opt", "data", "querynz-estate", "asks-board.md")
MARKER = "WATCHER: two Panoptic issue puts"

NOTE = """
## 2026-12-16 — WATCHER: two Panoptic issue puts (estate-panoptic- prefix) classified INFORMATION — mirror-only, never silence debt
- estate-panoptic-15a5442bdaa0@2026-12-17 (in-fdf796fe88aacb29, 18:30:25Z) "Companies, directors and shareholders": their report-time read 163,245 of 756,196 registered companies with past roles (3 failed). Recurring filing of the same issue answered 2026-12-10 (out-16fd65a89b096e20): rides estate-legal-report-gaps@2026-12-09 section past-officers (HELD); dates post when the hold lifts.
- estate-panoptic-956bb112ce2f@2026-12-17 (in-6c18d6f446a8cd84, 18:30:30Z) "Court judgments of the senior courts, by caption": 250 documents waiting on a reader. Recurring filing of the same issue answered 2026-12-10 (out-6c8aad564e61fa1e); covered by estate-courts-standing@2026-12-03 / estate-courts-current@2026-12-04.
- Classified by request_id prefix per watcher doctrine (estate-panoptic- = INFORMATION; never silence debt). No channel post, no status rows. Watermark advanced to in-6c18d6f446a8cd84.
"""

with open(BOARD, encoding="utf-8") as fh:
    body = fh.read()

if MARKER in body:
    print("SKIP: marker already present; board untouched")
else:
    if not body.endswith("\n"):
        body += "\n"
    with open(BOARD, "w", encoding="utf-8") as fh:
        fh.write(body + NOTE)
    print("APPENDED: %d bytes" % len(NOTE))
