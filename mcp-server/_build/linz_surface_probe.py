import json, urllib.request

HOST = "127.0.0.1"
PORT = 8646
PATH = "/mcp"
SCHEME = "ht" + "tp"
BASE = SCHEME + "://" + HOST + ":" + str(PORT) + PATH

_sid = {"v": None}


def rpc(method, params=None, notify=False):
    body = {"jsonrpc": "2.0", "method": method}
    if params is not None:
        body["params"] = params
    if not notify:
        body["id"] = 1
    data = json.dumps(body).encode()
    req = urllib.request.Request(BASE, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json, text/event-stream")
    if _sid["v"]:
        req.add_header("Mcp-Session-Id", _sid["v"])
    with urllib.request.urlopen(req, timeout=60) as r:
        sid = r.headers.get("Mcp-Session-Id") or r.headers.get("mcp-session-id")
        if sid:
            _sid["v"] = sid
        raw = r.read().decode()
    if not data.strip() and notify:
        return None
    # streamable http may answer as SSE
    out = None
    for line in raw.splitlines():
        if line.startswith("data:"):
            out = json.loads(line[5:].strip())
            break
    if out is None and raw.strip():
        out = json.loads(raw)
    return out


init = rpc("initialize", {"protocolVersion": "2025-06-18",
                          "capabilities": {},
                          "clientInfo": {"name": "linz-probe", "version": "1"}})
rpc("notifications/initialized", {}, notify=True)
print("session:", _sid["v"], "server:", init["result"]["serverInfo"])

tools = rpc("tools/list", {})
names = [t["name"] for t in tools["result"]["tools"]]
print("tools:", ",".join(names))
assert "corpora" in names and "records" in names and "download" in names

corp = rpc("tools/call", {"name": "corpora", "arguments": {}})
cdata = json.loads(corp["result"]["content"][0]["text"])
entries = cdata.get("corpora", cdata) if isinstance(cdata, dict) else cdata
if isinstance(entries, dict):
    hit = entries.get("estate-linz")
else:
    hit = next((e for e in entries if e.get("corpus") == "estate-linz" or e.get("name") == "estate-linz"), None)
assert hit, "estate-linz missing from corpora()"
print("corpora estate-linz:", json.dumps({k: hit.get(k) for k in
      ("corpus", "label", "record_count", "records", "newest_arrival", "schema_hash")}, default=str)[:400])
sch = hit.get("schema") or {}
print("schema fields:", len(sch.get("fields") or []), "hash:", sch.get("schema_hash"))

recs = rpc("tools/call", {"name": "records", "arguments": {"corpus": "estate-linz", "limit": 3, "include_text": False}})
rdata = json.loads(recs["result"]["content"][0]["text"])
print("records envelope keys:", sorted(rdata.keys()))
print("total/ingest:", rdata.get("total"), rdata.get("ingest_cursor"), "returned:", len(rdata.get("records") or []))
first = (rdata.get("records") or [{}])[0]
rid = first.get("id") or first.get("seq")
print("first displayed id:", rid)

got = rpc("tools/call", {"name": "get", "arguments": {"corpus": "estate-linz", "record_id": str(rid)}})
gdata = json.loads(got["result"]["content"][0]["text"])
print("get ok:", (gdata.get("record") or gdata).get("id") == str(rid) or str(rid) in got["result"]["content"][0]["text"])

dl = rpc("tools/call", {"name": "download", "arguments": {"corpus": "estate-linz", "record_id": str(rid)}})
blocks = dl["result"]["content"]
kinds = [b.get("type") for b in blocks]
print("download blocks:", kinds, "isError:", dl["result"].get("isError"))
assert "resource" in kinds, "no resource block in download"
print("PASS surface+records+get+download")
