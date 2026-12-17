#!/usr/bin/env python3
"""Raw JSON-RPC probe of the qnz-mcp surface: corpora() for the corpora the
open Panoptic issues name. No SDK. Prints a compact table."""
import json
import urllib.request

URL = "http://127.0.0.1:8646/mcp"


def call(method, params, sid=None):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(URL, data=body, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json, text/event-stream")
    if sid:
        req.add_header("Mcp-Session-Id", sid)
    with urllib.request.urlopen(req, timeout=60) as r:
        hdrs = dict(r.headers)
        raw = r.read().decode()
    sid_out = hdrs.get("Mcp-Session-Id") or hdrs.get("mcp-session-id")
    out = None
    for line in raw.splitlines():
        line = line.strip()
        if line.startswith("data:"):
            line = line[5:].strip()
        if line.startswith("{"):
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if obj.get("id") == 1:
                out = obj
    return out, sid_out


init, sid = call("initialize", {"protocolVersion": "2025-06-18",
                                "capabilities": {},
                                "clientInfo": {"name": "pan-probe", "version": "1"}})
print("server:", (init.get("result", {}).get("serverInfo") or {}).get("name"), "session:", bool(sid))
call("notifications/initialized", {}, sid)
res, _ = call("tools/call", {"name": "corpora", "arguments": {}}, sid)
txt = res["result"]["content"][0]["text"]
data = json.loads(txt)
if isinstance(data, dict):
    data = data.get("corpora") or []
if isinstance(data, list):
    data = {(d.get("corpus") or d.get("name")): d for d in data}
want = ["estate-courts", "estate-courts-jdo", "estate-courts-finder", "estate-courts-era",
        "estate-tenancy_tribunal", "estate-real_estate_authority",
        "estate-companies_office_statistics", "estate-linz", "estate-councillor_interests",
        "estate-fma", "estate-worksafe", "estate-overseas-investment"]
print(f"{'corpus':38s} {'records':>9s} {'24h':>6s} {'newest':>26s}  fields")
for k in want:
    e = data.get(k)
    if not e:
        print(f"{k:38s} {'MISSING':>9s}")
        continue
    print(f"{k:38s} {e.get('records', 0):9d} {e.get('arrivals_last_24h', 0):6d} "
          f"{str(e.get('newest_arrival'))[:26]:>26s}  {len((e.get('schema') or {}).get('fields') or [])}")
print("corpora total:", len(data))
