#!/usr/bin/env python3
"""Archived captures: every distinct digest per URL in id_ raw form from the
Wayback, at <=200/night. The capture queue is built from the landed cdx-rows
documents: one entry per (original, digest) pair not yet captured. Each
capture lands whole as fetched (kind=capture) with its archive, timestamp,
original URL and CDX digest in extra, so every version dates itself.
"""
import os
import sys

sys.path.insert(0, "/opt/data/scripts")
import directories_lib as dl


def build_queue(corpus):
    """(original, digest, timestamp, mimetype, statuscode) tuples from the
    corpus's landed cdx-rows docs, deduped against captured state."""
    captured = dl.load_state(corpus, "captured_pairs.json", {})  # "orig|digest" -> sha
    queue = []
    for row in dl.read_manifest(corpus):
        if row.get("kind") != "cdx-rows":
            continue
        body = dl.read_doc(corpus, row["file"]).decode("utf-8", "replace")
        for line in body.splitlines():
            parts = line.strip().split(" ")
            if len(parts) < 7:
                continue
            urlkey, ts, original, mimetype, statuscode, digest, length = parts[:7]
            key = original + "|" + digest
            if key in captured:
                continue
            queue.append((original, digest, ts, mimetype, statuscode, length))
    # NEWEST-FIRST (Arthur's preference, 2026-12-07): the most recent
    # captures gather first; older eras trickle in as backfill. ts is a
    # fixed-width stamp so lexicographic order is chronological.
    queue.sort(key=lambda q: q[2], reverse=True)
    return queue, captured


def main():
    sample_mode = len(sys.argv) > 1 and sys.argv[1] == "--sample"
    budget = int(sys.argv[2]) if sample_mode and len(sys.argv) > 2 else (
        int(sys.argv[1]) if len(sys.argv) > 1 and not sample_mode else 200)
    # wall-clock guard: stop cleanly BEFORE the scheduler's 4800s no_agent
    # hard-kill and resume next tick (state saved on exit; under-running a
    # per-night ceiling is fine, exceeding the cap is the breach)
    import time as _time
    deadline = _time.monotonic() + float(os.environ.get("DIR_CAPTURE_DEADLINE_S", "3900"))
    per_corpus = [("whitepages", "whitepages.co.nz"), ("yellow", "yellow.co.nz"),
                  ("yellow", "yellowpages.co.nz")]
    used = 0
    for corpus, host in per_corpus:
        if used >= budget:
            break
        queue, captured = build_queue(corpus)
        hostq = [q for q in queue if host in q[0]]
        print("%s: %d distinct (url,digest) pairs uncaptured" % (corpus, len(hostq)))
        n = 0
        for original, digest, ts, mimetype, statuscode, length in hostq:
            if used >= budget or n >= budget:
                break
            if _time.monotonic() > deadline:
                print("capture deadline reached; state saved, resuming next tick")
                dl.save_state(corpus, "captured_pairs.json", captured)
                print("captures done, fetches used: %d" % used)
                return 0
            # id_ raw form
            cap_url = ("https://web.archive.org/web/" + ts + "id_/" + original)
            r = dl.http_get(cap_url, "capture", corpus)
            used += 1
            n += 1
            ch = dl.looks_challenged(r)
            if ch:
                dl.ledger("web.archive.org", cap_url, ch, r["status"], note="capture")
                captured[original + "|" + digest] = "LEDGER:" + ch
                continue
            if not r["ok"] or r["status"] != 200:
                dl.ledger("web.archive.org", cap_url, "http-%s" % r["status"],
                          r["status"], note="capture")
                captured[original + "|" + digest] = "FAIL:http-%s" % r["status"]
                continue
            row = dl.land(corpus, "capture", cap_url, r, {
                "route": "wayback-id_", "archive": "web.archive.org",
                "capture_timestamp": ts, "original": original,
                "cdx_digest": digest, "cdx_mimetype": mimetype,
                "cdx_statuscode": statuscode, "cdx_length": length,
            })
            captured[original + "|" + digest] = row.get("sha256", "")
            if not row.get("dedup"):
                print("capture landed %s ts=%s -> %s (%d bytes)"
                      % (original, ts, row.get("sha256"), row.get("size", 0)))
            if used % 20 == 0:
                dl.save_state(corpus, "captured_pairs.json", captured)
            if sample_mode:
                break  # one capture per corpus in sample mode
        dl.save_state(corpus, "captured_pairs.json", captured)
    print("captures done, fetches used: %d" % used)
    return 0


if __name__ == "__main__":
    sys.exit(main())
