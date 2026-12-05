#!/usr/bin/env python3
"""Per-corpus numbers table for the retention contract (2026-12-05).

The consumer asked, before we arm the window on the existing corpora: per
corpus, records held, stored bytes, and what the 14-day window would delete
first. Records = SERVED records (from the ship snapshot over JSON-RPC, not
manifest rows — re-lands do not add records). Bytes = the retained raw bytes
a record points at (file_fields), deduped by path; kind=docs corpora are the
pages_dir tree. Arrivals in the last 14 days = the steady-state window size
(what the window holds once the first wave has passed).

Writes numbers_table_20261205.json + prints a markdown table.
"""
import glob
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import yaml

BASE = "/opt/data/qnz-mcp"
OUT = os.path.join(BASE, "numbers_table_20261205.json")
CUT = (datetime.now(timezone.utc) - timedelta(days=14)).isoformat(
    timespec="seconds")
ARRIVAL_KEYS = ("fetched_at", "_fetched_at", "_collected", "fetched",
                "landed_at", "first_landed", "ts")


def pick_stamp(row):
    # same chain as the index's served `arrived` stamp, so the table matches
    # what corpora() reports as newest_arrival
    for k in ARRIVAL_KEYS:
        v = row.get(k)
        if v:
            return str(v)
    return ""


def main():
    cfg = yaml.safe_load(open(os.path.join(BASE, "corpora.yaml")))
    snap = {}
    snap_at = None
    p = os.path.join(BASE, "ship_baseline_20261205.json")
    if os.path.exists(p):
        d = json.load(open(p))
        if isinstance(d.get("corpora"), dict):
            snap = d["corpora"]
            snap_at = d.get("at")
    rows_out = []
    uniq = {}
    tot = {"records": 0, "bytes": 0, "rows": 0, "w14_rows": 0, "w14_bytes": 0}
    for name, c in cfg["corpora"].items():
        records = (snap.get(name) or {}).get("records")
        bytes_ = 0
        missing = 0
        nrows = 0
        w14_rows = 0
        w14_bytes = 0
        oldest = newest = ""
        if c.get("kind") == "docs":
            pages = c.get("pages_dir")
            seen = set()
            for root, _dirs, files in os.walk(pages or "."):
                for fn in files:
                    p = os.path.join(root, fn)
                    if p in seen:
                        continue
                    seen.add(p)
                    uniq[p] = True
                    try:
                        st = os.stat(p)
                        bytes_ += st.st_size
                        if st.st_mtime > (datetime.now(timezone.utc)
                                          - timedelta(days=14)).timestamp():
                            w14_bytes += st.st_size
                    except OSError:
                        missing += 1
            # arrival stamps ride the captures rows (same chain as the served
            # `arrived` stamp); page bytes are counted by mtime above.
            cf = c.get("captures_file") or c.get("extracted_file")
            if cf and os.path.exists(cf):
                for line in open(cf, encoding="utf-8", errors="replace"):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    nrows += 1
                    st = pick_stamp(r)
                    if st and (not oldest or st < oldest):
                        oldest = st
                    if st and st > newest:
                        newest = st
                    if st and st > CUT:
                        w14_rows += 1
        else:
            rfs = c.get("record_file") or []
            rfs = rfs if isinstance(rfs, list) else [rfs]
            paths = []
            for it in rfs:
                if any(ch in it for ch in "*?["):
                    paths.extend(sorted(glob.glob(it)))
                else:
                    paths.append(it)
            fkeys = c.get("file_fields") or ["file", "path", "raw_file", "raw"]
            seen = set()
            w14_seen = set()
            for mf in paths:
                if not os.path.exists(mf):
                    continue
                for line in open(mf, encoding="utf-8", errors="replace"):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    nrows += 1
                    st = pick_stamp(r)
                    if st and (not oldest or st < oldest):
                        oldest = st
                    if st and st > newest:
                        newest = st
                    fp = next((r.get(k) for k in fkeys if r.get(k)), None)
                    sz = 0
                    if fp:
                        fp = str(fp)
                        if not os.path.isabs(fp):
                            fp = os.path.join(
                                c.get("path_root") or os.path.dirname(mf),
                                fp.lstrip("/"))
                        if fp not in seen:
                            seen.add(fp)
                            try:
                                sz = os.path.getsize(fp)
                                bytes_ += sz
                            except OSError:
                                missing += 1
                        uniq[fp] = True
                    if st and st > CUT:
                        w14_rows += 1
                        if fp and fp not in w14_seen:
                            w14_seen.add(fp)
                            w14_bytes += sz
        rows_out.append({
            "corpus": name, "label": c.get("label"),
            "records_held": records, "manifest_rows": nrows,
            "stored_bytes": bytes_, "byte_files_missing": missing,
            "oldest_arrival": oldest or None, "newest_arrival": newest or None,
            "landed_last_14d_rows": w14_rows,
            "landed_last_14d_bytes": w14_bytes,
        })
        tot["records"] += records or 0
        tot["bytes"] += bytes_
        tot["rows"] += nrows
        tot["w14_rows"] += w14_rows
        tot["w14_bytes"] += w14_bytes
        print("%-42s recs=%-8s rows=%-8s bytes=%-12d 14d=%d/%dB"
              % (name, records, nrows, bytes_, w14_rows, w14_bytes), flush=True)

    out = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "counts_as_at": snap_at,
           "window_days": 14, "note": (
               "records_held = served records (JSON-RPC snapshot), not manifest "
               "rows. stored_bytes = the retained raw bytes the records point "
               "at (deduped by path). landed_last_14d = the steady-state the "
               "window holds after the first wave."),
           "totals": tot,
           "unique_byte_files": len(uniq),
           "totals_unique_bytes_note": (
               "corpus byte sums can overlap where two corpora point at the "
               "same stored file; the unique total is the disk truth"),
           "corpora": rows_out}
    with open(OUT, "w") as f:
        json.dump(out, f, indent=1)
    utot = 0
    for fp in uniq:
        try:
            utot += os.path.getsize(fp)
        except OSError:
            pass
    out["totals_unique_bytes"] = utot
    with open(OUT, "w") as f:
        json.dump(out, f, indent=1)
    print()
    print("TOTAL records=%d rows=%d bytes=%.1fGB unique=%.1fGB "
          "14d-arrivals=%d rows/%.1fGB"
          % (tot["records"], tot["rows"], tot["bytes"] / 1e9, utot / 1e9,
             tot["w14_rows"], tot["w14_bytes"] / 1e9))
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
