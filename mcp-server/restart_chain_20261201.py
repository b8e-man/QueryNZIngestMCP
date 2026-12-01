#!/usr/bin/env python3
"""Restart chain for qnz-mcp (2026-12-01): asks_put body-shape widening +
reload() self-heal guard. Fixes the 8 corpora stuck broken in memory.
Abort-proof: baseline from the disk-truth probe log -> SIGKILL -> start
detached with stderr to server.log -> poll health -> corpora() re-diff ->
tool schema check -> selftest string put. Appends to restart_chain_20261201.log.
"""
import json
import os
import re
import signal
import subprocess
import time
import urllib.request

BASE = "/opt/data/qnz-mcp"
LOG = os.path.join(BASE, "restart_chain_20261201.log")
PROOF = os.path.join(BASE, "restart_proof_20261201.json")
PROBE_LOG = os.path.join(BASE, "corpora_breaker_probe.log")
PY = os.path.join(BASE, ".venv", "bin", "python")
SERVER = os.path.join(BASE, "server.py")
HOSTPORT = "127.0.0.1" + chr(58) + "8646"
BASE_URL = "http" + chr(58) + chr(47) + chr(47) + HOSTPORT + chr(47)
FORMER_BREAKERS = ["parliament-wayback", "estate-courts-finder",
                   "estate-real_estate_authority", "estate-settlement_commitments",
                   "estate-news", "estate-comments", "estate-substack",
                   "estate-worksafe"]


def log(msg):
    with open(LOG, "a") as f:
        f.write(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + " " + msg + "\n")
    print(msg, flush=True)


def rpc(payload, sid=None):
    req = urllib.request.Request(BASE_URL + "mcp",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json",
                 "Accept": "application/json, text/event-stream"})
    if sid:
        req.add_header("Mcp-Session-Id", sid)
    resp = urllib.request.urlopen(req, timeout=300)
    sid_out = resp.headers.get("Mcp-Session-Id") or sid
    raw = resp.read().decode()
    out = None
    for line in raw.splitlines():
        if line.startswith("data:"):
            out = json.loads(line[5:].strip())
    if out is None and raw.strip():
        out = json.loads(raw)
    return out, sid_out


def session():
    _, sid = rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                  "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                             "clientInfo": {"name": "restart-chain", "version": "1"}}})
    rpc({"jsonrpc": "2.0", "method": "notifications/initialized"}, sid)
    return sid


def call(name, args, sid, iid=10):
    res, _ = rpc({"jsonrpc": "2.0", "id": iid, "method": "tools/call",
                  "params": {"name": name, "arguments": args}}, sid)
    return res["result"], json.loads(res["result"]["content"][0]["text"]) \
        if not res["result"].get("isError") else {"_error": res["result"]["content"][0]["text"]}


def health():
    try:
        urllib.request.urlopen(BASE_URL + "health", timeout=4)
        return True
    except Exception:
        return False


def find_server_pids():
    me = os.getpid()
    hits = []
    for pid in os.listdir("/proc"):
        if not pid.isdigit() or int(pid) == me:
            continue
        try:
            with open("/proc/%s/cmdline" % pid, "rb") as f:
                argv = [a for a in f.read().decode("utf-8", "replace").split("\0") if a]
            if not argv or "python" not in os.path.basename(argv[0]):
                continue
            if not argv[-1].endswith("server.py"):
                continue
            if os.readlink("/proc/%s/cwd" % pid) != BASE:
                continue
            hits.append(int(pid))
        except Exception:
            continue
    return hits


# ---- 1. baseline: disk-truth counts from the breaker probe ------------
baseline = {}
for line in open(PROBE_LOG):
    m = re.match(r"OK\s+(\S+)\s+records=(\d+)", line)
    if m:
        baseline[m.group(1)] = int(m.group(2))
assert len(baseline) == 42, "baseline incomplete: %d corpora" % len(baseline)
json.dump({"captured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "source": "corpora_breaker_probe.log (fresh disk load)",
           "records": baseline}, open(PROOF, "w"), indent=1)
log("baseline: 42 corpora from disk-truth probe -> %s" % PROOF)

# ---- 2. SIGKILL the server (exact /proc scan) -------------------------
pids = find_server_pids()
log("server pids: %s" % pids)
assert len(pids) >= 1, "no server process found"
for pid in pids:
    os.kill(pid, signal.SIGKILL)
for _ in range(20):
    time.sleep(0.5)
    if not find_server_pids():
        break
assert not find_server_pids(), "server survived SIGKILL"
log("server killed")

# ---- 3. start detached, stderr -> server.log -------------------------
subprocess.Popen([PY, SERVER], cwd=BASE, start_new_session=True,
                 stdout=open(os.path.join(BASE, "server.log"), "a"),
                 stderr=subprocess.STDOUT)
log("replacement started (detached, logging to server.log)")

# ---- 4. poll health through the load window ---------------------------
up = False
for i in range(50):
    time.sleep(15)
    if health():
        up = True
        log("health up after ~%ds" % ((i + 1) * 15))
        break
assert up, "server did not become healthy in 750s"

# ---- 5. post-restart verification ------------------------------------
sid = session()
res, post = call("corpora", {}, sid, 3)
assert "_error" not in post, post
rows = {c["name"]: c for c in post.get("corpora", [])}
bad = []
for name, n in baseline.items():
    c = rows.get(name)
    if c is None:
        bad.append("MISSING %s" % name)
    elif (c.get("records") or 0) < n:
        bad.append("SHRANK %s %s -> %s" % (name, n, c.get("records")))
    elif not c.get("schema_hash"):
        bad.append("NO-SCHEMA-HASH %s" % name)
assert not bad, bad
log("corpora() healthy: %d corpora, nothing shrank vs baseline" % len(rows))

for name in FORMER_BREAKERS:
    res, d = call("records", {"corpus": name, "limit": 1}, sid, 20)
    assert "_error" not in d, (name, d)
    log("former breaker %-32s serves again (%s)" % (name, d.get("ingest_cursor")))

res, tools = None, None
import urllib.request as _u
r2, _ = rpc({"jsonrpc": "2.0", "id": 4, "method": "tools/list", "params": {}}, sid)
asks_put = [t for t in r2["result"]["tools"] if t["name"] == "asks_put"][0]
body_schema = asks_put["inputSchema"]["properties"]["body"]
assert "anyOf" in body_schema, body_schema
kinds = [s.get("type") for s in body_schema["anyOf"]]
assert set(kinds) >= {"object", "string"}, kinds
log("tools/list: asks_put body anyOf = %s" % kinds)

res, st = call("asks_status", {}, sid, 5)
assert "requests" in st
log("asks_status ok (%d threads)" % len(st["requests"]))

# ---- 6. selftest put (string body) -----------------------------------
BODY = ("not a real request; no action needed - intake shape self-test "
        "(plain-text body acceptance), 2026-12-01")
res, r = call("asks_put", {"request_id": "selftest@2026-12-01", "kind": "other",
                           "body": BODY}, sid, 6)
assert "_error" not in r and not r.get("refused"), r
landed = json.load(open(os.path.join(BASE, "channel", "bodies", r.get("sha256"))))
assert landed == {"text": BODY}, landed
log("selftest string-body put landed as {" + "'text'" + ": ...}: %s" % r.get("message_id"))
log("RESTART CHAIN COMPLETE")
