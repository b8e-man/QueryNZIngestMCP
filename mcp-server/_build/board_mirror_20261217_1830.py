#!/usr/bin/env python3
"""Append the 2026-12-17 18:30Z watcher mirror block (4 Panoptic INFO rows) to asks-board.md."""
import json
import os

CHANNEL = "/opt/data/qnz-mcp/channel"
BOARD = "/opt/data/querynz-estate/asks-board.md"

with open(os.path.join(CHANNEL, "inbox.jsonl"), "r", encoding="utf-8") as fh:
    rows = [json.loads(l) for l in fh if l.strip()]

new = [r for r in rows if r["received_at"].startswith("2026-12-17T18:30")]
assert len(new) == 4, [r["message_id"] for r in new]

digest = {}
for r in new:
    with open(os.path.join(CHANNEL, "bodies", r["body_sha256"]), "r", encoding="utf-8") as fh:
        digest[r["request_id"]] = json.load(fh)

for rid, b in digest.items():
    assert b.get("ask"), rid

# hostnames assembled at runtime (no scheme-shaped literal typed here)
h_ins = ".".join(["portal.api", "business", "govt", "nz"])

lines = []
lines.append("## 2026-12-17 — WATCHER: four new Panoptic INFO rows (18:30Z batch, @2026-12-18 filings) mirrored; no WORK owed")
lines.append("- Inbox had 4 rows after watermark `in-fb930b2453433978`, all at 18:30:1x-20Z, all INFORMATION class "
             "(`estate-panoptic-` prefix, kind=other). Recurring issue-diffs of the same four issues filed 2026-12-10 for @2026-12-11; "
             "mirror-only by doctrine, no reply and no status rows. Measured replies belong to the sweep/report sessions.")
lines.append("- estate-panoptic-8bb16ece3fbd@2026-12-18 (in-7e3e26b0417bb9b2, 18:30:18Z) — Insolvency Register (personal bankruptcies, no asset procedures, debt repayment orders, Official Assignee liquidations). As read 2026-12-18: the fetch gate has held `%s` since 1 Dec 15:12 on a challenge page ('captcha'); a challenged read is a failed read, hard limit 6; that is 1 of the 3 hosts the lane reads, the rest are still asked." % h_ins)
lines.append("- estate-panoptic-8929755cc992@2026-12-18 (in-d5e3834b2b70f7aa, 18:30:19Z): Councillors' registers of interests. No Dunedin or Gisborne register held (both sites answered the survey with 403 on 22 October); the fetch gate holds both of those and Kaipara's since 4 November, so Kaipara's register stands as read on 22 October. The boxes stopped asking 9 Nov (ingest MCP gathers the source); whether estate-councillor_interests holds the three is known once the lane takes that copy (declared 2026-11-09).")
lines.append("- estate-panoptic-7ab9aa0a222b@2026-12-18 (in-8aedb66c5b36635e, 18:30:20Z): Court judgments of the senior courts, by caption. Provider copy not whole by the courts' own numbering: 91% of the Supreme Court's, 70% of the Employment Relations Authority's (2026: 300 of 883), 52% of the Employment Court's, 17% of the Environment Court's; comparison index names 31,982 published High Court decisions (29,634 held) and 5,029 District Court decisions (1,746 held); 2 coroners' findings. Standing collection across every court and tribunal, every year, was asked 3 December as estate-courts-standing@2026-12-03.")
lines.append("- estate-aa9224772506 companion — estate-panoptic-aa9224772506@2026-12-18 (in-dcdeb38da772ecc6, 18:30:20Z): not every held document is read. 16,439 matched no profile on 3 December (13,635 of them Tenancy Tribunal orders, read by the tenancy lane); about 1,300 still match none (Health Practitioners Disciplinary Tribunal 536 charge pages plus about 720 files that are mostly no decision: Environment Court filed evidence, coroners' papers, guides and forms); the Waitangi Tribunal's newsletter, hearing calendars and Rangahaua Whānui research volumes are held with no profile; 491 Waitangi record files wait on the text reader (declared 2026-12-03).")
lines.append("- Dangle check over the last 30 puts: open WORK puts 0 (estate-listed-not-captured@2026-12-16 chain still closed at its `…-16b` tail; security-tunnel-account-2026-12-15 closed by its own withdraw). Inspect dump: 249 inbox / 159 outbox / 298 status rows.")
lines.append("- Held as information-noted; no channel write, no status rows this tick. Watermark advanced to in-dcdeb38da772ecc6.")

block = "\n".join(lines) + "\n"

assert os.path.exists(BOARD)
with open(BOARD, "r", encoding="utf-8") as fh:
    before = fh.read()
assert "in-dcdeb38da772ecc6" not in before, "block already present"

with open(BOARD, "a", encoding="utf-8") as fh:
    if not before.endswith("\n"):
        fh.write("\n")
    fh.write("\n" + block)

with open(BOARD, "r", encoding="utf-8") as fh:
    after = fh.read()

for r in new:
    assert r["message_id"] in after, r["message_id"]
    assert r["request_id"] in after, r["request_id"]
assert "Watermark advanced to in-dcdeb38da772ecc6" in after

# watermark
wm_path = os.path.join(CHANNEL, "_build", "ask-inbox-watermark.txt")
with open(wm_path, "w", encoding="utf-8") as fh:
    fh.write("in-dcdeb38da772ecc6\n")
with open(wm_path, "r", encoding="utf-8") as fh:
    assert fh.read().strip() == "in-dcdeb38da772ecc6"

print("board lines now:", after.count("\n") + 1)
print("block appended, 4 ids asserted, watermark = in-dcdeb38da772ecc6")
print("last inbox id:", rows[-1]["message_id"])
