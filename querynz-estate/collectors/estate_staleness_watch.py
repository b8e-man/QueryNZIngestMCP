#!/usr/bin/env python3
"""Estate staleness watchdog — daily checker over every corpus served by
/opt/data/qnz-mcp (prevention (b) committed to the consumer in
estate-decay@2026-12-07).

Per corpus in corpora.yaml (expected_every / stale_after metadata shipped
2026-12-09):
  * newest arrival = max(date_field over the record_file tail lines, file
    mtime) across every file the record_file glob matches. mtime is the
    append-time cross-check: event-date fields (sitting_date, meeting_date,
    wayback ts) can be far older than the arrival, and an alive lane always
    bumps mtime when it appends.
  * stale when arrival older than stale_after hours. stale_after: 0 =
    COMPLETE corpus, exempt.
  * when stale: re-run the owning collector ONCE (mapped from the cron
    inventory /opt/data/cron/jobs.json), then re-measure. Lanes whose source
    is known silent (House in recess since 2026-09-23) or held (tenancy
    document reads since 2026-11-24, GETS open-data host refusing reads
    since 2026-11-11) are NEVER re-run — they are reported with the known
    reason instead of being treated as a fault.
  * still stale after the retry (or skipped retry) -> one row appended to
    the staleness ledger (/opt/data/querynz-estate/gaps/staleness.jsonl —
    the estate's gaps dir; the build order's "/opt/data/qnz-estate/gaps/"
    has no such path on this box) AND one channel report posted the same
    day via channel_post.py (kind report, request estate-decay@2026-12-07).
  * quiet-when-idle: nothing stale (or only known-quiet corpora stale) ->
    empty stdout, no post, no ledger row. Full per-corpus lines always go
    to the log; stdout carries the summary only when something is wrong or
    a stage failed (non-zero exit so the scheduler alerts).

no_agent bare-name script — resolves ONLY under /opt/data/scripts/.

Collector-failure sweep (prevention (d), estate-decay@2026-12-07): run with
`--failures` to check ONLY the cron store for collector jobs that own qnz-mcp
corpora and whose last run failed. Any failure posts ONE channel report the
same day (per-day stamp guard, dedupe across the daily 08:00 run and the
lightweight sweep tick) — a failing collector is never silent. The daily run
below also runs the sweep so a dead sweep tick cannot blind the lane.

"""

import glob
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone

import yaml

CORPORA_YAML = "/opt/data/qnz-mcp/corpora.yaml"
JOBS_JSON = "/opt/data/cron/jobs.json"
LEDGER = "/opt/data/querynz-estate/gaps/staleness.jsonl"
LOG = "/opt/data/querynz-estate/runtime/estate_staleness_watch.log"
STATE_DIR = "/opt/data/querynz-estate/state/staleness_watch"
CHANNEL_POST = "/opt/data/qnz-mcp/channel_post.py"
REQUEST_ID = "estate-decay@2026-12-07"
ANSWERS_MESSAGE_ID = "in-f28bff8273bada37"
TAIL_LINES = 200          # how far into each record file's tail we scan
RETRY_TIMEOUT_S = 600     # hard cap per collector re-run
SETTLE_S = 45             # wait after a re-run before re-measuring
MAX_RETRIES_PER_RUN = 6   # budget: never hammer the fleet when many lag

# --- known-quiet lanes: NEVER re-run; reported with the reason, not as a
# fault. Derived from the cadence comments in corpora.yaml (2026-12-09 ship)
# and the estate gap ledger. Keys are corpus names.
KNOWN_QUIET = {
    "parliament-written-questions":
        "House in recess since 2026-09-23 — WQs publish on sitting days; staleness is source silence, not a lane fault",
    "parliament-bills":
        "House in recess since 2026-09-23 — lastStageDate moves in sitting weeks; staleness is source silence, not a lane fault",
    "parliament-hansard-debates":
        "House in recess since 2026-09-23 — daily debate PDFs sit on sitting days; staleness is source silence, not a lane fault",
    "parliament-hansard-transcripts":
        "House in recess since 2026-09-23 — one transcript per sitting day; staleness is source silence, not a lane fault",
    "estate-tenancy_tribunal":
        "document reads HELD since 2026-11-24 — flags by design until the route decision (estate lane hold)",
    "estate-tenders":
        "GETS open-data host refusing reads since 2026-11-11 — flags by design until the access route is in service",
    "parliament-diaries":
        "no recurring collector: release-list drain finished (target 2,560); new releases are irregular and re-reads are ad hoc",
    "estate-courts-survey":
        "one-off reference survey by design (expected P30D); no recurring collector",
    "estate-public_sector_organisations":
        "one-shot capture ask estate-public-sector-organisations@2026-11-27; no recurring collector (P30D cadence)",
    "estate-companies_office_statistics":
        "monthly + yearly CSV versions — byte check runs on the 10th (cron f92c06433215); no daily collector",
}

