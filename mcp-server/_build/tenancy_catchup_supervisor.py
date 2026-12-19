#!/usr/bin/env python3
"""Bounded catch-up supervisor for the tenancy lane.

Runs the lane pass repeatedly until pending is down to the known-failed rows
or the wall clock passes the cut-off. If a pass stops on a transport hold,
probe one pending document directly; only when the probe reads whole is the
hold cleared and the pass retried. Every stage is appended to the lane log.
"""
import datetime as dt
import os
import sqlite3
import subprocess
import sys
import time
from urllib.request import Request, urlopen

RT = "/opt/data/querynz-estate/runtime"
DB = os.path.join(RT, "db/tenancy_tribunal.sqlite")
CUTOFF = dt.datetime(2026, 12, 18, 13, 30, tzinfo=dt.timezone.utc)
ENV = dict(os.environ, QV4_LIVE=os.path.join(RT, "live"), DISPLAY=":99",
           PLAYWRIGHT_BROWSERS_PATH="/opt/data/.cache/ms-playwright")
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def pending():
    c = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
    return c.execute(
        "select count(*) from orders where document is null and order_id not in "
        "(select item from set_aside where stage='fetch')").fetchone()[0]


def lane():
    with open(os.path.join(RT, "live/logs/qv4-tenancy-tribunal-capture.log"), "a") as lg:
        lg.write("\n--- supervisor pass %s ---\n" % dt.datetime.now(dt.timezone.utc).isoformat())
        lg.flush()
        return subprocess.call(
            [os.path.join(RT, ".venv/bin/python"), "-m", "registers.tenancy_tribunal.capture",
             "--anytime", "--budget-s", "3000", "--max-items", "1600"],
            cwd=RT, env=ENV, stdout=lg, stderr=lg, timeout=3200)


def probe():
    c = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
    row = c.execute("select source_url from orders where document is null and order_id not in "
                    "(select item from set_aside where stage='fetch') limit 1").fetchone()
    if not row:
        return False
    try:
        req = Request(row[0], headers={"User-Agent": UA, "Accept": "application/pdf,*/*;q=0.8"})
        with urlopen(req, timeout=45) as r:
            body = r.read(8)
            return r.status == 200 and body[:5] == b"%PDF-"
    except Exception:
        return False


def clear_hold():
    return subprocess.call(
        [os.path.join(RT, ".venv/bin/python"), "-m", "support.fetchgate", "clear",
         "forms.justice.govt.nz", "--by", "hermes-watcher",
         "--why", "supervisor: transport hold; a live probe of a pending order PDF read whole"],
        cwd=RT, env=ENV)


def lane_running():
    out = subprocess.run(["pgrep", "-f", "[t]enancy_tribunal.capture"],
                         capture_output=True, text=True).stdout.split()
    return [p for p in out if int(p) != os.getpid()]


start = pending()
print("supervisor start: pending=%d" % start, flush=True)

# Wait for any pass already in flight to finish before supervising.
while lane_running() and dt.datetime.now(dt.timezone.utc) < CUTOFF:
    time.sleep(30)
print("guard: no pass in flight; pending=%d" % pending(), flush=True)

for i in range(1, 6):
    if dt.datetime.now(dt.timezone.utc) >= CUTOFF:
        print("cut-off reached", flush=True)
        break
    if pending() <= 3:
        print("only the known-failed rows remain", flush=True)
        break
    rc = lane()
    p = pending()
    print("pass %d rc=%d pending=%d" % (i, rc, p), flush=True)
    if p <= 3:
        break
    if rc != 0:
        if probe():
            clear_hold()
            print("transport hold cleared after a whole probe", flush=True)
        else:
            print("probe failed too: leaving the hold in place, stopping", flush=True)
            break
    time.sleep(20)
print("supervisor end: pending=%d" % pending(), flush=True)
sys.exit(0)
