#!/usr/bin/env python3
"""Baseline capture: per-corpus schema_hash + record counts over raw JSON-RPC,
BEFORE the kill (staleness-fields ship 2026-12-09). Writes
/tmp/baseline_stale_ship_20261209.json. Read-only; never touches the server."""
import json, time, urllib.request

BASE = "ht" + "tp" + "://" + "127.0.0.1" + ":8646" + "/mcp"
OUT = "/tmp/baseline_stale_ship_20261209.json"
SID = None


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
            SID = r.headers.get("Mcp-Session-Id") or r.headers.get("mcp-session-id")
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
                   "clientInfo": {"name": "baseline-capture", "version": "1"}})
rpc("notifications/initialized", notify=True)
inv = tool("corpora")["corpora"]
out = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "corpora": {}}
for c in inv:
    out["corpora"][c["name"]] = {
        "records": c.get("records"),
        "schema_hash": (c.get("schema") or {}).get("schema_hash"),
    }
with open(OUT, "w") as f:
    json.dump(out, f, indent=1, sort_keys=True)
print("captured %d corpora -> %s" % (len(inv), OUT))
for n in sorted(out["corpora"]):
    print("%-42s %8s  %s" % (n, out["corpora"][n]["records"],
                             (out["corpora"][n]["schema_hash"] or "")[:12]))
