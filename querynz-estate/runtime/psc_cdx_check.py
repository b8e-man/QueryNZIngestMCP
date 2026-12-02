#!/usr/bin/env python3
"""Query Wayback CDX for the PSC/Treasury/MoJ live lists: version counts by year."""
import sys, json, collections
sys.path.insert(0, "/opt/data/querynz-estate/runtime")
import public_sector_organisations_gather as G

for list_source, url in G.LIVE:
    try:
        vers = G.cdx_versions(url, limit=500)
    except Exception as e:
        print("%-45s ERR %s" % (list_source, e))
        continue
    years = collections.Counter(ts[:4] for ts, _ in vers)
    print("%-45s total=%3d years=%s" % (list_source, len(vers), dict(sorted(years.items()))))
    if vers:
        print("     first=%s last=%s" % (vers[0][0], vers[-1][0]))
        spread = G.spread(vers, 8)
        print("     spread(8)=%s" % [ts[:6] for ts, _ in spread])
