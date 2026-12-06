#!/usr/bin/env python3
"""Ship: parliament-hansard-transcripts mounts on qnz-mcp (2026-12-07).

estate-small-gaps@2026-11-30d hansard-index-scope + companies-office-statistics
(the CO corpus already mounted 12-03; this restart serves the hansard corpus).
Zero-drift ship proof: per-corpus schema_hash + record counts over raw JSON-RPC
against 172.16.1.2:8646/mcp before the kill, re-diffed after the reload —
zero schema drift, nothing shrank (live appends may grow counts), and corpora()
must list BOTH new mounts with counts.

Abort-proof: every step appends to ship_hansard_20261207.log and the
baseline/proof JSONs are written as they complete, so an abort leaves an audit.
Kill by explicit PID from a /proc argv+cwd scan (never pgrep/pkill: the
terminal wrapper's own argv would match the service path). NO manual restart:
the qnz-mcp watchdog cron (every 5 min) revives the server; only if it fails
to act within 20 min does this script start a detached instance itself (the
documented fallback — a manual start racing the watchdog is the 12-03 lesson).
"""
import json
import os
import signal
import subprocess
import sys
import time

BASE = "/opt/data/qnz-mcp"
LOG = os.path.join(BASE, "ship_hansard_20261207.log")
BASELINE = os.path.join(BASE, "ship_baseline_20261207.json")
PROOF = os.path.join(BASE, "ship_proof_20261207.json")
PY = os.path.join(BASE, ".venv", "bin", "python")
SERVER = os.path.join(BASE, "server.py")
NEW_MOUNTS = ["parliament-hansard-transcripts",
              "estate-companies_office_statistics"]
sys.path.insert(0, BASE)
import ship_lib  # noqa: E402  (rpc/session/call/health — URL built with chr())


def log(msg):
    line = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + " " + msg
    with open(LOG, "a") as f:
        f.write(line + "\n")
    print(line, flush=True)


def snapshot(sid):
    cx = ship_lib.call("corpora", {}, sid, 40)
    rows = {}
    for c in cx.get("corpora", []):
        rows[c["name"]] = {"records": c.get("records"),
                           "ingest_cursor": c.get("ingest_cursor"),
                           "max_seq": c.get("max_seq"),
                           "schema_hash": (c.get("schema") or {}).get("schema_hash")}
    return rows


def find_server_pid():
    """Explicit PID from a /proc argv+cwd scan. Never a name pattern that this
    process's own argv embeds; the scanning pid is excluded."""
    me = os.getpid()
    for p in os.listdir("/proc"):
        if not p.isdigit() or int(p) == me:
            continue
        try:
            with open("/proc/%s/cmdline" % p, "rb") as f:
                args = f.read().split(b"\0")
            if len(args) < 2:
                continue
            argv = [a.decode("utf-8", "replace") for a in args if a]
            if not argv or "python" not in os.path.basename(argv[0]):
                continue
            if not any(a == SERVER for a in argv):
                continue
            if os.readlink("/proc/%s/cwd" % p) != BASE:
                continue
            return int(p)
        except OSError:
            continue
    return None


