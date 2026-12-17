#!/bin/bash
# parliament.nz scraper tick — run via cron (no_agent script)
# Uses the venv python that has playwright installed.
# Each stage is bounded by `timeout` (the no_agent cap is 4800s; 2400s per
# stage leaves both room to finish and a hard kill so a hung child cannot
# orphan past the cap — the earlier orphan accumulation came from the bare
# `python ...` calls surviving the scheduler's SIGKILL of this wrapper).
set -uo pipefail
cd /opt/data/parliament-scraper

# Tier 2 (chromium page-body fetch) is stripped: www.parliament.nz HTML reads
# have been dead since 2026-12-11 (Radware/perfdrive/Azure-403 wall, verified
# across the full escalation ladder 2026-12-16) and re-hammering 617 pending
# pages hourly only burns chromium budget for zero landings. tier2-budget 0
# keeps tier 1 (Hansard PDFs + sitemap diff) running; the sitemap diff is the
# liveness probe — when parliament.nz serves a real sitemap again, restore the
# budget here. State (seen_urls.json) is unchanged, so nothing is lost.
timeout --kill-after=30 2400 .venv/bin/python scrape_pb.py --tier2-budget 0 --pdf-days 14
timeout --kill-after=30 2400 .venv/bin/python scrape_records.py
