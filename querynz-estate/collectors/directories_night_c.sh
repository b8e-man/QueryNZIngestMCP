#!/bin/sh
# Directories night tick C (02:00 NZ): archived captures only.
# Split from tick A because the combined probes+captures chain measured past
# the scheduler's 4800s no_agent cap. Newest-first queue (Arthur's
# preference, 2026-12-07); the stage's own 3900s deadline stops it clean and
# it resumes next tick. Per-night ceilings are the SUM of the ticks.
exec sh /opt/data/scripts/directories_weekly.sh c 350
