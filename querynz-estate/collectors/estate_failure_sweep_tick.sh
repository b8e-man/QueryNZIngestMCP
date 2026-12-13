#!/bin/bash
# Lightweight collector-failure sweep tick (estate-decay@2026-12-07, prevention
# (d)): cron-store check only — any collector job owning a qnz-mcp corpus whose
# last scheduled run failed gets a same-day channel report. Quiet when nothing
# is failing. The full staleness pass (daily 08:00) owns retries; this tick
# only makes failures visible the day they happen. Runs the heavy script in
# --failures mode so the logic lives in ONE place.
exec python3 /opt/data/scripts/estate_staleness_watch.py --failures
