#!/usr/bin/env python3
"""cull_engine contract battery (no SDK, no network, plain asserts).

Encodes the removal contract: no receipt = no deletion; the clock is the
receipt put time; armed-only deletion; bytes deleted only when unshared; the
row leaves the manifest + the withdrawal ledger row lands (so changes() can
report it) + the served surface shows a permanent hole; intake idempotent;
safeguard trips on a receipt-stalled corpus. Run: python3 tests/test_cull.py
"""
import gzip
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "tests"))
import cull_engine  # noqa: E402
from index import Corpus  # noqa: E402

TMP = tempfile.mkdtemp(prefix="qnz-cull-test-")
STATE = os.path.join(TMP, "state")
CHANNEL = os.path.join(TMP, "channel")
STORE = os.path.join(TMP, "store")
for d in (STATE, os.path.join(CHANNEL, "bodies"),
          os.path.join(CHANNEL, "attachments"), STORE):
    os.makedirs(d, exist_ok=True)
# retarget the engine at the sandbox
cull_engine.STATE = STATE
cull_engine.CHANNEL = CHANNEL
cull_engine.CONFIG_F = os.path.join(STATE, "cull_config.json")
cull_engine.RECEIPTS_F = os.path.join(STATE, "receipts.jsonl")
cull_engine.HOLDINGS_F = os.path.join(STATE, "holdings.jsonl")
cull_engine.INTAKE_F = os.path.join(STATE, "cull_intake_state.json")
cull_engine.LASTRUN_F = os.path.join(STATE, "cull_last_run.json")

FAILS = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name
          + ((" — " + str(detail)) if (detail and not cond) else ""))
    if not cond:
        FAILS.append(name)


def wr(path, content):
    with open(path, "w") as f:
        f.write(content)


# corpus tc: url-keyed rows carrying their own sha256 + file bytes
MF = os.path.join(TMP, "manifest.jsonl")
rows = [
    {"uid": "r1", "sha256": "sha-r1", "url": "httpx://e.invalid/r1",
     "file": "f1.bin", "fetched_at": "2026-11-01T00:00:00+00:00"},
    {"uid": "r2", "sha256": "sha-r2", "url": "httpx://e.invalid/r2",
     "file": "f2.bin", "fetched_at": "2026-11-02T00:00:00+00:00"},
    {"uid": "r3", "sha256": "sha-r3", "url": "httpx://e.invalid/r3",
     "file": "f3.bin", "fetched_at": "2026-11-03T00:00:00+00:00"},
    {"uid": "r4", "sha256": "sha-r4", "url": "httpx://e.invalid/r4",
     "file": "f4.bin", "fetched_at": "2026-11-04T00:00:00+00:00"},
    {"uid": "r5", "sha256": "sha-r5", "url": "httpx://e.invalid/r5",
     "file": "f2.bin", "fetched_at": "2026-11-05T00:00:00+00:00"},
    {"uid": "r6", "sha256": "NEW-BYTES", "url": "httpx://e.invalid/r6",
     "file": "f6.bin", "fetched_at": "2026-11-06T00:00:00+00:00"},
]
with open(MF, "w") as f:
    for r in rows:
        f.write(json.dumps(r) + "\n")
for fn in ("f1.bin", "f2.bin", "f3.bin", "f4.bin", "f6.bin"):
    wr(os.path.join(STORE, fn), "x" * 100)

CFG = {"id_field": "uid", "date_field": "fetched_at", "title_field": "url",
       "record_file": MF, "state_dir": STATE, "path_root": STORE,
       "file_fields": ["file"]}
cull_engine.corpora_cfg = lambda: {"tc": dict(CFG)}


def put(kind, put_id, received_at, rows_, name):
    att_sha = "att-" + put_id
    with gzip.open(os.path.join(CHANNEL, "attachments", att_sha), "wt") as f:
        for r in rows_:
            f.write(json.dumps(r) + "\n")
    inbox = {"message_id": put_id, "request_id": "estate-%s@test" % kind,
             "kind": kind, "received_at": received_at,
             "body_sha256": "b-" + put_id, "body_size": 1,
             "attachments": [{"sha256": att_sha, "name": name,
                              "content_type": "application/gzip"}]}
    wr(os.path.join(CHANNEL, "bodies", "b-" + put_id), "{}")
    with open(os.path.join(CHANNEL, "inbox.jsonl"), "a") as f:
        f.write(json.dumps(inbox) + "\n")


