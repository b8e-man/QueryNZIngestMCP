#!/usr/bin/env python3
"""Wire-level battery for the after_seq / max_seq / withdrawal feed.

Boots a TINY copy of the server (server.py + index.py + one corpus, one row
set) on a free port — the corpus load is instant, so this is the fast way to
test tool BEHAVIOUR without touching the loaded instance (pitfall: "test tool
behaviour on a mini instance, not the loaded one"). Plain asserts over raw
JSON-RPC. Run: python3 tests/test_after_seq_rpc.py
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SCHEME = "ht" + "tp" + chr(58) + chr(47) + chr(47)
FAILS = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name
          + ((" — " + str(detail)) if (detail and not cond) else ""))
    if not cond:
        FAILS.append(name)


def rpc(base, payload, sid=None, timeout=60):
    req = urllib.request.Request(base + "mcp",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json",
                 "Accept": "application/json, text/event-stream"})
    if sid:
        req.add_header("Mcp-Session-Id", sid)
    resp = urllib.request.urlopen(req, timeout=timeout)
    sid_out = resp.headers.get("Mcp-Session-Id") or sid
    raw = resp.read().decode()
    out = None
    for line in raw.splitlines():
        if line.startswith("data:"):
            out = json.loads(line[5:].strip())
    if out is None and raw.strip():
        out = json.loads(raw)
    return out, sid_out


def call(base, name, args, sid, iid=10):
    res, _ = rpc(base, {"jsonrpc": "2.0", "id": iid, "method": "tools/call",
                        "params": {"name": name, "arguments": args}}, sid)
    r = res.get("result", {})
    if r.get("isError"):
        return {"_error": r["content"][0]["text"]}
    return json.loads(r["content"][0]["text"])


def main():
    tmp = tempfile.mkdtemp(prefix="qnz-after-seq-test-")
    for fn in ("server.py", "index.py"):
        shutil.copy(os.path.join(REPO, fn), os.path.join(tmp, fn))
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    base = SCHEME + "127.0.0.1" + chr(58) + str(port) + chr(47)

    recs = os.path.join(tmp, "recs.jsonl")
    rows = [{"uid": "m1", "url": "httpx://example.invalid/m1", "title": "t1",
             "text": "alpha", "fetched_at": "2026-01-01T00:00:00+00:00"},
            {"uid": "m2", "url": "httpx://example.invalid/m2", "title": "t2",
             "text": "beta", "fetched_at": "2026-01-02T00:00:00+00:00"},
            {"uid": "m3", "url": "httpx://example.invalid/m3", "title": "t3",
             "text": "gamma", "fetched_at": "2026-01-03T00:00:00+00:00"}]
    with open(recs, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    with open(os.path.join(tmp, "corpora.yaml"), "w") as f:
        f.write("server:\n  host: 127.0.0.1\n  port: %d\n"
                "  streamable_http_path: /mcp\n" % port)
        f.write("corpora:\n  mini:\n    label: mini\n    kind: records\n"
                "    id_field: uid\n    date_field: fetched_at\n"
                "    title_field: title\n"
                "    record_file: %s\n    state_dir: %s\n"
                % (recs, os.path.join(tmp, "state")))

    proc = subprocess.Popen(
        [os.path.join(REPO, ".venv", "bin", "python"),
         os.path.join(tmp, "server.py")],
        cwd=tmp, stdout=open(os.path.join(tmp, "server.log"), "w"),
        stderr=subprocess.STDOUT)
    try:
        up = False
        for _ in range(60):
            try:
                urllib.request.urlopen(base + "health", timeout=2)
                up = True
                break
            except Exception:
                time.sleep(0.5)
        check("mini instance up", up)
        if not up:
            print(open(os.path.join(tmp, "server.log")).read()[-2000:])
            return 1

        _, sid = rpc(base, {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                            "params": {"protocolVersion": "2025-03-26",
                                       "capabilities": {},
                                       "clientInfo": {"name": "battery",
                                                      "version": "1"}}})
        rpc(base, {"jsonrpc": "2.0",
                   "method": "notifications/initialized"}, sid)

        cx = call(base, "corpora", {}, sid, 2)
        mini = cx["corpora"][0]
        check("corpora(): max_seq beside the live count",
              mini.get("max_seq") == 2 and mini.get("records") == 3,
              (mini.get("max_seq"), mini.get("records")))
        check("corpora(): ingest_cursor still published",
              mini.get("ingest_cursor") == 3)

        r1 = call(base, "records", {"corpus": "mini", "after_seq": -1,
                                    "limit": 2}, sid, 3)
        check("records(after_seq=-1): seq order + envelope",
              [r["seq"] for r in r1["records"]] == [0, 1]
              and r1["next_after_seq"] == 1 and r1["max_seq"] == 2,
              (r1.get("next_after_seq"), r1.get("max_seq")))
        r2 = call(base, "records", {"corpus": "mini",
                                    "after_seq": r1["next_after_seq"]}, sid, 4)
        check("records(after_seq=1): resumes, completes at max_seq",
              [r["seq"] for r in r2["records"]] == [2]
              and r2["next_after_seq"] == 2 == r2["max_seq"])
        r3 = call(base, "records", {"corpus": "mini", "after_seq": 2}, sid, 5)
        check("records at the top: empty batch completes, no crawl",
              r3["records"] == [] and r3["next_after_seq"] == 2 == r3["max_seq"])
        rl = call(base, "records", {"corpus": "mini", "cursor": 0, "limit": 2},
                  sid, 6)
        check("legacy cursor path unchanged",
              [r["seq"] for r in rl["records"]] == [0, 1]
              and rl["next_cursor"] == 2 and "after_seq" not in rl)

        # withdraw m2 (middle) and m3 (tail): manifest rewritten, ledger row
        # written by the "actor" — the feed skips holes and changes() shows
        # the withdrawal with the consumer's contract keys.
        with open(recs, "w") as f:
            f.write(json.dumps(rows[0]) + "\n")
        wpath = os.path.join(tmp, "state", "mini.withdrawn.jsonl")
        with open(wpath, "w") as f:
            f.write(json.dumps({"id": "m2", "seq": 1,
                                "withdrawn_at": "2026-12-05T03:00:00+00:00",
                                "withdrawn_reason": "retention window expired"})
                    + "\n")
            f.write(json.dumps({"id": "m3", "seq": 2,
                                "withdrawn_at": "2026-12-05T04:00:00+00:00",
                                "withdrawn_reason": "retention window expired"})
                    + "\n")
        r4 = call(base, "records", {"corpus": "mini", "after_seq": -1}, sid, 7)
        check("after withdrawal: holes skipped, max_seq never renumbered",
              [r["seq"] for r in r4["records"]] == [0]
              and r4["next_after_seq"] == 2 == r4["max_seq"],
              (r4["records"] and [r["seq"] for r in r4["records"]],
               r4.get("next_after_seq"), r4.get("max_seq")))
        cx2 = call(base, "corpora", {}, sid, 8)["corpora"][0]
        check("corpora(): ingest_cursor decreased, max_seq held",
              cx2.get("ingest_cursor") == 1 and cx2.get("max_seq") == 2,
              (cx2.get("ingest_cursor"), cx2.get("max_seq")))
        ch = call(base, "changes", {"corpus": "mini", "since": ""}, sid, 9)
        ev = [e for e in ch.get("events", [])
              if e.get("withdrawn_at")]
        check("changes(): withdrawals carry withdrawn_at + withdrawn_reason",
              len(ev) == 2
              and all(e.get("withdrawn_reason") for e in ev)
              and {e["id"] for e in ev} == {"m2", "m3"}, ev)
        ch2 = call(base, "changes", {"corpus": "mini",
                                     "since": "2026-12-05T03:30:00+00:00"},
                   sid, 10)
        ev2 = [e for e in ch2.get("events", []) if e.get("withdrawn_at")]
        check("changes(): since filter applies to withdrawals",
              [e["id"] for e in ev2] == ["m3"], ev2)
    finally:
        proc.kill()
        proc.wait()
        shutil.rmtree(tmp, ignore_errors=True)
    print()
    if FAILS:
        print("FAILED:", ", ".join(FAILS))
        return 1
    print("ALL AFTER-SEQ RPC TESTS PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
