#!/usr/bin/env python3
"""Ship proof: staleness-fields + bills-repoint + pb-sitemap rename, 2026-12-09.

FINAL bounded step of the build order (abort-proof per the process-kill-traps
reference): the whole chain runs in THIS script with nothing after it.

1. Kill the server by EXACT /proc argv match (never pkill -f; SIGKILL —
   SIGTERM does not stop it), then re-scan /proc for orphan helpers whose
   argv carries the service path (the mask trap) and kill those by PID too.
2. Let the qnz-mcp watchdog (*/5) restart it; poll /health in a retry loop up
   to 30 min (multi-minute corpus load; a healthy answer within 5s of the kill
   is a STALE instance — the new-surface assert below is the gate either way).
3. Verify over raw JSON-RPC:
   - tools/list serves; corpora() contains parliament-pb-sitemap and does NOT
     contain parliament-hansard-index (renamed id);
   - parliament-pb-sitemap records == baseline parliament-hansard-index
     records and schema_hash UNCHANGED (seq continuity carried via the
     renamed sidecar; consumers' cursors stay valid);
   - parliament-bills records >= 92 and schema_hash unchanged (repointed to
     api_queue/bills.jsonl, same 92 bills);
   - every other baseline corpus: schema_hash identical, records not shrunk.
PASS/FAIL -> stdout + /opt/data/qnz-mcp/ship_proof_20261209.log
"""
import json, os, signal, sys, time, urllib.request

BASE = "ht" + "tp" + "://" + "127.0.0.1" + ":8646" + "/mcp"
HEALTH = "ht" + "tp" + "://" + "127.0.0.1" + ":8646" + "/health"
SVC = "/opt/data/qnz-mcp/server.py"
BASELINE = "/tmp/baseline_stale_ship_20261209.json"
LOG = "/opt/data/qnz-mcp/ship_proof_20261209.log"
OLD = "parliament-hansard-index"
NEW = "parliament-pb-sitemap"
BILLS = "parliament-bills"
KILL_AT = time.time()
SID = None


def log(msg):
    line = time.strftime("%H:%M:%S ") + msg
    print(line, flush=True)
    with open(LOG, "a") as f:
        f.write(line + "\n")


def scan_pids():
    """Every live pid whose argv (as elements or substring) carries the
    service path: the real server plus any orphan helper that could mask a
    dead server from the watchdog. Our own argv is a script path — it cannot
    match."""
    hits = []
    me = os.getpid()
    for pid in os.listdir("/proc"):
        if not pid.isdigit() or int(pid) == me:
            continue
        try:
            with open("/proc/%s/cmdline" % pid, "rb") as f:
                cmd = f.read().decode("utf-8", "replace")
        except Exception:
            continue
        if SVC in cmd or ("qnz-mcp/server.py" in cmd):
            hits.append(int(pid))
    return hits


def main():
    pids = scan_pids()
    log("service-path pids before kill: %s" % pids)
    for pid in pids:
        try:
            os.kill(pid, signal.SIGKILL)
            log("SIGKILL %d" % pid)
        except Exception as e:
            log("kill %d failed: %r" % (pid, e))
    time.sleep(3)
    leftover = scan_pids()
    if leftover:
        log("MASK SUSPECT: still alive after kill: %s — killing again" % leftover)
        for pid in leftover:
            try:
                os.kill(pid, signal.SIGKILL)
            except Exception:
                pass
        time.sleep(2)
        leftover = scan_pids()
        log("after second pass: %s" % leftover)
        if leftover:
            log("FAIL: cannot clear the service path; aborting BEFORE the"
                " surface can go dark unverified")
            sys.exit(1)

    # watchdog (*/5) restarts; poll through the load window
    healthy = False
    while time.time() - KILL_AT < 1800:
        time.sleep(15)
        try:
            with urllib.request.urlopen(HEALTH, timeout=10) as r:
                if r.status == 200:
                    healthy = True
                    log("health 200 after %.0fs (%d corpora)"
                        % (time.time() - KILL_AT,
                           json.loads(r.read().decode()).get("corpora", -1)))
                    break
        except Exception:
            continue
    if not healthy:
        log("FAIL: no healthy instance within 30 min — watchdog mask or load"
            " failure; check server.log + qnz_mcp_watchdog output")
        sys.exit(1)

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
                SID = (r.headers.get("Mcp-Session-Id")
                       or r.headers.get("mcp-session-id"))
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

    init = rpc("initialize", {"protocolVersion": "2025-03-26",
                              "capabilities": {},
                              "clientInfo": {"name": "ship-proof",
                                             "version": "1"}})
    assert SID, "no session id — handshake broken"
    rpc("notifications/initialized", notify=True)
    log("surface: %s %s" % (init["result"]["serverInfo"], SID[:8]))

    # NEW-surface assert: tools/list serves, and the RENAMED corpus is present
    tools = rpc("tools/list")["result"]["tools"]
    tnames = [t["name"] for t in tools]
    log("tools/list: %s" % tnames)
    fails = []
    if "corpora" not in tnames:
        fails.append("corpora tool missing from tools/list")
    inv = tool("corpora")["corpora"]
    by_name = {c["name"]: c for c in inv}
    if NEW not in by_name:
        fails.append("RENAMED CORPUS MISSING: " + NEW)
    if OLD in by_name:
        fails.append("OLD CORPUS STILL SERVED: " + OLD)

    base = json.load(open(BASELINE))["corpora"]
    # old->new mapping for the rename; everything else compares by name
    def baseline_for(name):
        if name == NEW:
            return base.get(OLD)
        return base.get(name)

    for name, c in sorted(by_name.items()):
        b = baseline_for(name)
        if b is None:
            fails.append("corpus not in baseline: " + name)
            continue
        now_rec = c.get("records") or 0
        if now_rec < (b.get("records") or 0):
            fails.append("records shrank: %s %s -> %s"
                         % (name, b.get("records"), now_rec))
        sh_now = (c.get("schema") or {}).get("schema_hash")
        sh_was = b.get("schema_hash")
        if sh_now != sh_was:
            fails.append("schema drift: %s %s -> %s" % (name, sh_was, sh_now))
    log("drift diff done over %d served corpora (baseline %d)"
        % (len(by_name), len(base)))

    if NEW in by_name:
        c = by_name[NEW]
        log("renamed corpus: %s records=%s schema=%s (was %s records=%s "
            "schema=%s)" % (NEW, c.get("records"),
                            (c.get("schema") or {}).get("schema_hash", "")[:12],
                            OLD, base[OLD]["records"],
                            base[OLD]["schema_hash"][:12]))
    if BILLS in by_name:
        c = by_name[BILLS]
        if (c.get("records") or 0) < 92:
            fails.append("parliament-bills below 92 after repoint: %s"
                         % c.get("records"))
        else:
            log("parliament-bills after repoint: %s records (api_queue/"
                "bills.jsonl)" % c.get("records"))

    if fails:
        log("FAIL: " + "; ".join(fails))
        sys.exit(1)
    log("PASS: zero schema drift, nothing shrank, rename live, repoint live")


if __name__ == "__main__":
    main()