# intake: a receipt put (r1, r2, r3) and an OLDER receipt put (r1, r2, r6
# with the OLD sha) and a holdings put (2 rows). The clock is the RECEIPT PUT
# TIME: the old put's rows are the ones past the window.
put("receipt", "in-rc1", "2026-12-05T00:00:00+00:00", [
    {"corpus": "tc", "id": "r1", "seq": 0, "capture_sha256": "sha-r1",
     "url": "httpx://e.invalid/r1"},
    {"corpus": "tc", "id": "r2", "seq": 1, "capture_sha256": "sha-r2",
     "url": "httpx://e.invalid/r2"},
    {"corpus": "tc", "id": "r3", "seq": 2, "capture_sha256": "sha-r3",
     "url": "httpx://e.invalid/r3"},
], "receipt-2026-12-05-1.jsonl.gz")
put("receipt", "in-rc0", "2026-11-20T00:00:00+00:00", [
    {"corpus": "tc", "id": "r1", "seq": 0, "capture_sha256": "sha-r1"},
    {"corpus": "tc", "id": "r2", "seq": 1, "capture_sha256": "sha-r2"},
    {"corpus": "tc", "id": "r6", "seq": 5, "capture_sha256": "OLD-BYTES"},
], "receipt-2026-11-20-1.jsonl.gz")
put("holdings", "in-hl1", "2026-12-05T00:00:00+00:00", [
    {"address": "httpx://e.invalid/h1", "sha256": "sha-h1", "size": 5},
    {"address": "httpx://e.invalid/h2", "sha256": "sha-h2", "size": 6},
], "holdings-2026-12-05-1.jsonl.gz")

# seed the served sidecar FIRST (seqs 0..5 as issued) so the hole property is
# testable: a withdrawal must retire a seq, not renumber the others.
c = Corpus("tc", dict(CFG))
check("surface before: 6 records, seqs 0..5",
      [r["seq"] for r in c.records] == [0, 1, 2, 3, 4, 5])

adds = cull_engine.intake()
check("intake: 3 puts consumed (2 receipt + 1 holdings)",
      adds["puts"] == 3 and adds["receipt"] == 6 and adds["holdings"] == 2,
      adds)
adds2 = cull_engine.intake()
check("intake: idempotent — re-run adds nothing",
      adds2["puts"] == 0 and adds2["receipt"] == 0, adds2)

# dry run: eligible exist, nothing deleted
json.dump({"dry_run": True, "armed_corpora": ["tc"], "window_days": 14,
           "safeguard_no_receipt_days": 3},
          open(cull_engine.CONFIG_F, "w"))
rep = cull_engine.cull(cull_engine.load_config())
cinfo = rep["corpora"][0]
check("dry-run: eligible computed (the old put's 3 rows), nothing deleted",
      cinfo["eligible"] == 3 and cinfo["deleted"] == 0, cinfo)
check("dry-run: manifest intact, no ledger rows",
      len(open(MF).readlines()) == 6
      and not os.path.exists(os.path.join(STATE, "tc.withdrawn.jsonl")))

# armed but the corpus not in armed_corpora: still nothing
json.dump({"dry_run": False, "armed_corpora": [], "window_days": 14,
           "safeguard_no_receipt_days": 3},
          open(cull_engine.CONFIG_F, "w"))
rep = cull_engine.cull(cull_engine.load_config())
check("gate: not armed -> nothing deleted", rep["corpora"][0]["deleted"] == 0)

# armed: r1 (own bytes) + r2 (shared with r5) withdraw; r3 fresh, r4 no
# receipt, r6 changed-since-receipt all survive
json.dump({"dry_run": False, "armed_corpora": ["tc"], "window_days": 14,
           "safeguard_no_receipt_days": 3},
          open(cull_engine.CONFIG_F, "w"))
rep = cull_engine.cull(cull_engine.load_config())
cinfo = rep["corpora"][0]
check("armed: the two old-receipt records withdrawn (r6 skipped as changed)",
      cinfo["deleted"] == 2 and cinfo["eligible"] == 3
      and cinfo["skipped_changed"] == 1, cinfo)
check("armed: unshared bytes deleted, shared bytes kept",
      cinfo["bytes_freed"] == 100 and cinfo["kept_shared_bytes"] == 1, cinfo)
check("armed: changed-since-receipt record skipped",
      cinfo["skipped_changed"] == 1, cinfo)