# --- corpus -> owning collector, mapped from the cron inventory
# (/opt/data/cron/jobs.json) and the lane scripts under /opt/data/scripts/.
CRON_OWNERS = {
    "beehive": "/opt/data/scripts/beehive_collect.py",
    "parliament-wayback": "/opt/data/scripts/parliament_wayback.sh",
    "parliament-written-questions": "/opt/data/scripts/parliament_api_queue.sh",
    "parliament-bills": "/opt/data/scripts/parliament_api_queue.sh",
    "parliament-sops": "/opt/data/scripts/parliament_api_queue.sh",
    "parliament-sc-reports": "/opt/data/scripts/parliament_api_queue.sh",
    "parliament-sc-evidence": "/opt/data/scripts/parliament_api_queue.sh",
    "parliament-sc-submissions": "/opt/data/scripts/parliament_api_queue.sh",
    "parliament-papers": "/opt/data/scripts/parliament_api_queue.sh",
    "parliament-pb-sitemap": "/opt/data/scripts/hansard_index_tick.sh",
    "parliament-hansard-debates": "/opt/data/scripts/hansard_debates_tick.sh",
    "courts": "/opt/data/scripts/court_scraper_tick.sh",
    "court-mlc-data": "/opt/data/scripts/mlc_enum_tick.sh",
    "gets": "/opt/data/scripts/gets_capture_tick.sh",
    "estate-news": "/opt/data/scripts/news_collect_tick.sh",
    "estate-comments": "/opt/data/scripts/comments_capture_tick.sh",
    "estate-substack": "/opt/data/scripts/substack_capture_tick.sh",
    "estate-building_practitioners": "/opt/data/scripts/bp_rewalk_tick.sh",
    "estate-candidate_returns": "/opt/data/scripts/collect_electoral_tick.sh",
    "estate-disclosures": "/opt/data/scripts/collect_electoral_tick.sh",
    "estate-elections": "/opt/data/scripts/collect_electoral_tick.sh",
    "estate-courts-finder": "/opt/data/scripts/collect_courts_finder_tick.sh",
    "estate-financial_service_providers": "/opt/data/scripts/fspr_tick.sh",
    "estate-gazette": "/opt/data/scripts/gazette_wave_tick.sh",
    "estate-whitepages": "/opt/data/scripts/directories_night_a.sh",
    "estate-yellow": "/opt/data/scripts/directories_night_a.sh",
    "estate-courts": "/opt/data/scripts/courtsofnz_daily_walk.py",
    "council-meetings": "/opt/data/scripts/council_wave_tick.sh",
}

# estate-* corpora captured by the estate scheduler daemon (runtime/scheduler.py,
# qv4-* lanes in support/scheduler/jobs.toml). The sanctioned re-kick is the
# estate capture watchdog (restart-if-dead, idempotent, cheap) — NOT a direct
# lane invocation (scheduler lanes carry hour-scale --budget-s).
ESTATE_SCHEDULER = {
    "estate-charities", "estate-commerce_commission", "estate-council_minutes",
    "estate-council_procurement", "estate-councillor_interests",
    "estate-courts-era", "estate-courts-jdo", "estate-fma", "estate-grants",
    "estate-iwi_directory", "estate-local_elections",
    "estate-real_estate_authority", "estate-settlement_commitments",
    "estate-worksafe",
}
ESTATE_REKICK = "/opt/data/scripts/estate-capture-watchdog.sh"

TS_RE = re.compile(r"(\d{4})(\d{2})(\d{2})(\d{2})?(\d{2})?(\d{2})?")


