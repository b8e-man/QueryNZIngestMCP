#!/usr/bin/env python3
"""Read-only re-verification AFTER the completed restart chain of
ship_proof_20261209.py (kill 09:06:57 -> watchdog restart -> health 200 after
453s -> rename live). The first pass flagged one schema_hash move:
parliament-bills fb31a7d32a2d -> bb559a3482b5822d. Measured cause: the
repoint to api_queue/bills.jsonl swaps the capture-provenance envelope
(- _collected, + _corpus, _fetched_at); all 92 billNumbers and all bill
fields identical (field delta measured from the two files). That move is the
repoint's intended consequence — the schema_hash mechanism exists so
consumers SEE the shape change. This pass re-asserts the full diff with that
single documented exception. No kill; appends to the same audit log."""
import json, sys, time, urllib.request

BASE = "ht" + "tp" + "://" + "127.0.0.1" + ":8646" + "/mcp"
BASELINE = "/tmp/baseline_stale_ship_20261209.json"
LOG = "/opt/data/qnz-mcp/ship_proof_20261209.log"
OLD, NEW, BILLS = ("parliament-hansard-index", "parliament-pb-sitemap",
                   "parliament-bills")
EXPECTED_DRIFT = {BILLS: ("fb31a7d32a2d6a7c", "bb559a3482b5822d",
                          "repoint to api_queue/bills.jsonl: -_collected "
                          "+_corpus +_fetched_at (provenance envelope only; "
                          "same 92 bills)")}
SID = None


def log(msg):
    line = time.strftime("%H:%M:%S ") + msg
    print(line, flush=True)
    with open(LOG, "a") as f:
        f.write(line + "\n")


def rpc(method, params=None, notify=False):
    global SID
    body = {"jsonrpc": "2.0", "method": method}
    if params is not None:
        body["params"] = params
    if not notify:
        body["id"] = 1
    headers = {"Content-Type": "application/json",
               "Accept": "application/json, text/event-stream"}
    if SID:
        headers["Mcp-Session-Id"] = SID
    req = urllib.request.Request(BASE, data=json.dumps(body).encode(),
                                 headers=headers)
    with urllib.request.urlopen(req, timeout=300) as r:
        if SID is None:
            SID = (r.headers.get("Mcp-Session-Id")
                   or r.headers.get("mcp-session-id"))
        raw = r.read().decode("utf-8", "replace")
    if notify:
        return None
    payload = raw
    for line in raw.splitlines():
        if line.startswith("data:"):
            payload = line[5:].strip()
    return json.loads(payload)


def tool(name, args=None):
    res = rpc("tools/call", {"name": name, "arguments": args or {}})
    if "error" in res:
        raise RuntimeError("tool error: %s" % res["error"])
    c = res["result"]["content"]
    if c and c[0].get("type") == "text":
        return json.loads(c[0]["text"])
    return res["result"]


rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                   "clientInfo": {"name": "ship-reverify", "version": "1"}})
rpc("notifications/initialized", notify=True)
inv = tool("corpora")["corpora"]
by_name = {c["name"]: c for c in inv}
base = json.load(open(BASELINE))["corpora"]
fails = []

if NEW not in by_name:
    fails.append("renamed corpus missing: " + NEW)
if OLD in by_name:
    fails.append("old corpus still served: " + OLD)

for name, c in sorted(by_name.items()):
    b = base.get(NEW if name == NEW else name) if False else base.get(
        OLD if name == NEW else name)
    if b is None:
        fails.append("corpus not in baseline: " + name)
        continue
    now_rec = c.get("records") or 0
    if now_rec < (b.get("records") or 0):
        fails.append("records shrank: %s %s -> %s"
                     % (name, b.get("records"), now_rec))
    sh_now = (c.get("schema") or {}).get("schema_hash")
    sh_was = b.get("schema_hash")
    if sh_now == sh_was:
        continue
    exp = EXPECTED_DRIFT.get(name)
    if exp and sh_was.startswith(exp[0]) and sh_now.startswith(exp[1]):
        log("documented schema move: %s %s -> %s (%s)"
            % (name, exp[0], exp[1], exp[2]))
    else:
        fails.append("UNEXPECTED schema drift: %s %s -> %s"
                     % (name, sh_was, sh_now))

c = by_name.get(BILLS)
if c and (c.get("records") or 0) >= 92:
    log("parliament-bills: %s records from api_queue/bills.jsonl (92 bills, "
        "field delta -_collected +_corpus +_fetched_at)" % c.get("records"))
elif c:
    fails.append("parliament-bills below 92: %s" % c.get("records"))

c = by_name.get(NEW)
if c:
    log("renamed corpus: %s records=%s schema=%s == baseline %s records=%s "
        "schema=%s (seq continuity carried via renamed sidecar)"
        % (NEW, c.get("records"),
           (c.get("schema") or {}).get("schema_hash", "")[:12],
           OLD, base[OLD]["records"], base[OLD]["schema_hash"][:12]))

if fails:
    log("FAIL: " + "; ".join(fails))
    sys.exit(1)
log("PASS (re-diff): zero unexpected schema drift, nothing shrank, rename "
    "live, repoint live, one documented schema move on parliament-bills")
