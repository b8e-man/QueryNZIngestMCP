#!/usr/bin/env python3
"""Verify the post-restart surface: new corpora present, round-trip on the
ids AS DISPLAYED by records, download delivers matching sha, pipeline shows
the new lanes. Raw JSON-RPC over streamable HTTP."""
import hashlib
import json
import sys
import urllib.request

BASE = "http://127.0.0.1:8646/mcp"
SID = None


def rpc(method, params=None):
    global SID
    body = {"jsonrpc": "2.0", "id": 1, "method": method}
    if params is not None:
        body["params"] = params
    req = urllib.request.Request(
        BASE, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json",
                 "Accept": "application/json, text/event-stream",
                 **({"Mcp-Session-Id": SID} if SID else {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        if not SID:
            SID = r.headers.get("Mcp-Session-Id")
        raw = r.read().decode()
    for line in raw.splitlines():
        if line.startswith("data:"):
            raw = line[5:].strip()
            break
    return json.loads(raw)


def call(name, args):
    res = rpc("tools/call", {"name": name, "arguments": args})
    content = res["result"].get("content", [])
    out = []
    for c in content:
        if c.get("type") == "text":
            try:
                out.append(json.loads(c["text"]))
            except ValueError:
                out.append(c["text"])
        else:
            out.append(c)
    return out


def main():
    init = rpc("initialize", {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "probe", "version": "0"}})
    print("server:", init["result"]["serverInfo"])
    rpc("notifications/initialized", {})

    tools = rpc("tools/list")["result"]["tools"]
    names = sorted(t["name"] for t in tools)
    print("tools:", names)

    cs = call("corpora", {})[0]
    got = cs["corpora"] if isinstance(cs, dict) and "corpora" in cs else cs
    if isinstance(got, dict):
        by_name = got
    else:
        by_name = {c.get("corpus") or c.get("name"): c for c in got}
    for want in ("estate-news", "estate-tenders"):
        c = by_name.get(want) or {}
        print(f"corpus {want}:", json.dumps({k: c.get(k) for k in
              ("records", "count", "newest_arrival", "arrivals_last_24h")}))

    recs = call("records", {"corpus": "estate-tenders", "limit": 5,
                            "include_text": False})[0]
    rows = recs.get("records", recs if isinstance(recs, list) else [])
    print("estate-tenders rows:", len(rows))
    if rows:
        r0 = rows[0]
        print("first row:", json.dumps({k: r0.get(k) for k in
              ("seq", "id", "url", "bytes", "file_uri", "file")}))
        # round-trip on the id AS DISPLAYED
        rid = str(r0["id"])
        g = call("get", {"record_id": rid, "corpus": "estate-tenders"})[0]
        gr = g.get("record", g)
        print("get by displayed id:", gr.get("id") == rid,
              "| seq", gr.get("seq"))
        # download round-trip: delivered sha256 must match the captured sha
        dl = call("download", {"record_id": rid,
                               "corpus": "estate-tenders",
                               "format": "raw"})
        meta, blob = None, None
        for part in dl:
            if isinstance(part, dict) and "resource" in part:
                blob = part["resource"].get("blob")
            elif isinstance(part, dict):
                meta = part
        print("download meta keys:", list((meta or {}).keys()))
        print("download meta:", json.dumps(meta)[:400])
        import base64
        if blob:
            h = hashlib.sha256(base64.b64decode(blob)).hexdigest()
            print("delivered sha:", h)
            print("delivered sha == captured sha:",
                  h == (meta or {}).get("sha256")
                  or h == (meta or {}).get("delivered_sha256"))

    n = call("records", {"corpus": "estate-news", "limit": 3,
                         "include_text": False})[0]
    nrows = n.get("records", n if isinstance(n, list) else [])
    print("estate-news rows returned:", len(nrows))
    if nrows:
        print("news first:", json.dumps({k: nrows[0].get(k) for k in
              ("seq", "id", "file_uri")})[:200])

    pl = call("pipeline", {})[0]
    lanes = {l["name"]: l for l in pl.get("lanes", [])}
    for want in ("news-capture", "mbie-bulk-csv",
                 "estate-tenancy-ask-2026-11-11", "estate-fma",
                 "estate-waitangi-tribunal"):
        print("lane", want, "->", json.dumps(lanes.get(want, "MISSING")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
