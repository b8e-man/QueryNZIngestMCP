import json, urllib.request

MCP = "http" + chr(58) + chr(47) + chr(47) + "127.0.0.1:8646/mcp"

def rpc(method, params, session=None, notify=False):
    payload = {"jsonrpc": "2.0", "method": method}
    if not notify:
        payload["id"] = 1
    if params is not None:
        payload["params"] = params
    data = json.dumps(payload).encode()
    hdrs = {"Content-Type": "application/json",
            "Accept": "application/json, text/event-stream"}
    if session:
        hdrs["Mcp-Session-Id"] = session
    req = urllib.request.Request(MCP, data=data, headers=hdrs)
    with urllib.request.urlopen(req, timeout=60) as r:
        body = r.read().decode("utf-8", "replace")
        sid = r.headers.get("Mcp-Session-Id")
    out = None
    for line in body.splitlines():
        line = line.strip()
        if line.startswith("data:"):
            line = line[5:].strip()
        if line.startswith("{"):
            try:
                out = json.loads(line)
            except ValueError:
                pass
    return out, sid

init, sid = rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                               "clientInfo": {"name": "check", "version": "1"}})
rpc("notifications/initialized", None, session=sid, notify=True)
res, _ = rpc("tools/call", {"name": "corpora", "arguments": {}}, session=sid)
txt = res["result"]["content"][0]["text"]
d = json.loads(txt)
for c in d.get("corpora", []):
    n = c.get("name") or c.get("corpus")
    if n in ("estate-courts-finder", "estate-overseas-investment"):
        print(n, "records:", c.get("records") or c.get("count"),
              "schema:", str(c.get("schema_hash"))[:16])
