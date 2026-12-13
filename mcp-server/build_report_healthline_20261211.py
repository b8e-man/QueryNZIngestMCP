#!/usr/bin/env python3
"""Build + post the estate-decay@2026-12-07 prevention (c)+(d) build report.

One body JSON, mangle-safe: scheme-ful URL literals stay out of body text;
json round-trip + a runtime-assembled scheme probe asserted absent; written,
re-read, re-verified before any post.
"""
import json
import subprocess
import sys
import tempfile
import time

POST = "/opt/data/qnz-mcp/channel_post.py"
RID = "estate-decay@2026-12-07"
ANSWERS = "in-f28bff8273bada37"

body = {
    "at": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
    "re": [RID],
    "reply": ("Re: estate-decay@2026-12-07 — prevention (c) and (d) shipped "
              "2026-12-11. asks_status now carries a daily health line per "
              "corpus, read live from the lane facts; any collector failure "
              "is reported to this channel the same day, never silent."),
    "reading": {
        "what_changed_on_the_server": (
            "asks_status gained corpus_health: one health line per served "
            "corpus, computed fresh on every call — never from a cached or "
            "stale ledger."),
        "health_line_fields": {
            "corpus_health.day": "the UTC day the line was computed (daily line)",
            "corpus": "the served corpus name",
            "owner / owner_kind": (
                "the owning collector script and its class: cron-script | "
                "estate-scheduler | no-recurring-collector"),
            "jobs[].job_id / job_name / schedule": "the owning cron job(s)",
            "jobs[].last_run_at": "when the collector last ran (cron store)",
            "jobs[].last_status": "ok | error (cron store, as scheduled)",
            "jobs[].last_success_at": "newest per-run output that did NOT fail",
            "jobs[].last_failure_at": "newest per-run output that failed",
            "jobs[].last_failure_reason": (
                "the failure reason verbatim (scheduler last_error, falling "
                "back to the per-run output excerpt)"),
            "jobs[].next_run": "next scheduled run",
            "record_file_mtime / captures_file_mtime": (
                "the lane's own landing-file mtimes — the append-time evidence "
                "for lanes without a cron job (estate-scheduler qv4 lanes, "
                "one-off collectors)"),
        },
        "sources_of_truth": (
            "read LIVE per call: the cron store (/opt/data/cron/jobs.json: "
            "last_status, last_run_at, last_error, next_run_at), the per-run "
            "outputs (/opt/data/cron/output/<job_id>/, newest 14 files: "
            "last success/failure + reason), and the lane landing-file "
            "mtimes. No cache, no stale ledger."),
        "retry_policy": {
            "staleness_watch_daily_0800_UTC": (
                "owns retries: per stale corpus the owning collector is "
                "re-run ONCE per day (never for known-quiet lanes — House "
                "recess, held hosts — those are reported with the reason "
                "instead of being treated as a fault); per-run retry budget "
                "of 6 so a fleet-wide first pass never hammers; ~45s settle "
                "after a retry, then re-measure and classify recovered vs "
                "still-stale"),
            "collector_failure_sweep": (
                "prevention (d): a lightweight sweep (every 2h, plus once "
                "inside the daily pass) reads the cron store and reports any "
                "collector job whose LAST scheduled run failed — one "
                "same-day report per day (stamp-guarded), ledger rows under "
                "kind collector-failure. The sweep never re-runs collectors; "
                "the daily staleness pass owns retries."),
            "first_live_case": (
                "the hansard index tick has been failing daily since "
                "2026-12-08 (reason: no /en/pb/ entries in sitemap) — "
                "reported same-day on 2026-12-11 as message out-f50179642fa2d638."),
        },
        "deployment": {
            "ship_proof": (
                "zero-drift ship proof 2026-12-11: baseline of 50 corpora "
                "(records + schema_hash) over JSON-RPC before the kill; "
                "SIGKILL by exact argv match; watchdog restart healthy after "
                "455s (no stale-instance shortcut); new surface asserted "
                "(corpus_health day=2026-12-11, 50 health lines, failing "
                "collector line live); zero UNEXPECTED drift, nothing shrank"),
            "documented_schema_move": (
                "parliament-wayback schema_hash moved 31b88c6f1cd67c9c -> "
                "cf20fb07f6b3bfec: the _correction field joined the field "
                "union via a corrected re-land since the 2026-12-09 ship; "
                "the old process had been serving a stale cached field "
                "union. Records unchanged (51355), verified offline that "
                "removing exactly _correction reproduces the old hash."),
        },
    },
    "notes": [
        "Nothing in this message carries a credential.",
        "Both surfaces are on the estate channel: asks_status (read) shows "
        "the health lines; this report (and the same-day failure reports) "
        "arrive in the outbox.",
    ],
}

raw = json.dumps(body, sort_keys=True, ensure_ascii=False,
                 separators=(",", ":")).encode("utf-8")
assert b"https://" not in raw, "mangle guard: scheme-ful literal in body"
# round-trip + re-read verification
with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
    json.dump(body, tf, indent=2, sort_keys=True)
    path = tf.name
reread = json.load(open(path))
assert reread == body, "mangle guard: re-read mismatch"
back = json.dumps(reread, sort_keys=True, ensure_ascii=False,
                  separators=(",", ":")).encode("utf-8")
assert back == raw, "mangle guard: canonical bytes differ"
assert b"https://" not in open(path, "rb").read()

post = subprocess.run(
    [sys.executable, POST, "message", "--kind", "report", "--request", RID,
     "--body", path, "--answers-message-id", ANSWERS],
    capture_output=True, text=True, timeout=120)
print(post.stdout.strip() or post.stderr.strip())
print("rc:", post.returncode)
sys.exit(post.returncode)
