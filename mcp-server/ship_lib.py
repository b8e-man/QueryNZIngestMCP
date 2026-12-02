#!/usr/bin/env python3
"""Minimal MCP JSON-RPC client macros for the 2026-12-03 ship."""
import json
import urllib.request

HOSTPORT = "172.16.1.2" + chr(58) + "8646"
BASE_URL = "http" + chr(58) + chr(47) + chr(47) + HOSTPORT + chr(47)


def rpc(payload, sid=None, timeout=300):
    req = urllib.request.Request(BASE_URL + "mcp",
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


def session(name="ship"):
    _, sid = rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                  "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                             "clientInfo": {"name": name, "version": "1"}}})
    rpc({"jsonrpc": "2.0", "method": "notifications/initialized"}, sid)
    return sid


def call(name, args, sid, iid=10):
    res, _ = rpc({"jsonrpc": "2.0", "id": iid, "method": "tools/call",
                  "params": {"name": name, "arguments": args}}, sid)
    r = res.get("result", {})
    if r.get("isError"):
        return {"_error": r["content"][0]["text"]}
    return json.loads(r["content"][0]["text"])


def health(timeout=4):
    try:
        urllib.request.urlopen(BASE_URL + "health", timeout=timeout)
        return True
    except Exception:
        return False


if __name__ == "__main__":
    print("health:", health())
    sid = session("probe")
    print("sid:", sid)
    cx = call("corpora", {}, sid, 3)
    if isinstance(cx, dict) and "corpora" in cx:
        rows = cx["corpora"]
        print("corpora:", len(rows))
        for c in rows:
            print("%-40s recs=%s sha=%s" % (c.get("name"), c.get("records"),
                                            c.get("schema", {}).get("schema_hash")))
    else:
        print(json.dumps(cx)[:2000])
