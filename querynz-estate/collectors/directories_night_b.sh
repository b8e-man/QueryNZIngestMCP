#!/bin/sh
# Directories night tick B (01:00 NZ): CDX walk (150 pages) + CC walk (50 queries).
# Split from tick A because web.archive.org measures ~21.6 s/request and the
# full chain cannot fit the scheduler's 4800s cap in one run.
exec sh /opt/data/scripts/directories_weekly.sh b 200