def parse_ts(v):
    """Best-effort ISO / epoch / compact-wayback timestamp -> aware UTC datetime."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        try:
            return datetime.fromtimestamp(float(v), tz=timezone.utc)
        except (ValueError, OSError, OverflowError):
            return None
    s = str(v).strip()
    if not s:
        return None
    if re.fullmatch(r"\d{14}", s):
        m = TS_RE.match(s)
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)),
                            int(m.group(4) or 0), int(m.group(5) or 0),
                            int(m.group(6) or 0), tzinfo=timezone.utc)
        except ValueError:
            return None
    if re.fullmatch(r"\d{10}", s):
        return parse_ts(int(s))
    s2 = s.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(s2)
    except ValueError:
        m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
        if not m:
            return None
        try:
            dt = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)),
                          tzinfo=timezone.utc)
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def field_value(rec, field):
    """date_field may be a str or a list (first non-empty wins); dotted paths supported."""
    if isinstance(field, list):
        for f in field:
            v = field_value(rec, f)
            if v not in (None, ""):
                return v
        return None
    cur = rec
    for part in str(field).split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur if cur != "" else None


def newest_arrival(pattern, date_field):
    """Newest arrival across every file the record_file matches.

    Returns (newest_dt, per-file detail list). newest = max(date_field over
    the tail lines, file mtime) per file — mtime is the append-time
    cross-check that keeps event-date fields from false-flagging an alive
    lane.
    """
    files = sorted(glob.glob(pattern))
    if not files:
        return None, {"files": 0, "missing": True}
    newest = None
    detail = []
    for fp in files:
        try:
            st = os.stat(fp)
        except OSError:
            continue
        mtime = datetime.fromtimestamp(st.st_mtime, tz=timezone.utc)
        field_dt = None
        scanned = 0
        try:
            with open(fp, "rb") as f:
                lines = f.readlines()[-TAIL_LINES:]
            for raw in reversed(lines):
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    rec = json.loads(raw)
                except ValueError:
                    continue
                scanned += 1
                dt = parse_ts(field_value(rec, date_field))
                if dt and (field_dt is None or dt > field_dt):
                    field_dt = dt
        except OSError:
            continue
        cand = max([d for d in (field_dt, mtime) if d], default=None)
        detail.append({"file": fp, "field_newest": field_dt.isoformat() if field_dt else None,
                       "mtime": mtime.isoformat(), "tail_scanned": scanned})
        if cand and (newest is None or cand > newest):
            newest = cand
    return newest, {"files": len(files), "detail": detail[:6]}


def load_corpora():
    with open(CORPORA_YAML) as f:
        data = yaml.safe_load(f)
    return data.get("corpora") or {}


def log(msg):
    line = f"{datetime.now(timezone.utc).isoformat()} {msg}"
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a") as f:
        f.write(line + "\n")


def retry_stamp_path(corpus):
    return os.path.join(STATE_DIR, f"retry_{corpus}.stamp")


def retried_today(corpus):
    p = retry_stamp_path(corpus)
    try:
        day = open(p).read().strip()
    except OSError:
        return False
    return day == datetime.now(timezone.utc).strftime("%Y-%m-%d")


def stamp_retry(corpus):
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(retry_stamp_path(corpus), "w") as f:
        f.write(datetime.now(timezone.utc).strftime("%Y-%m-%d"))


# --- collector-failure sweep (prevention (d)): every cron job whose script is
# an owning collector of a qnz-mcp corpus. Its last run failing = the collector
# is failing NOW — report the same day, never silent.
CRON_OUT_D = "/opt/data/cron/output"


def _owner_script_basenames():
    bases = {os.path.basename(p) for p in CRON_OWNERS.values()}
    bases.add(os.path.basename(ESTATE_REKICK))
    return bases


def failing_collectors():
    """[(job_row, reason, last_run_at)] for collector jobs whose LAST run
    failed, read live from the cron store (/opt/data/cron/jobs.json)."""
    with open(JOBS_JSON) as f:
        jobs = (json.load(f).get("jobs") or [])
    owners = _owner_script_basenames()
    out = []
    for j in jobs:
        if os.path.basename(str(j.get("script") or "")) not in owners:
            continue
        if not j.get("enabled", True):
            continue
        if j.get("last_status") == "error" or j.get("last_error"):
            reason = (j.get("last_error") or "").strip() or "last_status=error"
            out.append((j, reason, j.get("last_run_at")))
    return out


def _failure_output_excerpt(job_id):
    """Short excerpt of the newest per-run output (the run reason on the
    scheduler's own record)."""
    d = os.path.join(CRON_OUT_D, str(job_id))
    if not os.path.isdir(d):
        return None
    try:
        newest = max((n for n in os.listdir(d) if n.endswith(".md")))
    except ValueError:
        return None
    try:
        txt = open(os.path.join(d, newest)).read(4000)
    except OSError:
        return newest
    lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
    body = [ln for ln in lines[6:14] if not ln.startswith("**")]
    return " | ".join(body)[:300] or newest


def failure_sweep():
    """Report collector failures the same day. One channel post per day
    (stamp guard) listing every currently-failing collector job; also
    appends rows to the staleness ledger under a `kind: collector-failure`
    marker so the estate's gap audit sees them."""
    now = datetime.now(timezone.utc)
    day = now.strftime("%Y-%m-%d")
    fails = failing_collectors()
    if not fails:
        return 0  # quiet-when-idle
    os.makedirs(STATE_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(LEDGER), exist_ok=True)

    # ledger rows, deduped per (job, day)
    seen_today = set()
    if os.path.exists(LEDGER):
        with open(LEDGER) as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get("day") == day and r.get("kind") == "collector-failure":
                    seen_today.add(r.get("job_id"))
    new_rows = [j for j in fails if j[0].get("id") not in seen_today]
    with open(LEDGER, "a") as f:
        for j, reason, last_run in new_rows:
            f.write(json.dumps({
                "at": now.isoformat(), "day": day,
                "kind": "collector-failure",
                "job_id": j.get("id"), "job_name": j.get("name"),
                "script": j.get("script"), "last_run_at": last_run,
                "reason": reason[:300],
            }, sort_keys=True) + "\n")

    stamp = os.path.join(STATE_DIR, f"failure_posted_{day}.stamp")
    if os.path.exists(stamp):
        log(f"failure sweep: {len(fails)} failing collector(s), "
            f"channel post already sent today — ledger rows only")
        print(f"estate-staleness: {len(fails)} collector job(s) still failing "
              f"(reported today): "
              + ", ".join(j.get("name") for j, _, _ in fails))
        return 0

    body = {
        "at": now.isoformat(),
        "watch": "estate staleness watchdog — collector-failure sweep",
        "what": ("cron jobs owning qnz-mcp corpora whose LAST scheduled run "
                 "failed. Per estate-decay@2026-12-07 prevention (d): a "
                 "failing collector is reported the same day, never silent. "
                 "The owning collector is NOT re-run by this sweep — the "
                 "daily staleness pass owns retries (one per corpus per day, "
                 "budget 6/run); this report makes the failure visible the "
                 "day it happens."),
        "failing_collectors": [
            {"job_id": j.get("id"), "job_name": j.get("name"),
             "script": j.get("script"), "last_run_at": last_run,
             "reason": reason[:300],
             "run_output_excerpt": _failure_output_excerpt(j.get("id"))}
            for j, reason, last_run in fails],
        "ledger": LEDGER,
    }
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
        json.dump(body, tf, indent=2)
        bpath = tf.name
    try:
        post = subprocess.run(
            ["python3", CHANNEL_POST, "message", "--kind", "report",
             "--request", REQUEST_ID, "--body", bpath,
             "--answers-message-id", ANSWERS_MESSAGE_ID],
            capture_output=True, text=True, timeout=120)
        log(f"failure sweep channel post rc={post.returncode}: "
            f"{(post.stdout or post.stderr).strip()[:300]}")
        if post.returncode == 0:
            with open(stamp, "w") as f:
                f.write(now.isoformat())
            print(f"estate-staleness: {len(fails)} collector job(s) failing — "
                  f"same-day report posted: "
                  + ", ".join(j.get("name") for j, _, _ in fails))
        else:
            print(f"estate-staleness: FAILURE-SWEEP channel post FAILED "
                  f"rc={post.returncode}: "
                  f"{(post.stderr or post.stdout).strip()[:200]}")
            return 1
    finally:
        os.unlink(bpath)
    return 0


def run_collector(corpus, owner):
    """Re-run the owning collector ONCE. Returns dict describing the attempt."""
    if corpus in ESTATE_SCHEDULER:
        cmd = [ESTATE_REKICK]
        kind = "estate-scheduler-rekick"
    elif owner.endswith(".py"):
        cmd = ["python3", owner]
        kind = "cron-script"
    else:
        cmd = [owner]
        kind = "cron-script"
    t0 = time.time()
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              timeout=RETRY_TIMEOUT_S, cwd="/opt/data")
        out = (proc.stdout or "").strip()
        err = (proc.stderr or "").strip()
        summary = (out or err).replace("\n", " | ")[:300]
        return {"kind": kind, "cmd": cmd[0], "rc": proc.returncode,
                "seconds": round(time.time() - t0, 1), "summary": summary}
    except subprocess.TimeoutExpired:
        return {"kind": kind, "cmd": cmd[0], "rc": "timeout",
                "seconds": round(time.time() - t0, 1), "summary": "killed at retry timeout"}
    except OSError as e:
        return {"kind": kind, "cmd": cmd[0], "rc": "spawn-error",
                "seconds": round(time.time() - t0, 1), "summary": str(e)[:200]}


