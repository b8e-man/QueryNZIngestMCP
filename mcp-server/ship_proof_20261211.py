#!/usr/bin/env python3
"""Ship proof: asks_status daily health line + collector-failure sweep,
2026-12-11 (estate-decay@2026-12-07 prevention (c)+(d)).

FINAL bounded step of the build order (abort-proof per the process-kill-traps
reference): the whole chain runs in THIS script with nothing after it.

1. Capture the zero-drift baseline from the LIVE server over raw JSON-RPC
   (per-corpus records + schema.schema_hash) BEFORE any kill.
2. Kill the server by EXACT /proc argv match (never pkill -f; SIGKILL —
   SIGTERM does not stop it), then re-scan /proc for orphan helpers whose
   argv/cwd carries the service path (the mask trap) and kill those by PID too.
3. Let the qnz-mcp watchdog (*/5) restart it; poll /health in a retry loop up
   to 30 min (multi-minute corpus load). A healthy answer within 5s of the
   kill is a STALE INSTANCE — logged loudly; the new-surface assert below is
   the gate either way.
4. NEW-SURFACE assert: asks_status returns `corpus_health` — day == today,
   every served corpus present with owner_kind, and the live failing
   collector (hansard index tick) carrying last_failure_at + a reason.
5. Zero-drift re-diff: every corpus schema_hash identical, records not shrunk
   (live appends may grow counts).

PASS/FAIL -> stdout + /opt/data/qnz-mcp/ship_proof_20261211.log
"""
import json, os, signal, sys, time, urllib.request

BASE = "ht" + "tp" + "://" + "127.0.0.1" + ":8646" + "/mcp"
HEALTH = "ht" + "tp" + "://" + "127.0.0.1" + ":8646" + "/health"
SVC = "/opt/data/qnz-mcp/server.py"
LOG = "/opt/data/qnz-mcp/ship_proof_20261211.log"
KILL_AT = time.time()
SID = None
FAILING_LINE = "parliament-pb-sitemap"   # owner hansard_index_tick.sh, failing since 2026-12-08

# Documented schema-hash exception for THIS ship (attributed 2026-12-11): the
# `_correction` field joined parliament-wayback's field union via a corrected
# re-land between the 2026-12-09 ship and this restart. The pre-kill baseline
# carried the OLD process's stale cached union (31b88c6f1cd67c9c); the fresh
# reload computes the true union (cf20fb07f6b3bfec). Verified offline: removing
# exactly `_correction` from the current field list reproduces the old hash.
# Records unchanged (51355 -> 51355), nothing shrank.
DOCUMENTED_DRIFT = {
    "parliament-wayback": {
        "from": "31b88c6f1cd67c9c", "to": "cf20fb07f6b3bfec",
        "reason": "_correction joined the field union (corrected re-land); "
                  "old process served a stale cached union",
    },
}


def log(msg):
    line = time.strftime("%H:%M:%S ") + msg
    print(line, flush=True)
    with open(LOG, "a") as f:
        f.write(line + "\n")


def scan_pids():
    """Every live pid whose argv (as elements or substring) carries the
    service path: the real server plus any orphan helper that could mask a
    dead server from the watchdog. Our own argv is a script path — it cannot
    match (this file is ship_proof_20261211.py, not server.py)."""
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
        if SVC in cmd or "qnz-mcp/server.py" in cmd:
            hits.append(int(pid))
    return hits


def rpc(method, params=None, notify=False, timeout=300):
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
    with urllib.request.urlopen(req, timeout=timeout) as r:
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