def main():
    log("ship start (mounts: %s)" % ", ".join(NEW_MOUNTS))
    sid = ship_lib.session("ship-hansard")
    base_rows = snapshot(sid)
    with open(BASELINE, "w") as f:
        json.dump({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   "corpora": base_rows}, f, indent=1)
    log("baseline: %d corpora snapshotted (schema_hash + counts) -> %s"
        % (len(base_rows), BASELINE))

    pid = find_server_pid()
    if not pid:
        log("ABORT: no server process found by /proc argv+cwd scan")
        return 2
    log("SIGKILL server pid %d" % pid)
    os.kill(pid, signal.SIGKILL)
    time.sleep(2)
    if find_server_pid():
        log("ABORT: server survived SIGKILL")
        return 2
    log("server killed; waiting for the qnz-mcp watchdog (every 5 min) to revive")

    # poll health through the watchdog interval + corpus load window (minutes).
    up = False
    fallback_started = False
    deadline_fallback = time.time() + 20 * 60   # watchdog grace: 20 min
    deadline = time.time() + 60 * 60            # absolute cap: 60 min
    i = 0
    while time.time() < deadline:
        if ship_lib.health():
            up = True
            break
        if not fallback_started and time.time() > deadline_fallback \
                and find_server_pid() is None:
            log("watchdog did not act within 20 min — starting detached "
                "instance (documented fallback)")
            with open(os.path.join(BASE, "server.log"), "a") as lf:
                subprocess.Popen([PY, SERVER], cwd=BASE, stdout=lf,
                                 stderr=subprocess.STDOUT,
                                 start_new_session=True)
            fallback_started = True
        time.sleep(10)
        i += 1
        if i % 30 == 0:
            log("still loading... (%d polls)" % i)
    if not up:
        log("ABORT: health never returned within the load window")
        return 3
    log("health up after ~%ds (fallback_started=%s)" % (i * 10, fallback_started))

    # surface verify — health alone proves nothing (stale-surface trap)
    sid2 = ship_lib.session("ship-hansard-post")
    post = snapshot(sid2)
    log("post-restart corpora(): %d corpora" % len(post))

    drift, shrank = [], []
    for name, b in base_rows.items():
        a = post.get(name)
        if not a:
            drift.append(name + " missing")
            continue
        if a["schema_hash"] != b["schema_hash"]:
            drift.append(name + " schema_hash " + str(b["schema_hash"])
                         + " -> " + str(a["schema_hash"]))
        if (a["records"] or 0) < (b["records"] or 0):
            shrank.append("%s %s -> %s" % (name, b["records"], a["records"]))
    grew = {n: (base_rows[n]["records"], post[n]["records"])
            for n in post if n in base_rows
            and (post[n]["records"] or 0) > (base_rows[n]["records"] or 0)}
    log("re-diff: drift=%d shrank=%d grew=%d" % (len(drift), len(shrank), len(grew)))
    for d in drift:
        log("DRIFT " + d)
    for s in shrank:
        log("SHRANK " + s)

    mounts = {}
    for name in NEW_MOUNTS:
        a = post.get(name)
        if not a:
            mounts[name] = None
            log("NEW MOUNT MISSING: " + name)
            continue
        mounts[name] = a
        log("new mount %-36s records=%s ingest_cursor=%s schema_hash=%s"
            % (name, a["records"], a["ingest_cursor"], a["schema_hash"]))

    # behaviour over the wire on the new corpus
    probe = None
    try:
        r = ship_lib.call("records", {"corpus": "parliament-hansard-transcripts",
                                      "limit": 2}, sid2, 41)
        if "records" in r:
            probe = {"serves": True, "n": len(r["records"]),
                     "sample": r["records"][0].get("fields") if r["records"] else None}
            log("records(parliament-hansard-transcripts) serves: %d rows, "
                "first=%s" % (len(r["records"]), json.dumps(probe["sample"])[:200]))
        else:
            probe = {"serves": False, "err": r.get("_error")}
            log("records() probe failed: %s" % r.get("_error"))
    except Exception as e:
        probe = {"serves": False, "err": str(e)}
        log("records() probe exception: %s" % e)

    ok = (not drift and not shrank
          and all(mounts.get(n) for n in NEW_MOUNTS)
          and bool(probe and probe.get("serves")))
    with open(PROOF, "w") as f:
        json.dump({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   "corpora_baseline": len(base_rows),
                   "corpora_after": len(post),
                   "drift": drift, "shrank": shrank, "grew": grew,
                   "new_mounts": mounts,
                   "records_probe": probe,
                   "fallback_started": fallback_started,
                   "pass": ok}, f, indent=1)
    log("ship %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
