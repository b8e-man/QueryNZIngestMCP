"""The capture scheduler: fires the estate's capture jobs on the estate's own
timetable, here on this box.

The job catalogue is the estate's `support/scheduler/jobs.toml` — command,
`at_utc` time and `enabled` are read from it at every start, so the
handover's schedule stays the single source of truth. Runs are fired as
subprocesses at their UTC time (their once-nightly pattern), one per lane,
parallel across lanes (each lane talks to its own hosts; the fetch gate
paces per host and holds refused hosts). Each run holds a per-lane flock so
a scheduled run and a manual run never overlap. The lanes write their own
run records to <live>/checks/runs.jsonl (support.jobrun); this scheduler
appends alerts (a crash, or a new gate hold) to <live>/alerts.txt for the
watchdog to deliver.

    python scheduler.py            # run until stopped
    python scheduler.py --list     # what is scheduled
    python scheduler.py --run NAME # fire one job now
"""
import datetime as dt
import json
import os
import subprocess
import sys
import time
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = os.environ.get("QV4_LIVE") or os.path.join(HERE, "live")
JOBS_TOML = os.path.join(HERE, "support", "scheduler", "jobs.toml")
LOCKDIR = os.path.join(HERE, "locks")
LOGDIR = os.path.join(LIVE, "logs")
ALERTS = os.path.join(LIVE, "alerts.txt")
REFUSALS = os.path.join(LIVE, "checks", "fetch-gate", "refusals.jsonl")
PY = os.path.join(HERE, ".venv", "bin", "python")

ENV = dict(os.environ,
           QV4_LIVE=LIVE,
           QV4_DOCS=os.environ.get("QV4_DOCS") or "/opt/data/querynz-estate/store",
           QV4_SOURCES=os.environ.get("QV4_SOURCES") or "/opt/data/querynz-estate/sources",
           QV4_POSITIONS=os.environ.get("QV4_POSITIONS")
           or os.path.join(HERE, "docs", "legal", "positions"),
           DISPLAY=os.environ.get("DISPLAY") or ":99",
           PLAYWRIGHT_BROWSERS_PATH="/opt/data/.cache/ms-playwright",
           # poppler's pdftotext lives outside the system PATH and needs its
           # own libs (grants lane crashed on FileNotFoundError without this)
           PATH="/opt/data/tools/poppler/usr/bin:" + os.environ.get("PATH", ""),
           LD_LIBRARY_PATH=("/opt/data/tools/poppler/usr/lib/x86_64-linux-gnu"
                            + (":" + os.environ["LD_LIBRARY_PATH"]
                               if os.environ.get("LD_LIBRARY_PATH") else "")))

#: the handover's capture jobs, in firing order. The courts lane covers
#: sources courts-jdo + courts-finder (--jdo) and courts-era (--era); the
#: council procurement watch stays off (its ruling).
WANTED = [
    "qv4-courts-jdo-capture",
    "qv4-courts-era-capture",
    "qv4-building-practitioners-register-capture",
    "qv4-local-elections-listings",
    "qv4-council-minutes-capture",
    "qv4-tenancy-tribunal-capture",
    "qv4-commerce-commission-capture",
    "qv4-grants-capture",
    "qv4-local-elections-files",
    "qv4-building-practitioners-capture",
    "qv4-real-estate-authority-capture",
    "qv4-fma-capture",
    "qv4-charities-capture",
    "qv4-worksafe-capture",
    "qv4-settlement-commitments-watch",
    "qv4-council-procurement-watch",
    "qv4-councillor-interests-capture",
    "qv4-iwi-directory-capture",
    "qv4-gazette-wave",   # the issue-PDF backfill wave (estate-gazette-gaps-chase@2026-12-09)
    "qv4-linz-website-capture",  # www.linz.govt.nz whole (estate-linz-whole@2026-12-18)
]