check("armed: manifest row count 6 -> 4 (r1,r2 out)",
      len(open(MF).readlines()) == 4)
ids = [json.loads(l)["uid"] for l in open(MF) if l.strip()]
check("armed: survivors are r3,r4,r5,r6 (fresh, no-receipt, shared, changed)",
      ids == ["r3", "r4", "r5", "r6"], ids)
check("armed: r1 bytes gone, r2 shared bytes held",
      not os.path.exists(os.path.join(STORE, "f1.bin"))
      and os.path.exists(os.path.join(STORE, "f2.bin")))
led = [json.loads(l) for l in open(os.path.join(STATE, "tc.withdrawn.jsonl"))]
check("ledger: one row per withdrawal with the contract keys",
      sorted(x["id"] for x in led) == ["r1", "r2"]
      and all(x.get("withdrawn_at") and x.get("withdrawn_reason")
              and x.get("seq") is not None for x in led), led)
qf = os.path.join(TMP, "manifest-quarantine-%s.jsonl"
                  % led[0]["withdrawn_at"][:10])
qrows = [json.loads(l) for l in open(qf)]
check("quarantine: withdrawn rows kept with withdrawn+reason",
      sorted(x["uid"] for x in qrows) == ["r1", "r2"]
      and all(x.get("withdrawn") and x.get("withdrawn_reason") for x in qrows))

# the SERVED surface: the withdrawal is a permanent hole and is reported
c = Corpus("tc", dict(CFG))
check("surface: withdrawn ids not served, seq holes permanent",
      [r["id"] for r in c.records] == ["r3", "r4", "r5", "r6"]
      and [r["seq"] for r in c.records] == [2, 3, 4, 5], c.records)
check("surface: withdrawals() reports both with the contract keys",
      sorted(x["id"] for x in c.withdrawals("")) == ["r1", "r2"])
b, start, nxt, ms = c.seq_page(-1, 20)
check("surface: the seq feed completes over the holes",
      nxt == ms == 5, (nxt, ms))

# re-run: idempotent (nothing left eligible that is served)
rep = cull_engine.cull(cull_engine.load_config())
check("re-run: nothing more deleted (receipts exhausted)",
      rep["corpora"][0]["deleted"] == 0, rep["corpora"][0])

# safeguard: a corpus with no receipt for > N days trips STOP-BACKFILL
# (keep only the old put's receipts so the corpus is genuinely stalled)
old_rows = [json.loads(l) for l in open(cull_engine.RECEIPTS_F)
            if json.loads(l).get("put_id") == "in-rc0"]
wr(cull_engine.RECEIPTS_F, "".join(json.dumps(r) + "\n" for r in old_rows))
json.dump({"dry_run": True, "armed_corpora": [], "window_days": 14,
           "safeguard_no_receipt_days": 1},
          open(cull_engine.CONFIG_F, "w"))
rep = cull_engine.cull(cull_engine.load_config())
check("safeguard: receipt-stalled corpus reports STOP-BACKFILL",
      any(a.startswith("STOP-BACKFILL tc") for a in rep["actions"]),
      rep["actions"])

# -- docs-corpus byte deletion (kind=docs, captures_file + extracted_file) --
PAGES = os.path.join(TMP, "pages")
os.makedirs(PAGES, exist_ok=True)
DCAP = os.path.join(TMP, "dc-done.jsonl")
DEXT = os.path.join(TMP, "dc-extracted.jsonl")
wr(DCAP, json.dumps({"url": "httpx://e.invalid/d1", "kind": "item",
                     "status": "ok", "path": "d1.html",
                     "sha256": "sha-d1"}) + "\n")
wr(DEXT, json.dumps({"url": "httpx://e.invalid/d2", "kind": "doc",
                     "status": "ok", "path": "d2.html",
                     "sha256": "sha-d2"}) + "\n")
wr(os.path.join(PAGES, "d1.html"), "y" * 100)
wr(os.path.join(PAGES, "d2.html"), "z" * 100)
DC = {"id_field": "url", "date_field": "fetched_at", "title_field": "url",
      "kind": "docs", "captures_file": DCAP, "extracted_file": DEXT,
      "pages_dir": PAGES}