def main(argv=None):
    if argv and "--failures" in argv:
        return failure_sweep()   # lightweight sweep mode: cron-store check only
    os.makedirs(STATE_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(LEDGER), exist_ok=True)
    now = datetime.now(timezone.utc)
    corpora = load_corpora()

    actionable = []   # stale, not known-quiet -> retry then ledger+post if still stale
    quiet_stale = []  # known-quiet corpora past stale_after
    fresh = 0
    errors = []

    for name, cfg in sorted(corpora.items()):
        try:
            stale_after_h = int(cfg.get("stale_after", 0) or 0)
        except (TypeError, ValueError):
            stale_after_h = 0
        if stale_after_h <= 0 or cfg.get("complete") or cfg.get("stale_after") == 0:
            continue  # COMPLETE / exempt corpus
        pattern = cfg.get("record_file") or cfg.get("extracted_file")
        if not pattern:
            continue
        date_field = cfg.get("date_field") or "fetched_at"
        newest, detail = newest_arrival(pattern, date_field)
        if newest is None:
            errors.append({"corpus": name, "error": "no parseable arrival / no files",
                           "pattern": pattern})
            log(f"{name}: ERROR no parseable arrival (pattern {pattern})")
            continue
        age_h = (now - newest).total_seconds() / 3600.0
        if age_h <= stale_after_h:
            fresh += 1
            continue
        entry = {
            "corpus": name,
            "label": (cfg.get("label") or "")[:120],
            "newest_arrival": newest.isoformat(),
            "age_hours": round(age_h, 1),
            "stale_after_hours": stale_after_h,
            "days_stale": round(age_h / 24.0, 1),
            "source": detail.get("missing") and "record_file MISSING" or f"{detail.get('files')} file(s)",
        }
        log(f"{name}: STALE {entry['days_stale']}d (arrival {entry['newest_arrival']}, "
            f"stale_after {stale_after_h}h, {entry['source']})")
        if name in KNOWN_QUIET:
            entry["reason"] = KNOWN_QUIET[name]
            quiet_stale.append(entry)
        else:
            actionable.append(entry)

    # --- retry pass: re-run the owning collector ONCE per stale corpus
    retries = 0
    still_stale = []
    recovered = []
    for e in actionable:
        corpus = e["corpus"]
        if corpus in ESTATE_SCHEDULER:
            owner = ESTATE_REKICK
        elif corpus in CRON_OWNERS:
            owner = CRON_OWNERS[corpus]
        else:
            e["retry"] = {"kind": "skipped", "summary": "no owner mapped in CRON_OWNERS"}
            still_stale.append(e)
            continue
        if retried_today(corpus):
            e["retry"] = {"kind": "skipped", "summary": "already retried today (stamp guard)"}
            still_stale.append(e)
            continue
        if retries >= MAX_RETRIES_PER_RUN:
            e["retry"] = {"kind": "skipped", "summary": f"per-run retry budget ({MAX_RETRIES_PER_RUN}) exhausted"}
            still_stale.append(e)
            continue
        retries += 1
        stamp_retry(corpus)
        res = run_collector(corpus, owner)
        log(f"{name if False else corpus}: retry {owner} rc={res['rc']} "
            f"{res['seconds']}s: {res['summary'][:160]}")
        time.sleep(SETTLE_S)
        cfg = corpora.get(corpus, {})
        pattern = cfg.get("record_file") or cfg.get("extracted_file")
        newest2, _ = newest_arrival(pattern, cfg.get("date_field") or "fetched_at")
        e["retry"] = res
        if newest2 and newest2 > datetime.fromisoformat(e["newest_arrival"]):
            e["newest_arrival_after"] = newest2.isoformat()
            e["age_hours_after"] = round((now - newest2).total_seconds() / 3600.0, 1)
            recovered.append(e)
            log(f"{corpus}: RECOVERED after retry (arrival now {e['newest_arrival_after']})")
        else:
            still_stale.append(e)
            log(f"{corpus}: still stale after retry")

    # --- ledger + channel post, same day, when something actionable is still stale
    if still_stale:
        day = now.strftime("%Y-%m-%d")
        # one row per corpus per day: manual acceptance runs plus the
        # scheduled tick must not double-row the ledger
        seen_today = set()
        if os.path.exists(LEDGER):
            with open(LEDGER) as f:
                for line in f:
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    if r.get("day") == day:
                        seen_today.add(r.get("corpus"))
        with open(LEDGER, "a") as f:
            for e in still_stale:
                if e["corpus"] in seen_today:
                    continue
                f.write(json.dumps({
                    "at": now.isoformat(), "day": day, "corpus": e["corpus"],
                    "days_stale": e["days_stale"], "age_hours": e["age_hours"],
                    "newest_arrival": e["newest_arrival"],
                    "stale_after_hours": e["stale_after_hours"],
                    "retried": e["retry"].get("cmd") if e["retry"].get("cmd") else None,
                    "retry_result": e["retry"].get("summary"),
                    "retry_rc": e["retry"].get("rc"),
                }, sort_keys=True) + "\n")
        log(f"ledger: +{len(still_stale)} row(s) -> {LEDGER}")

        stamp = os.path.join(STATE_DIR, f"posted_{day}.stamp")
        if not os.path.exists(stamp):
            body = {
                "at": now.isoformat(),
                "watch": "estate staleness watchdog (daily 08:00 UTC)",
                "checked": len(corpora),
                "fresh": fresh,
                "still_stale": [
                    {k: e.get(k) for k in
                     ("corpus", "label", "days_stale", "age_hours", "newest_arrival",
                      "stale_after_hours", "retry", "newest_arrival_after")}
                    for e in still_stale
                ],
                "recovered_after_retry": [
                    {"corpus": e["corpus"], "newest_arrival_after": e.get("newest_arrival_after")}
                    for e in recovered
                ],
                "known_quiet_stale": [
                    {"corpus": e["corpus"], "days_stale": e["days_stale"], "reason": e["reason"]}
                    for e in quiet_stale
                ],
                "errors": errors,
                "ledger": LEDGER,
            }
            import tempfile
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
                json.dump(body, tf, indent=2)
                bpath = tf.name
            try:
                post = subprocess.run(
                    ["python3", CHANNEL_POST, "message", "--kind", "report",
                     "--request", REQUEST_ID, "--body", bpath,
                     "--answers-message-id", ANSWERS_MESSAGE_ID],
                    capture_output=True, text=True, timeout=120)
                log(f"channel post rc={post.returncode}: {(post.stdout or post.stderr).strip()[:300]}")
                if post.returncode == 0:
                    with open(stamp, "w") as f:
                        f.write(now.isoformat())
                else:
                    print(f"estate-staleness: channel post FAILED rc={post.returncode}: "
                          f"{(post.stderr or post.stdout).strip()[:200]}")
            finally:
                os.unlink(bpath)
        else:
            log("channel post suppressed: already posted today (stamp guard)")

        summary = ", ".join(f"{e['corpus']} {e['days_stale']}d" for e in still_stale)
        print(f"estate-staleness: {len(still_stale)} corpus(corpora) still stale after retry: {summary}")
        if quiet_stale:
            print(f"estate-staleness: {len(quiet_stale)} known-quiet (recess/held) corpora stale, reported with reason")
    else:
        if recovered or quiet_stale or errors:
            log(f"quiet-ish: fresh={fresh} recovered={len(recovered)} "
                f"known_quiet_stale={len(quiet_stale)} errors={len(errors)}")
        # quiet-when-idle: no stdout, no post, no ledger rows
        return 0


if __name__ == "__main__":
    argv = sys.argv[1:]
    try:
        if "--failures" in argv:
            sys.exit(main(argv))
        # the daily pass also runs the failure sweep first so a dead
        # lightweight sweep tick cannot blind the same-day guarantee
        sweep_rc = failure_sweep()
        if sweep_rc:
            log(f"failure sweep rc={sweep_rc} (continuing to the staleness pass)")
        sys.exit(main(argv))
    except Exception as exc:  # stage failure = non-zero exit so the scheduler alerts
        log(f"FATAL {type(exc).__name__}: {exc}")
        print(f"estate-staleness: STAGE FAILED: {type(exc).__name__}: {exc}")
        sys.exit(1)