def load_jobs():
    with open(JOBS_TOML, "rb") as f:
        catalog = tomllib.load(f)["jobs"]
    out = {}
    for name in WANTED:
        j = catalog.get(name)
        if not j:
            continue
        if not j.get("enabled", True):
            continue
        times = j.get("at_utc")
        if isinstance(times, str):
            times = [times]
        out[name] = {"command": j.get("command"), "at_utc": list(times or [])}
    # the elections.nz lanes: the estate's v4 code only adopted its old
    # browser's downloads; this is the live headed-browser walk
    # (elections_nz.py, Arthur 2026-11-05: "let's get them all. just take
    # it easy if they refuse")
    out["local-candidate-returns"] = {
        "command": ["python", "elections_nz.py", "--lane", "candidate_returns",
                    "--budget-s", "3600"],
        "at_utc": ["09:40"]}
    out["local-disclosures"] = {
        "command": ["python", "elections_nz.py", "--lane", "disclosures",
                    "--budget-s", "3600"],
        "at_utc": ["09:45"]}
    # the stealth freshness (Arthur, 2026-11-05): the WAF'd hosts read
    # through patchright + a rotating residential session, at a RANDOM time
    # each day (random_window) so no pattern exists to fingerprint. The
    # backfill never uses it: wayback_rescue below, the legitimate route.
    out["local-stealth-fresh"] = {
        "command": ["python", "stealth_fresh.py", "--budget-s", "2400"],
        "random_window": "21:00-07:00"}   # 10:00-20:00 NZDT, random daily
    out["local-wayback-rescue"] = {
        "command": ["python", "wayback_rescue.py", "--budget-s", "5400",
                    "--max-requests", "900"],
        "at_utc": ["11:30"]}
    # the ORDERED wayback rescue queue for the tenancy_tribunal surface
    # (estate-lane-gaps@2026-11-25 S3): the 504 named order addresses,
    # soonest take-down first, paced and RESUMABLE (state file; a failed or
    # absent read is queued, never terminal). Complements the surface rescue
    # above, which enumerates the archive but is unordered.
    out["local-tenancy-orders-rescue"] = {
        "command": ["python", "wayback_tenancy_orders.py", "--budget-s", "900",
                    "--max-requests", "120"],
        "at_utc": ["12:00"]}
    # written-questions attachment backfill (route cracked 2026-11-05:
    # questions.parliament.nz/download/writtenquestion/{attachmentId}).
    # Our VPS IP is blackholed on that host, so the fetcher rides the
    # rotating residential pool; resume-safe via its manifest + flock.
    out["local-wq-attachments"] = {
        "command": ["python", "/opt/data/parliament-scraper/wq_attach_fetch.py",
                    "--budget-s", "3500", "--pace", "4"],
        "at_utc": ["10:30"]}
    return out


def alert(line: str):
    os.makedirs(LIVE, exist_ok=True)
    with open(ALERTS, "a", encoding="utf-8") as f:
        f.write(dt.datetime.now().astimezone().isoformat(timespec="seconds")
                + "  " + line + "\n")


def n_refusals() -> int:
    try:
        with open(REFUSALS, encoding="utf-8") as f:
            return sum(1 for _ in f)
    except OSError:
        return 0


#: a fired-but-due-long-ago slot is NOT run at a random hour: the pattern is
#: once-nightly, so a missed slot waits for its next occurrence (22 October
#: estate lesson: out-of-window runs get refused and fail noisily).
STALE_S = 600

RUNNING = {}           # name -> (Popen, lock-file, started, refusals-before)


def reap():
    """Collect finished runs: alert bookkeeping happens at exit, never in
    the firing loop (a fired run may take hours)."""
    for name in list(RUNNING):
        p, lock, started, before = RUNNING[name]
        code = p.poll()
        if code is None:
            if (dt.datetime.now().astimezone() - started
                    > dt.timedelta(hours=23)):
                p.kill()
                alert(f"{name}: killed after 23h")
            continue
        del RUNNING[name]
        lock.close()
        after = n_refusals()
        if after > before:
            alert(f"{name}: blocked")
        if code != 0:
            alert(f"{name}: run failed (exit {code})")
        print(f"{name}: exit {code}, {after - before} new holds")


