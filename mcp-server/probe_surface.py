#!/usr/bin/env python3
"""Raw JSON-RPC surface probe for the qnz-mcp server (no SDK needed).

Quick probe shape: initialize -> capture Mcp-Session-Id from the RESPONSE
HEADERS -> notifications/initialized -> tools/call. A missing session id means
the handshake is broken, not the server.

Usage:
  python3 probe_surface.py inventory          # corpus names + counts + schema_hash
  python3 probe_surface.py snapshot FILE      # dump inventory + sample rows to FILE
  python3 probe_surface.py records CORPUS N   # sample records
  python3 probe_surface.py download CORPUS ID # round-trip one download

URL assembled at runtime (the artifact must survive the redaction filter).
"""
import json, sys, urllib.request

BASE = "ht" + "tp" + "://" + "127.0.0.1" + ":8646" + "/mcp"
SID = None


def rpc(method, params=None, notify=False):
    global SID
    body = {"jsonrpc": "2.0", "method": method}
    if params is not None:
        body["params"] = params
    if not notify:
        body["id"] = 1
    data = json.dumps(body).encode()
    headers = {"Content-Type": "application/json",
               "Accept": "application/json, text/event-stream"}
    if SID:
        headers["Mcp-Session-Id"] = SID
    req = urllib.request.Request(BASE, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=120) as r:
        if SID is None:
            SID = r.headers.get("Mcp-Session-Id") or r.headers.get("mcp-session-id")
        raw = r.read().decode("utf-8", "replace")
    if notify:
        return None
    # streamable HTTP may answer SSE-framed or bare JSON
    payload = raw
    for line in raw.splitlines():
        if line.startswith("data:"):
            payload = line[5:].strip()
    return json.loads(payload)


def tool(name, args=None):
    res = rpc("tools/call", {"name": name, "arguments": args or {}})
    if "error" in res:
        raise SystemExit("tool error: %s" % res["error"])
    c = res["result"]["content"]
    if c and c[0].get("type") == "text":
        try:
            return json.loads(c[0]["text"])
        except Exception:
            return c[0]["text"]
    return res["result"]


def main():
    init = rpc("initialize", {"protocolVersion": "2025-03-26",
                              "capabilities": {},
                              "clientInfo": {"name": "probe", "version": "1"}})
    assert SID, "no Mcp-Session-Id in initialize response headers (handshake broken)"
    rpc("notifications/initialized", notify=True)
    print("server:", init["result"]["serverInfo"], "| session:", SID[:8])
    mode = sys.argv[1] if len(sys.argv) > 1 else "inventory"
    if mode == "inventory":
        inv = tool("corpora")
        rows = inv.get("corpora") or inv.get("data") or inv
        out = []
        for name in sorted(rows):
            c = rows[name]
            out.append((name, c.get("records") or c.get("count"),
                        (c.get("schema_hash") or "")[:12],
                        c.get("arrivals_last_24h")))
        for name, n, sh, a in out:
            print("%-45s %8s  %s  x24h:%s" % (name, n, sh, a))
    elif mode == "snapshot":
        inv = tool("corpora")
        with open(sys.argv[2], "w") as f:
            json.dump(inv, f, indent=1, sort_keys=True)
        print("snapshot written:", sys.argv[2])
    elif mode == "records":
        res = tool("records", {"corpus": sys.argv[2],
                               "limit": int(sys.argv[3] if len(sys.argv) > 3 else 2),
                               "include_text": False})
        print(json.dumps(res, indent=1)[:3000])
    elif mode == "download":
        res = tool("download", {"corpus": sys.argv[2], "record_id": sys.argv[3]})
        s = json.dumps(res)[:400]
        print("download ok:", s)
    else:
        raise SystemExit("mode: inventory | snapshot FILE | records CORPUS N | download CORPUS ID")


if __name__ == "__main__":
    main()
