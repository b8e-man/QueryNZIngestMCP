#!/bin/bash
# parliament.nz scraper tick — run via cron (no_agent script)
# Uses the venv python that has playwright installed.
# Each stage is bounded by `timeout` (the no_agent cap is 4800s; 2400s per
# stage leaves both room to finish and a hard kill so a hung child cannot
# orphan past the cap — the earlier orphan accumulation came from the bare
# `python ...` calls surviving the scheduler's SIGKILL of this wrapper).
set -uo pipefail
cd /opt/data/parliament-scraper

timeout --kill-after=30 2400 .venv/bin/python scrape_pb.py --tier2-budget 3 --pdf-days 14
timeout --kill-after=30 2400 .venv/bin/python scrape_records.py