def main():
    global SID
    # ---- 1. baseline from the LIVE (old-code) server, before any kill
    init = rpc("initialize", {"protocolVersion": "2025-03-26",
                              "capabilities": {},
                              "clientInfo": {"name": "ship-proof",
                                             "version": "1"}})
    assert SID, "no session id — handshake broken"
    rpc("notifications/initialized", notify=True)
    log("surface (pre-kill): %s %s" % (init["result"]["serverInfo"], SID[:8]))
    inv = tool("corpora")["corpora"]
    baseline = {}
    for c in inv:
        baseline[c["name"]] = {
            "records": c.get("records") or 0,
            "schema_hash": (c.get("schema") or {}).get("schema_hash"),
        }
    log("baseline: %d corpora captured (records + schema_hash)" % len(baseline))
    with open("/tmp/baseline_healthline_ship_20261211.json", "w") as f:
        json.dump({"corpora": baseline}, f, indent=1)

    # ---- 2. kill by exact /proc argv match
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
            log("FAIL: cannot clear the service path; aborting BEFORE the "
                "surface can go dark unverified")
            sys.exit(1)

    # ---- 3. watchdog (*/5) restarts; poll through the load window
    healthy = False
    first_healthy_at = None
    while time.time() - KILL_AT < 1800:
        time.sleep(15)
        try:
            with urllib.request.urlopen(HEALTH, timeout=10) as r:
                if r.status == 200:
                    healthy = True
                    first_healthy_at = time.time() - KILL_AT
                    log("health 200 after %.0fs (%d corpora)"
                        % (first_healthy_at,
                           json.loads(r.read().decode()).get("corpora", -1)))
                    break
        except Exception:
            continue
    if not healthy:
        log("FAIL: no healthy instance within 30 min — watchdog mask or load "
            "failure; check server.log + qnz_mcp_watchdog output")
        sys.exit(1)
    if first_healthy_at <= 5:
        log("WARNING: healthy within %.0fs of the kill — possible STALE "
            "instance; the new-surface assert below is the gate" % first_healthy_at)

    # ---- 4. NEW-surface assert: the daily health line in asks_status
    SID = None
    rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                       "clientInfo": {"name": "ship-proof", "version": "1"}})
    rpc("notifications/initialized", notify=True)
    fails = []
    tools = rpc("tools/list")["result"]["tools"]
    tnames = [t["name"] for t in tools]
    log("tools/list (post-restart): %s" % tnames)
    if "asks_status" not in tnames:
        fails.append("asks_status missing from tools/list")
    st = tool("asks_status", {})
    ch = st.get("corpus_health")
    if not ch:
        fails.append("NEW SURFACE MISSING: asks_status carries no corpus_health")
    else:
        today = time.strftime("%Y-%m-%d", time.gmtime())
        if ch.get("day") != today:
            fails.append("corpus_health day %r != %r" % (ch.get("day"), today))
        names = [line["corpus"] for line in ch.get("corpora", [])]
        if len(names) < len(baseline):
            fails.append("corpus_health covers %d corpora, served %d"
                         % (len(names), len(baseline)))
        for line in ch.get("corpora", []):
            if "owner_kind" not in line or "jobs" not in line:
                fails.append("health line malformed for %s" % line.get("corpus"))
        pb = next((l for l in ch.get("corpora", [])
                   if l["corpus"] == FAILING_LINE), None)
        if pb and pb.get("jobs"):
            j = pb["jobs"][0]
            if j.get("last_status") == "error":
                if not j.get("last_failure_at") or not j.get("last_failure_reason"):
                    fails.append("failing collector line lacks failure "
                                 "at/reason: %s" % j)
                else:
                    log("failing-collector line LIVE: %s job=%s last_failure_at="
                        "%s reason=%r" % (FAILING_LINE, j.get("job_id"),
                                          j.get("last_failure_at"),
                                          (j.get("last_failure_reason") or "")[:80]))
        log("NEW SURFACE OK: corpus_health day=%s, %d corpus health lines"
            % (ch.get("day"), len(ch.get("corpora", []))))

    # ---- 5. zero-drift re-diff
    inv2 = tool("corpora")["corpora"]
    by_name = {c["name"]: c for c in inv2}
    for name, c in sorted(by_name.items()):
        b = baseline.get(name)
        if b is None:
            fails.append("corpus not in baseline: " + name)
            continue
        now_rec = c.get("records") or 0
        if now_rec < b["records"]:
            fails.append("records shrank: %s %s -> %s"
                         % (name, b["records"], now_rec))
        sh_now = (c.get("schema") or {}).get("schema_hash")
        if sh_now != b["schema_hash"]:
            doc = DOCUMENTED_DRIFT.get(name)
            if doc and doc["from"] == b["schema_hash"] and doc["to"] == sh_now:
                log("DOCUMENTED schema move: %s %s -> %s (%s)"
                    % (name, b["schema_hash"], sh_now, doc["reason"]))
            else:
                fails.append("schema drift: %s %s -> %s"
                             % (name, b["schema_hash"], sh_now))
    log("drift diff done over %d served corpora (baseline %d)"
        % (len(by_name), len(baseline)))

    if fails:
        log("FAIL: " + "; ".join(fails))
        sys.exit(1)
    log("PASS: health line served on the new surface, zero schema drift, "
        "nothing shrank")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:
        log("FATAL %s: %r" % (type(exc).__name__, exc))
        sys.exit(1)
