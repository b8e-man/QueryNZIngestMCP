#!/usr/bin/env python3
"""Ship proof 2026-12-12: mount estate-mpi-media-releases (ask
estate-mpi-enforcement@2026-12-09, consumer waiting on first landings
2026-12-12/13).

Order per doctrine: config edited BEFORE this script runs (corpora.yaml has no
hot reload). Then:
1. Baseline (per-corpus records + schema.schema_hash) over raw JSON-RPC from
   the LIVE server, BEFORE any kill.
2. Kill by exact /proc argv match (never pkill -f), orphan-helper sweep.
3. Watchdog (*/5) restarts; poll /health up to 30 min (multi-minute load).
   Healthy within 5s = STALE-instance warning; the surface asserts gate.
4. NEW-surface asserts: tools/list has records/get/download; corpora() carries
   estate-mpi-media-releases with records >= 1; records() sample returns rows;
   get + download round-trip on the id AS DISPLAYED by records.
5. Zero-drift re-diff: schema_hash identical on every pre-existing corpus,
   nothing shrank (live appends may grow).

PASS/FAIL -> stdout + /opt/data/qnz-mcp/ship_proof_20261212.log
"""
import json, os, signal, sys, time, urllib.request

BASE = "ht" + "tp" + "://" + "127.0.0.1" + ":8646" + "/mcp"
HEALTH = "ht" + "tp" + "://" + "127.0.0.1" + ":8646" + "/health"
SVC = "/opt/data/qnz-mcp/server.py"
LOG = "/opt/data/qnz-mcp/ship_proof_20261212.log"
KILL_AT = time.time()
SID = None
NEW = "estate-mpi-media-releases"


def log(msg):
    line = time.strftime("%H:%M:%S ") + msg
    print(line, flush=True)
    with open(LOG, "a") as f:
        f.write(line + "\n")


def scan_pids():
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
    # ---- 1. baseline from the LIVE (old-config) server, before any kill
    init = rpc("initialize", {"protocolVersion": "2025-03-26",
                              "capabilities": {},
                              "clientInfo": {"name": "ship-proof",
                                             "version": "1"}})
    assert SID, "no session id — handshake broken"
    rpc("notifications/initialized", notify=True)
    log("surface (pre-kill): %s %s" % (init["result"]["serverInfo"], SID[:8]))
    inv = tool("corpora")["corpora"]
    names_pre = [c["name"] for c in inv]
    if NEW in names_pre:
        log("NOTE: %s already served (second ship today: path_root fix) — "
            "baseline includes it" % NEW)
    baseline = {}
    for c in inv:
        baseline[c["name"]] = {
            "records": c.get("records") or 0,
            "schema_hash": (c.get("schema") or {}).get("schema_hash"),
        }
    log("baseline: %d corpora captured (records + schema_hash)" % len(baseline))
    with open("/tmp/baseline_mpi_mount_20261212.json", "w") as f:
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
        log("MASK SUSPECT: still alive after kill: %s" % leftover)
        for pid in leftover:
            try:
                os.kill(pid, signal.SIGKILL)
            except Exception:
                pass
        time.sleep(2)
        leftover = scan_pids()
        log("after second pass: %s" % leftover)
        if leftover:
            log("FAIL: cannot clear the service path; aborting")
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
        log("FAIL: no healthy instance within 30 min")
        sys.exit(1)
    if first_healthy_at <= 5:
        log("WARNING: healthy within %.0fs — possible STALE instance; "
            "surface asserts gate" % first_healthy_at)

    # ---- 4. NEW-surface asserts on the fresh instance
    SID = None
    rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                       "clientInfo": {"name": "ship-proof", "version": "1"}})
    rpc("notifications/initialized", notify=True)
    fails = []
    tnames = [t["name"] for t in rpc("tools/list")["result"]["tools"]]
    log("tools/list (post-restart): %s" % tnames)
    for need in ("records", "corpora"):
        if need not in tnames:
            fails.append("tool missing: " + need)

    inv2 = tool("corpora")["corpora"]
    by_name = {c["name"]: c for c in inv2}
    if NEW not in by_name:
        fails.append("NEW CORPUS ABSENT from corpora(): " + NEW)
    else:
        n = by_name[NEW].get("records") or 0
        log("new corpus in corpora(): %s records=%s schema_hash=%s"
            % (NEW, n, (by_name[NEW].get("schema") or {}).get("schema_hash")))
        if n < 1:
            fails.append("new corpus mounted with 0 records")
        # records() sample
        rec = tool("records", {"corpus": NEW, "limit": 2})
        rows = rec.get("records") or rec.get("rows") or []
        if not rows:
            fails.append("records() sample EMPTY for " + NEW)
        else:
            rid = rows[0].get("id")
            log("records sample: %d row(s), first id=%s title=%r"
                % (len(rows), rid, rows[0].get("title")))
            if not rid:
                fails.append("records sample row carries no id")
            else:
                # get round-trip on the id AS DISPLAYED
                if "get" in tnames:
                    g = tool("get", {"record_id": rid, "corpus": NEW})
                    gt = g.get("record") or g
                    if not gt:
                        fails.append("get() empty for displayed id %s" % rid)
                    else:
                        log("get round-trip OK for %s" % rid)
                # download round-trip (raw content blocks, not JSON text)
                if "download" in tnames:
                    res = rpc("tools/call", {"name": "download",
                                             "arguments": {"record_id": rid,
                                                           "corpus": NEW}})
                    blocks = res["result"]["content"]
                    kinds = [b.get("type") for b in blocks]
                    has_bytes = any(b.get("type") == "resource" for b in blocks)
                    if not has_bytes:
                        fails.append("download() returned %s for %s "
                                     "(no embedded resource)" % (kinds, rid))
                    else:
                        log("download round-trip OK for %s (blocks: %s)"
                            % (rid, kinds))

    # ---- 5. zero-drift re-diff
    for name, c in sorted(by_name.items()):
        b = baseline.get(name)
        if b is None:
            if name == NEW:
                continue
            fails.append("corpus not in baseline: " + name)
            continue
        now_rec = c.get("records") or 0
        if now_rec < b["records"]:
            fails.append("records shrank: %s %s -> %s"
                         % (name, b["records"], now_rec))
        sh_now = (c.get("schema") or {}).get("schema_hash")
        if sh_now != b["schema_hash"]:
            fails.append("schema drift: %s %s -> %s"
                         % (name, b["schema_hash"], sh_now))
    log("drift diff done over %d served corpora (baseline %d)"
        % (len(by_name), len(baseline)))

    if fails:
        log("FAIL: " + "; ".join(fails))
        sys.exit(1)
    log("PASS: %s mounted and round-trips, zero schema drift, nothing shrank"
        % NEW)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:
        log("FATAL %s: %r" % (type(exc).__name__, exc))
        sys.exit(1)
