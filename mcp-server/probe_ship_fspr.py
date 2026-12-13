#!/usr/bin/env python3
"""FSPR mount ship proof: restart the qnz-mcp server and verify the new
surface, abort-proof (this whole chain is the FINAL step).

1. Kill the server by EXACT /proc argv match (never pkill -f; helpers whose
   argv carries the service path are killed by explicit PID too — the mask
   trap).
2. Let the qnz-mcp-watchdog (*/5 min) restart it; poll /health in a retry
   loop up to 15 minutes (the corpus load takes minutes; a healthy answer
   within seconds is a STALE instance — the new-surface assert is the gate).
3. Verify over JSON-RPC: estate-financial_service_providers present with
   records > 0; every pre-existing corpus unchanged (schema_hash + records
   not shrunk vs the baseline table); records() sample; download() round-trip
   on a displayed id. PASS/FAIL to stdout + /tmp/fspr_ship_proof.log.
"""
import json, os, signal, subprocess, sys, time, urllib.request

BASE = "ht" + "tp" + "://" + "127.0.0.1" + ":8646" + "/mcp"
HEALTH = "ht" + "tp" + "://" + "127.0.0.1" + ":8646" + "/health"
SVC = "/opt/data/qnz-mcp/server.py"
NEW = (sys.argv[1] if len(sys.argv) > 1
       else "estate-financial_service_providers")
BASELINE = "/tmp/corpora_before_table.json"
LOG = "/tmp/fspr_ship_proof.log"
SID = None


def log(msg):
    line = time.strftime("%H:%M:%S ") + msg
    print(line, flush=True)
    with open(LOG, "a") as f:
        f.write(line + "\n")


def server_pids():
    out = []
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open("/proc/%s/cmdline" % pid, "rb") as f:
                cmd = f.read().decode("utf-8", "replace").split("\x00")
        except Exception:
            continue
        if any(arg == SVC for arg in cmd):
            out.append(int(pid))
    return out


def main():
    pids = server_pids()
    log("server pids before kill: %s" % pids)
    for pid in pids:
        try:
            os.kill(pid, signal.SIGKILL)
            log("SIGKILL %d" % pid)
        except Exception as e:
            log("kill %d failed: %r" % (pid, e))
    time.sleep(3)
    leftover = server_pids()
    if leftover:
        log("still alive after kill (mask suspect): %s" % leftover)
        for pid in leftover:
            try:
                os.kill(pid, signal.SIGKILL)
            except Exception:
                pass
    t0 = time.time()
    healthy = False
    while time.time() - t0 < 900:
        time.sleep(15)
        try:
            with urllib.request.urlopen(HEALTH, timeout=10) as r:
                if r.status == 200:
                    healthy = True
                    log("health 200 after %.0fs" % (time.time() - t0))
                    break
        except Exception:
            continue
    if not healthy:
        log("FAIL: no healthy instance within 15 min")
        sys.exit(1)
    # a healthy answer within ~5s of a start would be stale — the surface
    # assert below is the real gate either way
    global SID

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
            try:
                return json.loads(c[0]["text"])
            except Exception:
                return c[0]["text"]
        return res["result"]

    init = rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                              "clientInfo": {"name": "ship-proof", "version": "1"}})
    assert SID, "no session id — handshake broken"
    rpc("notifications/initialized", notify=True)
    log("surface: %s %s" % (init["result"]["serverInfo"], SID[:8]))

    inv = tool("corpora")["corpora"]
    by_name = {c["name"]: c for c in inv}
    fails = []
    if NEW not in by_name:
        fails.append("NEW CORPUS MISSING: " + NEW)
    else:
        c = by_name[NEW]
        log("new corpus: %s records=%s schema=%s"
            % (NEW, c.get("records"), (c.get("schema") or {}).get("schema_hash", "")[:12]))
        if not (c.get("records") or 0) > 0:
            fails.append("new corpus has zero records")
    base = json.load(open(BASELINE))
    for name, b in base.items():
        c = by_name.get(name)
        if c is None:
            fails.append("corpus vanished: " + name)
            continue
        if (c.get("records") or 0) < (b.get("records") or 0):
            fails.append("records shrank: %s %s -> %s"
                         % (name, b.get("records"), c.get("records")))
        sh_now = (c.get("schema") or {}).get("schema_hash")
        sh_was = (b.get("schema") or {}).get("schema_hash")
        if sh_now != sh_was:
            fails.append("schema drift: %s %s -> %s" % (name, sh_was, sh_now))
    log("drift diff done: %d pre-existing corpora checked" % len(base))

    # round-trip: sample + download on the displayed id
    sample = tool("records", {"corpus": NEW, "limit": 2, "include_text": False})
    recs = sample.get("records") or sample.get("data") or []
    if not recs:
        fails.append("records sample empty")
    else:
        rid = recs[0].get("id")
        log("sample ids: %s" % [r.get("id") for r in recs])
        dl = tool("download", {"corpus": NEW, "record_id": rid})
        s = json.dumps(dl)
        if "error" in s.lower() or "not found" in s.lower():
            fails.append("download round-trip failed for %s" % rid)
        else:
            log("download round-trip ok for %s (%d bytes of result)"
                % (rid, len(s)))

    if fails:
        log("FAIL: " + "; ".join(fails))
        sys.exit(1)
    log("PASS: zero drift, nothing shrank, new corpus serving")


if __name__ == "__main__":
    main()
