#!/bin/sh
# council-meetings backfill wave tick (Tier 1, Resolve tenants).
# Quiet-when-idle: non-empty stdout = landings or failures.
# Liveness state = /opt/data/nz-councils/state/wave_state.json (night counter
# and cursors advance every run) + per-council manifest rows.
set -e
export PYTHONUNBUFFERED=1
cd /opt/data/nz-councils
mkdir -p runtime
if ! python3 collect/council_wave.py 65 >> runtime/council_wave.log 2>&1; then
  echo "council wave tick: FAILURES (see runtime/council_wave.log)"
  exit 1
fi
NEW=$(tail -n 20 runtime/council_wave.log | grep -c "landed" || true)
if [ "$NEW" -gt 0 ]; then
  tail -n 1 runtime/council_wave.log
fi
