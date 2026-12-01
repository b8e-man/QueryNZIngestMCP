#!/usr/bin/env bash
# News collector tick (chunked, resumable). The estate asked for estate-news
# at the outlets' daily cadence (ask estate-news@serve-67-from-2026-11-11).
# Each invocation sweeps a ROTATING CHUNK of the runnable registry (state:
# .tick_rotation) so a run always fits the no_agent script cap and a kill
# costs only the in-flight chunk; hourly runs rotate the full fleet well
# inside a day. Per-source wall-clock bound (timeout + run.py's own
# NWS_SOURCE_TIMEOUT) keeps one hung outlet from eating the window.
# Quiet when nothing landed and nothing failed.
set -u
# subscriber logins (the estate's handed-over creds, 2026-11-11) — lifts
# businessdesk (paywall), nbr (login) and newsroom (Jetpack SSO form login,
# automated + verified 2026-11-11 with the corrected password; state mints
# to newsroom_state.json). Values never leave /opt/data/evs-credentials
# (600).
set -a
. /opt/data/evs-credentials/newsscrapers.env
. /opt/data/evs-credentials/odt.env
. /opt/data/evs-credentials/newsroom.env
. /opt/data/evs-credentials/nzme.env
. /opt/data/evs-credentials/stuff.env
set +a
cd /opt/data/news-scrapers/ingestion || exit 1

STATE=/opt/data/news-scrapers/ingestion/.tick_rotation
CHUNK=${NWS_CHUNK:-5}
SRC_TIMEOUT=${NWS_SRC_TIMEOUT:-300}
# Per-source wall-clock overrides (ruling 2026-11-30: raised cap, simplest
# fix). Two sources legitimately exceed the 300 s default:
#   odt.co.nz — fetch_all builds ONE atomic result list; the backlog batch
#     (200+ urls at fetch + 2 s pacing) needs ~600 s, was cancelled whole.
#     Measured 2026-11-30: full run 474 s (63 fetched, 62 landed).
#   nbr.co.nz — the full-tree sitemap walk (200 children at the declared
#     10 s crawl delay) plus fetch. Measured 2026-11-30: full run 1565 s
#     (6 landed) — the 1500 s first guess was 65 s short; 2100 = measured
#     + margin for latency variance.
# Everything else keeps the 300 s default; one hung outlet still costs at
# most its own override. Worst-case chunk (2100+900+3x300 = 3900 s, outer
# timeouts +60 each = 4200) fits cron.script_timeout_seconds = 4800.
src_timeout_for() {
  case "$1" in
    odt.co.nz) echo 900 ;;
    nbr.co.nz) echo 2100 ;;
    *) echo "$SRC_TIMEOUT" ;;
  esac
}
export PLAYWRIGHT_BROWSERS_PATH=/opt/data/.cache/ms-playwright

LIST=$(../.venv/bin/python -m newsscrapers.run --status 2>/dev/null | awk '$1=="RUN"{print $2}')
[ -z "$LIST" ] && { echo "news tick: no runnable sources"; exit 1; }
mapfile -t ALL <<< "$LIST"
N=${#ALL[@]}
IDX=$(cat "$STATE" 2>/dev/null || echo 0)
case "$IDX" in (*[!0-9]*|"") IDX=0;; esac
[ "$IDX" -ge "$N" ] && IDX=0

SUM=""
RAN=0
LANDED=0
ERRS=0
i=0
while [ "$i" -lt "$CHUNK" ] && [ "$i" -lt "$N" ]; do
  NAME=${ALL[$(( (IDX + i) % N ))]}
  T=$(src_timeout_for "$NAME")
  RES=$(NWS_SOURCE_TIMEOUT="$T" timeout $((T + 60)) ../.venv/bin/python -m newsscrapers.run \
        --source "$NAME" --hours 30 --limit 250 2>&1)
  RC=$?
  F=$(echo "$RES" | grep -oE 'fetched=[0-9]+' | tail -1 | grep -oE '[0-9]+')
  E=$(echo "$RES" | grep -oE 'errors=[0-9]+' | tail -1 | grep -oE '[0-9]+')
  LANDED=$(( LANDED + ${F:-0} ))
  ERRS=$(( ERRS + ${E:-0} ))
  RAN=$(( RAN + 1 ))
  if [ "$RC" -ne 0 ]; then
    SUM="$SUM
  $NAME rc=$RC: $(echo "$RES" | tail -1)"
    ERRS=$(( ERRS + 1 ))
  fi
  i=$(( i + 1 ))
done
echo $(( (IDX + RAN) % N )) > "$STATE"

if [ "$LANDED" -gt 0 ] || [ "$ERRS" -gt 0 ]; then
  echo "news tick chunk @$IDX/$N: sources=$RAN fetched=$LANDED errors=$ERRS$SUM"
fi
exit 0
