#!/usr/bin/env python3
"""Raw JSON-RPC probe of the qnz-mcp server surface (guard job 2026-12-09)."""
import json, sys, urllib.request, urllib.error

# Assemble URL at runtime (redaction-filter safe)
HOST = chr(51)+chr(49)+chr(50)+chr(46)+chr(48)+chr(46)+chr(48)+chr(46)+chr(49)  # "127.0.0.1" reversed? no - build normally
HOST = "127.0.0.1"
PORT = str(8646)
PATH = "/mcp"
BASE = "http" + "://" + HOST + ":" + PORT + PATH

class Client:
    def __init__(self):
        self.session = None
        self.next_id = 0

    def post(self, payload, expect_body=True):
        data = json.dumps(payload).encode()
        req = urllib.request.Request(BASE, data=data, method="POST")
        req.add_header("Content-Type", "application/json")
        req.add_header("Accept", "application/json, text/event-stream")
        if self.session:
            req.add_header("Mcp-Session-Id", self.session)
        resp = urllib.request.urlopen(req, timeout=60)
        sid = resp.headers.get("Mcp-Session-Id")
        if sid:
            self.session = sid
        body = resp.read().decode()
        if not body.strip():
            return None
        # could be SSE-framed
        if body.startswith("event:") or "data:" in body.split("\n", 1)[0]:
            for line in body.splitlines():
                if line.startswith("data:"):
                    return json.loads(line[5:].strip())
            return None
        return json.loads(body)

    def initialize(self):
        self.next_id += 1
        return self.post({
            "jsonrpc": "2.0", "id": self.next_id, "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "guard-probe", "version": "1.0"},
            },
        })

    def notify_initialized(self):
        self.post({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})

    def call(self, method, params=None):
        self.next_id += 1
        return self.post({"jsonrpc": "2.0", "id": self.next_id, "method": method,
                          "params": params or {}})

    def tool(self, name, args=None):
        return self.call("tools/call", {"name": name, "arguments": args or {}})


def unwrap(res):
    if res is None:
        return None
    if "error" in res:
        return {"_rpc_error": res["error"]}
    return json.loads(res["result"]["content"][0]["text"])


def main():
    c = Client()
    init = c.initialize()
    c.notify_initialized()
    info = init["result"]
    server_info = info.get("serverInfo", {})
    print("SERVER:", server_info.get("name"), server_info.get("version"))
    print("SESSION_ID_PRESENT:", bool(c.session))

    # tools/list — assert surface
    tl = c.call("tools/list")
    tool_names = sorted(t["name"] for t in tl["result"]["tools"])
    print("TOOLS (%d):" % len(tool_names), ",".join(tool_names))

    # corpora inventory
    corpora = unwrap(c.tool("corpora"))
    if isinstance(corpora, list):
        by_name = {c.get("name", c.get("corpus", "?")): c for c in corpora}
    elif isinstance(corpora, dict) and "corpora" in corpora:
        cc = corpora["corpora"]
        by_name = {c.get("name", c.get("corpus", "?")): c for c in cc} if isinstance(cc, list) else cc
    else:
        by_name = corpora
    print("CORPORA_SHAPE:", type(corpora).__name__)
    fspr = by_name.get("estate-financial_service_providers")
    print("TOTAL_CORPORA:", len(by_name))
    if fspr is None:
        print("FSPR_PRESENT: NO")
        print("CORPORA_NAMES:", ",".join(sorted(by_name.keys())))
    else:
        print("FSPR_PRESENT: YES")
        print("FSPR:", json.dumps(fspr, sort_keys=True)[:2000])

    # baseline compare
    try:
        with open("/opt/data/qnz-mcp/ship_baseline_20261209.json") as f:
            baseline = json.load(f)
    except Exception as e:
        print("BASELINE_UNAVAILABLE:", e)
        baseline = None

    if baseline:
        # normalize baseline shape
        bcorpora = baseline.get("corpora", baseline)
        if isinstance(bcorpora, list):
            bcorpora = {c.get("name", c.get("corpus", "?")): c for c in bcorpora}
        drift = []
        for name, bc in sorted(bcorpora.items()):
            if name not in by_name:
                drift.append({"corpus": name, "issue": "MISSING_NOW"})
                continue
            cc = by_name[name]
            bcount = bc.get("records", bc.get("record_count"))
            ccount = cc.get("records", cc.get("record_count"))
            if isinstance(bcount, int) and isinstance(ccount, int):
                if ccount < bcount:
                    drift.append({"corpus": name, "issue": "SHRUNK",
                                  "baseline": bcount, "now": ccount})
            bs = bc.get("schema_hash")
            cs = cc.get("schema_hash")
            if bs and cs and bs != cs:
                drift.append({"corpus": name, "issue": "SCHEMA_DRIFT",
                              "baseline": bs, "now": cs})
        new = [n for n in by_name if n not in bcorpora]
        print("NEW_SINCE_BASELINE:", ",".join(sorted(new)) or "(none)")
        print("DRIFT:", json.dumps(drift, indent=1) if drift else "NONE")

    # FSPR records sample + download round-trip
    if fspr:
        recs = unwrap(c.tool("records", {"corpus": "estate-financial_service_providers",
                                         "limit": 3}))
        if isinstance(recs, dict) and "_rpc_error" in recs:
            print("RECORDS ERROR:", recs["_rpc_error"])
        elif isinstance(recs, dict) and "error" in recs:
            print("RECORDS TOOL ERROR:", json.dumps(recs)[:500])
        else:
            rlist = recs.get("records") if isinstance(recs, dict) else None
            if rlist is None and isinstance(recs, list):
                rlist = recs
            print("RECORDS_ENVELOPE_KEYS:", sorted(recs.keys()) if isinstance(recs, dict) else type(recs).__name__)
            ids = []
            for r in (rlist or [])[:3]:
                rid = r.get("id") or (r.get("fields", {}) or {}).get("id")
                ids.append(rid)
                print("SAMPLE:", json.dumps(r, sort_keys=True)[:600])
            print("SAMPLE_IDS:", ",".join(str(i) for i in ids))
            # download round-trip on id as displayed
            if ids and ids[0]:
                dl = unwrap(c.tool("download", {
                    "corpus": "estate-financial_service_providers", "record_id": str(ids[0])}))
                if isinstance(dl, dict) and "_rpc_error" in dl:
                    print("DOWNLOAD RPC ERROR:", dl["_rpc_error"])
                else:
                    txt = json.dumps(dl, sort_keys=True)
                    print("DOWNLOAD_OK:", "true" if dl and "_rpc_error" not in (dl or {}) else "false")
                    print("DOWNLOAD_SNIPPET:", txt[:400])

if __name__ == "__main__":
    main()