cull_engine.corpora_cfg = lambda: {"dc": dict(DC)}
wr(cull_engine.RECEIPTS_F, "".join(json.dumps(r) + "\n" for r in [
    {"corpus": "dc", "id": "httpx://e.invalid/d1", "seq": 100,
     "receipt_put_at": "2026-11-20T00:00:00+00:00", "capture_sha256": None,
     "url": "httpx://e.invalid/d1"},
    {"corpus": "dc", "id": "httpx://e.invalid/d2", "seq": 101,
     "receipt_put_at": "2026-11-20T00:00:00+00:00", "capture_sha256": None,
     "url": "httpx://e.invalid/d2"},
    {"corpus": "dc", "id": "httpx://e.invalid/d3", "seq": 102,
     "receipt_put_at": "2026-11-20T00:00:00+00:00", "capture_sha256": None,
     "url": "httpx://e.invalid/d3"},
]))
url_files = cull_engine._docs_url_files(DC)
check("docs: url->files resolves both captures and extracted paths",
      set(url_files) == {"httpx://e.invalid/d1", "httpx://e.invalid/d2"}
      and len(url_files["httpx://e.invalid/d1"]) == 1
      and len(url_files["httpx://e.invalid/d2"]) == 1, url_files)
json.dump({"dry_run": False, "armed_corpora": ["dc"], "window_days": 14,
           "safeguard_no_receipt_days": 3}, open(cull_engine.CONFIG_F, "w"))
rep = cull_engine.cull(cull_engine.load_config())
cinfo = rep["corpora"][0]
check("docs: both receipted urls withdrawn, unserved d3 skipped",
      cinfo["deleted"] == 2 and cinfo["skipped_unserved"] == 1, cinfo)
check("docs: page bytes deleted (200 bytes freed)",
      cinfo["bytes_freed"] == 200
      and not os.path.exists(os.path.join(PAGES, "d1.html"))
      and not os.path.exists(os.path.join(PAGES, "d2.html")))
dled = [json.loads(l) for l in open(os.path.join(STATE, "dc.withdrawn.jsonl"))]
check("docs: withdrawal ledger rows carry id/seq/reason",
      sorted(x["id"] for x in dled) == ["httpx://e.invalid/d1",
                                        "httpx://e.invalid/d2"]
      and all(x.get("withdrawn_at") and x.get("withdrawn_reason")
              and x.get("seq") is not None for x in dled))

# -- duplicate receipt rows -> exactly one withdrawal row per id ---------
MF2 = os.path.join(TMP, "manifest2.jsonl")
wr(MF2, json.dumps({"uid": "a1", "sha256": "sha-a1", "url": "httpx://e.invalid/a1",
                    "file": "a1.bin", "fetched_at": "2026-11-01T00:00:00+00:00"}) + "\n")
wr(os.path.join(STORE, "a1.bin"), "w" * 100)
CFG2 = {"id_field": "uid", "date_field": "fetched_at", "title_field": "url",
        "record_file": MF2, "state_dir": STATE, "path_root": STORE,
        "file_fields": ["file"]}
cull_engine.corpora_cfg = lambda: {"tc2": dict(CFG2)}
# the same id receipted twice, both past the window (duplicate receipt rows)
wr(cull_engine.RECEIPTS_F, "".join(json.dumps(r) + "\n" for r in [
    {"corpus": "tc2", "id": "a1", "seq": 0,
     "receipt_put_at": "2026-11-20T00:00:00+00:00", "capture_sha256": "sha-a1",
     "url": "httpx://e.invalid/a1"},
    {"corpus": "tc2", "id": "a1", "seq": 0,
     "receipt_put_at": "2026-11-21T00:00:00+00:00", "capture_sha256": "sha-a1",
     "url": "httpx://e.invalid/a1"},
]))
json.dump({"dry_run": False, "armed_corpora": ["tc2"], "window_days": 14,
           "safeguard_no_receipt_days": 3}, open(cull_engine.CONFIG_F, "w"))
rep = cull_engine.cull(cull_engine.load_config())
led2 = [json.loads(l) for l in open(os.path.join(STATE, "tc2.withdrawn.jsonl"))]
check("duplicate receipt rows -> one withdrawal (deleted=1), one ledger row",
      rep["corpora"][0]["deleted"] == 1 and len(led2) == 1,
      (rep["corpora"][0], led2))
check("duplicate receipt rows -> bytes deleted exactly once",
      not os.path.exists(os.path.join(STORE, "a1.bin")))

shutil.rmtree(TMP, ignore_errors=True)
print()
if FAILS:
    print("FAILED:", ", ".join(FAILS))
    sys.exit(1)
print("ALL CULL CONTRACT TESTS PASS")
