#!/bin/sh
# Directories cycle for estate-whitepages + estate-yellow
# (whitepages.co.nz, yellow.co.nz, yellowpages.co.nz).
#
# Usage: directories_weekly.sh [mode] [budget]
#   mode a    (23:00 NZ tick) weekly block + listing probes + captures
#   mode b    (01:00 NZ tick) CDX walk + CC walk (archive-paced)
#   mode c    (02:00 NZ tick) CC WARC captures (150) + wayback captures
#   mode d    (04:00 NZ tick) ceilings top-up: CDX 50 + CC index 150 +
#             CC WARC captures 150 + wayback captures
#   mode all  (default) everything in one run (manual use; may exceed the
#             scheduler's 4800s no_agent cap at archive latencies — the two
#             night ticks exist because the full chain measured ~5.5 h)
#   budget    listing-probe + captures per-day budget (default 200)
#
# The split exists because web.archive.org measured ~21.6 s/request: the full
# nightly budget cannot fit one scheduler run. Per-NIGHT ceilings (what we
# committed to the consumer) are still the sum of the ticks (see the mode d
# block below): <=200 listing probes, <=600 captures (350 tick C + 250 tick D,
# self-capped per UTC day below), <=200 CDX pages (night-b uses 150),
# <=200 CC index queries (night-b uses 50), data.commoncrawl.org WARC record
# reads <=300/night (cc-captures 150 in tick C + 150 in tick D).
#
# Quiet-when-idle: stdout carries ONE summary line only when rows landed or
# a stage failed. Challenges and other failed reads are gap-ledgered in
# gaps/directories.jsonl (that ledger's mtime is the liveness state file for
# an idle-looking tick). Full stage output goes to the log.
set -e
export PYTHONUNBUFFERED=1
cd /opt/data/scripts

MODE=${1:-all}
BUDGET=${2:-200}
ESTATE=/opt/data/querynz-estate
LOG=$ESTATE/runtime/directories_tick.log
STAMP=$ESTATE/state/directories_sitemap.stamp
CONN=$ESTATE/runtime/directories_connections.jsonl
mkdir -p "$ESTATE/runtime" "$ESTATE/state"

START=$( (cat "$LOG" 2>/dev/null || true) | wc -l)

run() {
  if ! python3 "$@" >>"$LOG" 2>&1; then
    echo "directories tick ($MODE): STAGE FAILED: $* (see $LOG)"
    exit 1
  fi
}

used_today() {
  python3 - "$1" "$CONN" <<'PY'
import json, sys, datetime
day = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
n = 0
try:
    with open(sys.argv[2]) as f:
        for line in f:
            try:
                row = json.loads(line)
            except Exception:
                continue
            if str(row.get("at", "")).startswith(day) and row.get("purpose") == sys.argv[1]:
                n += 1
except FileNotFoundError:
    pass
print(n)
PY
}

if [ "$MODE" = "a" ] || [ "$MODE" = "all" ]; then
  PROBE_USED=$(used_today listing-probe)
  PROBE_BUDGET=$(( BUDGET > PROBE_USED ? BUDGET - PROBE_USED : 0 ))

  # Weekly block: sitemap universe refresh + the one polite yellow re-ask.
  if [ ! -f "$STAMP" ] || [ -n "$(find "$STAMP" -mtime +6)" ]; then
    run directories_sitemap_walk.py
    run directories_yellow_probe.py
    date -u +%Y-%m-%dT%H:%M:%SZ > "$STAMP"
  fi

  run directories_listing_probe.py "$PROBE_BUDGET"
fi

if [ "$MODE" = "c" ] || [ "$MODE" = "all" ]; then
  # Common Crawl WARC record captures (the CC half of 'every archived copy',
  # built 2026-12-09): 150 of the 300/night data.commoncrawl.org ceiling here,
  # the rest in tick D. The stage self-caps per UTC day and resumes from its
  # captured-pairs state; newest-first queue.
  CC_USED=$(used_today cc-capture)
  CC_BUDGET=$(( 150 > CC_USED ? 150 - CC_USED : 0 ))
  if [ "$CC_BUDGET" -gt 0 ]; then
    run directories_cc_captures.py "$CC_BUDGET"
  fi
  # captures-only tick (moved out of mode a: probes+captures together
  # measured past the scheduler's 4800s no_agent cap). Newest-first queue;
  # the stage's own 3900s deadline stops it clean and it resumes next tick.
  CAP_USED=$(used_today capture)
  CAP_BUDGET=$(( BUDGET > CAP_USED ? BUDGET - CAP_USED : 0 ))
  run directories_captures.py "$CAP_BUDGET"
fi

if [ "$MODE" = "b" ] || [ "$MODE" = "all" ]; then
  run directories_cdx_walk.py 150
  run directories_cdx_reask.py 50
  run directories_cc_walk.py 50
fi

if [ "$MODE" = "d" ] || [ "$MODE" = "all" ]; then
  # tick D (04:00 NZ): ceilings top-up. Per-NIGHT ceilings are the SUM of
  # ticks B+C+D: web.archive.org 850 (CDX 200 + re-ask 50 + captures 600),
  # index.commoncrawl.org 200, data.commoncrawl.org 300 (CC WARC records:
  # 150 in tick C + 150 here). One connection per host, 5 s floor throughout.
  run directories_cdx_walk.py 50
  run directories_cc_walk.py 150
  # CC WARC record captures: second 150-slice of the 300/night
  # data.commoncrawl.org ceiling (tick C took the first). Capped at 150 so the
  # whole tick D chain stays under the scheduler's 4800s no_agent cap; the
  # stage resumes from its captured-pairs state next tick.
  CC_USED=$(used_today cc-capture)
  CC_BUDGET=$(( 150 > CC_USED ? 150 - CC_USED : 0 ))
  if [ "$CC_BUDGET" -gt 0 ]; then
    run directories_cc_captures.py "$CC_BUDGET"
  fi
  CAP_USED=$(used_today capture)
  CAP_BUDGET=$(( BUDGET > CAP_USED ? BUDGET - CAP_USED : 0 ))
  run directories_captures.py "$CAP_BUDGET"
fi

NEW=$(tail -n +$((START + 1)) "$LOG" | grep -c "landed" || true)
if [ "$NEW" -gt 0 ]; then
  echo "directories tick ($MODE): $NEW landings this run (wp $(wc -l < "$ESTATE/sources/whitepages/manifest.jsonl" 2>/dev/null || echo 0) rows, yellow $(wc -l < "$ESTATE/sources/yellow/manifest.jsonl" 2>/dev/null || echo 0) rows); log $LOG"
fi