def run_one(name: str, spec: dict, wait: bool = False):
    os.makedirs(LOCKDIR, exist_ok=True)
    os.makedirs(LOGDIR, exist_ok=True)
    lock = open(os.path.join(LOCKDIR, name + ".lock"), "w")
    try:
        import fcntl
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print(f"{name}: already running; not fired")
            return
    except ImportError:
        pass
    cmd = list(spec["command"])
    if cmd and cmd[0] == "python":
        cmd[0] = PY
    # browser lanes need the Xvfb display — if it died, every launch fails
    # with "The platform failed to initialize" (2026-11-07: three lanes)
    try:
        subprocess.run(["pgrep", "-x", "Xvfb"], capture_output=True, check=True)
    except Exception:
        subprocess.Popen(["setsid", "Xvfb", ":99", "-screen", "0", "1280x900x24"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    started = dt.datetime.now().astimezone()
    before = n_refusals()
    logp = os.path.join(LOGDIR, name + ".log")
    try:
        log = open(logp, "a", encoding="utf-8")
        log.write(f"--- {started.isoformat(timespec='seconds')}\n")
        log.flush()
        p = subprocess.Popen(cmd, cwd=HERE, env=ENV, stdout=log,
                             stderr=subprocess.STDOUT)
    except Exception as exc:  # noqa: BLE001 — a scheduler crash is an alert
        alert(f"{name}: scheduler could not run it ({type(exc).__name__}: {str(exc)[:200]})")
        return
    if wait:
        code = p.wait()
        log.close()
        after = n_refusals()
        if after > before:
            alert(f"{name}: blocked")
        if code != 0:
            alert(f"{name}: run failed (exit {code})")
        print(f"{name}: exit {code}, {after - before} new holds")
    else:
        RUNNING[name] = (p, lock, started, before)
        print(f"{name}: fired (pid {p.pid})")


def main(argv):
    jobs = load_jobs()
    if "--list" in argv:
        for name, spec in jobs.items():
            print(name, spec.get("at_utc") or spec.get("random_window"),
                  " ".join(spec["command"]))
        return 0
    if "--run" in argv:
        name = argv[argv.index("--run") + 1]
        run_one(name, jobs[name], wait=True)
        return 0
    last = {}
    print(f"scheduler up: {len(jobs)} jobs")
    while True:
        now = dt.datetime.now(dt.timezone.utc)
        reap()
        for name, spec in jobs.items():
            fires = list(spec.get("at_utc") or [])
            if "random_window" in spec:
                # a fresh random minute inside the window each UTC day
                today = now.date()
                if spec.get("_rday") != today:
                    w0, w1 = spec["random_window"].split("-")
                    h0, m0 = (int(x) for x in w0.split(":"))
                    h1, m1 = (int(x) for x in w1.split(":"))
                    span = (h1 * 60 + m1) - (h0 * 60 + m0)
                    if span <= 0:
                        span += 24 * 60
                    pick = (h0 * 60 + m0 + __import__("random").randrange(span)) % (24 * 60)
                    spec["_rday"], spec["_rmin"] = today, pick
                fires.append(f"{spec['_rmin'] // 60:02d}:{spec['_rmin'] % 60:02d}")
            for hhmm in fires:
                hh, mm = hhmm.split(":")
                fire = now.replace(hour=int(hh), minute=int(mm), second=0,
                                   microsecond=0)
                if (now >= fire
                        and (now - fire).total_seconds() < STALE_S
                        and name not in RUNNING
                        and last.get(name, dt.datetime.min.replace(
                            tzinfo=dt.timezone.utc)) < fire):
                    last[name] = now
                    print(f"firing {name} at {hhmm} UTC")
                    run_one(name, spec)
        time.sleep(60)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
