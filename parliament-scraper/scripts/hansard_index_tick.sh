#!/bin/bash
# hansard index tick — re-enumerates the parliament.nz pb sitemap pages
# (order papers, committees, info — NOT transcripts) into pb_index.jsonl.
# Append-only, dedupe by url+lastmod. Silent when nothing new.
cd /opt/data/parliament-scraper || exit 1
OUT=$(python3 /opt/data/scripts/hansard_index_tick.py 2>&1)
RC=$?
if [ $RC -ne 0 ]; then echo "hansard-index exited $RC:"; echo "$OUT"; exit 1; fi
if [ -n "$OUT" ]; then echo "$OUT"; fi
exit 0
