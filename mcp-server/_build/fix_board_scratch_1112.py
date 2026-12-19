#!/usr/bin/env python3
"""Replace the two scratch bullets written at 11:12Z with one verified bullet.
Idempotent: asserts the scratch markers afterwards."""
import io

PATH = "/opt/data/querynz-estate/asks-board.md"
lines = io.open(PATH, encoding="utf-8").read().split("\n")

idxs = [i for i, l in enumerate(lines) if l.startswith("- THIRD WEDGE (2nd supervisor pass result honoured):")]
corr = [i for i, l in enumerate(lines) if l.startswith("- CORRECTED third-wedge facts")]
assert len(idxs) == 1, idxs
assert len(corr) == 1, corr
assert corr[0] == idxs[0] + 1, (idxs, corr)

clean = (
    "- THIRD WEDGE: the 10:37:46Z pass landed 395 documents (10:37:46 -> 11:11:01, 713 docs/h) and stopped "
    "11:11:15Z on 3 consecutive transport resets — addresses `14333911-Tenancy_Tribunal_Order.pdf`, "
    "`14339993-Tribunal_Order.pdf`, `14364526-Tribunal_Order_Redacted.pdf`, mapping to orders `262962608` "
    "(2026-10-09), `263133635` (2026-10-12), `263447391` (2026-10-15). Every set_aside row for them was "
    "URL-keyed, so `pending` excluded nothing and each pass re-spent its first three reads on them. Repair: "
    "archived all 8 URL-keyed failure rows from this pass to `gaps/tenancy_set_aside_urls_2026-12-18_pm.jsonl`, "
    "deleted them, re-keyed the three by order_id, and appended 3 gap rows (`gaps/tenancy_orders.jsonl`, "
    "`transport-reset-at-source`, status=failed). Null-doc 577 -> 568 reachable after the re-key."
)
lines[idxs[0]:corr[0] + 1] = [clean]
out = "\n".join(lines)
for bad in ("en-in", "261???", "Verifying below", "262069605", "11:15:xx"):
    assert bad not in out, bad
io.open(PATH, "w", encoding="utf-8").write(out)
print("rewritten; scratch markers gone; lines now:", len(lines))
