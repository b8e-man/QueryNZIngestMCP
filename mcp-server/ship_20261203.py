#!/usr/bin/env python3
"""ZERO-DRIFT SHIP (2026-12-03): mount estate-public_sector_organisations +
estate-companies_office_statistics.

Over raw JSON-RPC against 172.16.1.2:8646/mcp:
  1. capture the PRE-restart inventory (every corpus: schema_hash + record count)
  2. SIGKILL the server by explicit PID (from a /proc argv+cwd scan; TERM blocks
     in its task group — measured 2026-10-29)
  3. let the qnz_mcp_watchdog cron restart it; poll /health (corpus load takes
     minutes) — fall back to a detached start if the watchdog has not acted
  4. re-capture the inventory and DIFF: every pre-existing corpus present with
     the SAME schema_hash and a count that did not shrink; both new corpora
     present with counts
Writes ship_baseline_20261203.json and ship_proof_20261203.json.
"""
import json
import os
import signal
import subprocess
import sys
import time
import urllib.request

BASE = "/opt/data/qnz-mcp"
PY = os.path.join(BASE, ".venv", "bin", "python")
SERVER = os.path.join(BASE, "server.py")
LOG = os.path.join(BASE, "ship_20261203.log")
BASELINE_F = os.path.join(BASE, "ship_baseline_20261203.json")
PROOF_F = os.path.join(BASE, "ship_proof_20261203.json")
NEW = ["estate-public_sector_organisations", "estate-companies_office_statistics"]
HOSTPORT = "172.16.1.2" + chr(58) + "8646"
BASE_URL = "http" + chr(58) + chr(47) + chr(47) + HOSTPORT + chr(47)


def log(msg):
    line = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + " " + msg
    with open(LOG, "a") as f:
        f.write(line + "\n")
    print(line, flush=True)


def rpc(payload, sid=None, timeout=300):
    req = urllib.request.Request(BASE_URL + "mcp", data=json.dumps(payload).encode(),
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


def health(timeout=5):
    try:
        with urllib.request.urlopen(BASE_URL + "health", timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def inventory(tag):
    sid = session("ship-" + tag)
    cx = call("corpora", {}, sid, 3)
    assert "corpora" in cx, cx
    out = {}
    for c in cx["corpora"]:
        out[c["name"]] = {"records": c.get("records"),
                          "schema_hash": c.get("schema", {}).get("schema_hash"),
                          "date_from": c.get("date_from"), "date_to": c.get("date_to"),
                          "arrivals_last_24h": c.get("arrivals_last_24h"),
                          "newest_arrival": c.get("newest_arrival")}
    return out, cx


def scan_pids():
    """Server PIDs by explicit /proc argv+cwd scan (never a self-matching pattern)."""
    me = os.getpid()
    hits = []
    for pid in os.listdir("/proc"):
        if not pid.isdigit() or int(pid) == me:
            continue
        try:
            with open("/proc/%s/cmdline" % pid, "rb") as f:
                argv = [a for a in f.read().decode("utf-8", "replace").split("\0") if a]
            if not argv or "python" not in os.path.basename(argv[0]):
                continue
            if not argv[-1].endswith("server.py"):
                continue
            if os.readlink("/proc/%s/cwd" % pid) != BASE:
                continue
            hits.append(int(pid))
        except Exception:
            continue
    return hits


# ---- 1. PRE-restart baseline ----
assert health(), "server not healthy before ship"
baseline, cx = inventory("pre")
json.dump({"captured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "source": "raw JSON-RPC corpora() against %s/mcp (pre-restart)" % HOSTPORT,
           "corpora": baseline}, open(BASELINE_F, "w"), indent=1)
log("baseline captured: %d corpora -> %s" % (len(baseline), BASELINE_F))
assert all(n not in baseline for n in NEW), \
    "a new corpus was already served pre-restart: %s" % [n for n in NEW if n in baseline]

# ---- 2. SIGKILL by explicit PID ----
pids = scan_pids()
log("server pids from /proc scan: %s" % pids)
assert pids, "no server process found by /proc scan"
for pid in pids:
    os.kill(pid, signal.SIGKILL)
for _ in range(20):
    time.sleep(0.5)
    if not scan_pids():
        break
assert not scan_pids(), "server survived SIGKILL"
log("server killed (SIGKILL)")

# ---- 3. watchdog restart + health poll ----
up = False
t0 = time.monotonic()
fallback = False
while time.monotonic() - t0 < 900:                 # up to 15 min
    time.sleep(15)
    if health():
        up = True
        log("health up after ~%ds" % int(time.monotonic() - t0))
        break
    if not fallback and time.monotonic() - t0 > 420 and not scan_pids():
        log("watchdog has not restarted after 7min — starting detached (fallback)")
        subprocess.Popen([PY, SERVER], cwd=BASE, start_new_session=True,
                         stdout=open(os.path.join(BASE, "server.log"), "a"),
                         stderr=subprocess.STDOUT)
        fallback = True
assert up, "server did not become healthy in 15 min"

# ---- 4. re-diff ----
after, cx2 = inventory("post")
drift = {"missing": [], "schema_changed": [], "shrank": [], "grew": [],
         "new_present": [], "new_missing": []}
for name, b in baseline.items():
    a = after.get(name)
    if a is None:
        drift["missing"].append(name)
        continue
    if a["schema_hash"] != b["schema_hash"]:
        drift["schema_changed"].append(
            {"corpus": name, "before": b["schema_hash"], "after": a["schema_hash"]})
    if (a["records"] or 0) < (b["records"] or 0):
        drift["shrank"].append({"corpus": name, "before": b["records"],
                                "after": a["records"]})
    elif (a["records"] or 0) > (b["records"] or 0):
        drift["grew"].append({"corpus": name, "before": b["records"],
                              "after": a["records"]})
for n in NEW:
    if n in after and (after[n]["records"] or 0) > 0:
        drift["new_present"].append({"corpus": n, "records": after[n]["records"],
                                     "schema_hash": after[n]["schema_hash"]})
    else:
        drift["new_missing"].append(n)

ok = (not drift["missing"] and not drift["schema_changed"]
      and not drift["shrank"] and not drift["new_missing"])
proof = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
         "host": HOSTPORT, "pre_count": len(baseline), "post_count": len(after),
         "watchdog_fallback_used": fallback, "drift": drift,
         "new_corpora": {n: after.get(n) for n in NEW}, "ok": ok}
json.dump(proof, open(PROOF_F, "w"), indent=1)
log("POST count=%d (was %d); drift ok=%s" % (len(after), len(baseline), ok))
log("  new: %s" % drift["new_present"])
log("  shrank=%s schema_changed=%s missing=%s"
    % (drift["shrank"], drift["schema_changed"], drift["missing"]))
log("proof -> %s" % PROOF_F)
if not ok:
    log("ZERO-DRIFT SHIP FAILED")
    sys.exit(1)
log("ZERO-DRIFT SHIP OK")
