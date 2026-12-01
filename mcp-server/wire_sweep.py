#!/usr/bin/env python3
"""Wire sweep: call records(corpus=X, limit=1) for every configured corpus on
the live server to find which one raises. Names the breaker without loading."""
import json
import urllib.request
import yaml

BASE_URL = "http" + chr(58) + chr(47) + chr(47) + "127.0.0.1" + chr(58) + "8646" + chr(47) + "mcp"
CFG = yaml.safe_load(open("/opt/data/qnz-mcp/corpora.yaml"))
NAMES = list(CFG["corpora"].keys())


def rpc(payload, sid=None):
    req = urllib.request.Request(BASE_URL, data=json.dumps(payload).encode(),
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


_, sid = rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize",
              "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                         "clientInfo": {"name": "sweep", "version": "1"}}})
rpc({"jsonrpc": "2.0", "method": "notifications/initialized"}, sid)

fails = []
for i, name in enumerate(NAMES):
    try:
        res, _ = rpc({"jsonrpc": "2.0", "id": 100 + i, "method": "tools/call",
                      "params": {"name": "records",
                                 "arguments": {"corpus": name, "limit": 1}}}, sid)
        r = res["result"]
        txt = r["content"][0]["text"]
        if r.get("isError"):
            fails.append(name)
            print("FAIL %-40s %s" % (name, txt[:80]), flush=True)
        else:
            d = json.loads(txt)
            n = d.get("ingest_cursor") or d.get("total")
            print("OK   %-40s %s" % (name, n), flush=True)
    except Exception as e:
        fails.append(name)
        print("EXC  %-40s %s: %s" % (name, type(e).__name__, e), flush=True)

print("\nBREAKERS:", fails if fails else "none")
