"""Resolve-tenant collector: agendas + minutes -> manifest + raw bytes.

One connection at a time per host, one fetch per address ever, gap ledger for
every failed read, retryable failures (never terminal). Bounded date window.

Usage:
  python3 collect/collect_resolve.py --tenant npdc --council new-plymouth \
      --since 2026-01-01 --until 2026-12-04 --kinds agenda,minutes
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import resolve_api as api  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

FILE_FIELDS = [("agendaFile", "agenda"), ("minutesFile", "minutes"),
               ("packetFile", "packet")]


def now_iso():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def load_jsonl(path):
    if not os.path.exists(path):
        return []
    out = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def append_jsonl(path, row):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps(row) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tenant", required=True)
    ap.add_argument("--council", required=True)
    ap.add_argument("--since", required=True)
    ap.add_argument("--until", required=True)
    ap.add_argument("--kinds", default="agenda,minutes")
    ap.add_argument("--max-docs", type=int, default=0, help="0 = unbounded")
    args = ap.parse_args()

    kinds = [k.strip() for k in args.kinds.split(",") if k.strip()]
    cdir = os.path.join(DATA, args.council)
    docdir = os.path.join(cdir, "docs")
    os.makedirs(docdir, exist_ok=True)
    manifest_path = os.path.join(cdir, "manifest.jsonl")
    gap_path = os.path.join(ROOT, "gaps", args.council + ".jsonl")

    existing = load_jsonl(manifest_path)
    seen_urls = {r["url"] for r in existing}
    seen_sha = {r["capture"]["sha256"] for r in existing if r.get("capture")}
    print("existing manifest rows:", len(existing), "unique urls:", len(seen_urls))

    t0 = time.time()
    stats = {"meetings": 0, "docs_seen": 0, "docs_fetched": 0, "docs_skipped": 0, "capped": False,
             "bytes": 0, "gaps": 0, "errors": 0}

    meetings = api.list_events(args.tenant, args.since, args.until, kind="past")
    print("meetings in window:", len(meetings))
    stats["meetings"] = len(meetings)

    for m in meetings:
        try:
            detail = api.event_detail(args.tenant, m["id"])
        except Exception as e:  # noqa: BLE001
            stats["errors"] += 1
            append_jsonl(gap_path, {
                "source": args.tenant, "url": api.API_BASE + "/public/Events/" + str(m["id"]),
                "reason": "detail-fetch: " + repr(e)[:160], "status": "failed", "at": now_iso(),
                "listing": "events " + args.since + ".." + args.until, "kind": "meeting"})
            continue

        meeting_date = (detail.get("eventDate") or "")[:10]
        body = detail.get("meetingTypeName") or detail.get("name") or ""

        for field, kind in FILE_FIELDS:
            if kind not in kinds:
                continue
            fo = detail.get(field)
            if not fo:
                continue
            stats["docs_seen"] += 1
            if args.max_docs and stats["docs_fetched"] >= args.max_docs:
                stats["capped"] = True
                break

            label = "%s#%s/%s" % (args.council, detail.get("id"), kind)
            if fo.get("name") in seen_urls:
                stats["docs_skipped"] += 1
                continue

            try:
                signed, fname = api.resolve_file_url(args.tenant, fo)
            except Exception as e:  # noqa: BLE001
                stats["errors"] += 1
                append_jsonl(gap_path, {
                    "source": args.tenant,
                    "url": "AgendaFiles?id=%s&type=%s" % (fo.get("id"), fo.get("type")),
                    "reason": "resolve-url: " + repr(e)[:160], "status": "failed",
                    "at": now_iso(), "listing": label, "kind": kind})
                continue

            try:
                body_bytes, headers, status = api.fetch_url(signed)
            except Exception as e:  # noqa: BLE001
                stats["errors"] += 1
                append_jsonl(gap_path, {
                    "source": args.tenant, "url": signed.split("?")[0],
                    "reason": "doc-fetch: " + repr(e)[:160], "status": "failed",
                    "at": now_iso(), "listing": label, "kind": kind})
                continue

            sha = hashlib.sha256(body_bytes).hexdigest()
            if sha in seen_sha:
                stats["docs_skipped"] += 1
                seen_urls.add(fo.get("name"))
                continue

            ext = ".pdf" if (fname or "").lower().endswith(".pdf") else ".bin"
            path = os.path.join(docdir, sha[:2] + os.sep + sha + ext)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if not os.path.exists(path):
                with open(path, "wb") as f:
                    f.write(body_bytes)

            row = {
                "id": "%s/%s/%s" % (args.council, detail.get("id"), kind),
                "council": args.council,
                "body": body,
                "meeting_date": meeting_date,
                "kind": kind,
                "url": signed.split("?")[0],
                "source": {"platform": "resolve", "tenant": args.tenant,
                           "source_meeting_id": detail.get("id"),
                           "source_doc_id": fo.get("id"),
                           "source_doc_name": fname},
                "capture": {"fetched_at": now_iso(), "url": signed.split("?")[0],
                            "http_status": status, "sha256": sha,
                            "bytes": len(body_bytes),
                            "content_type": headers.get("Content-Type") or ""},
                "updated_at": now_iso(),
                "file": os.path.relpath(path, cdir),
            }
            append_jsonl(manifest_path, row)
            seen_urls.add(fo.get("name"))
            seen_sha.add(sha)
            stats["docs_fetched"] += 1
            stats["bytes"] += len(body_bytes)
            print("  landed", label, kind, meeting_date, len(body_bytes), "bytes")

    stats["elapsed_s"] = round(time.time() - t0, 1)
    stats["throughput_docs_per_min"] = round(
        stats["docs_fetched"] / max(stats["elapsed_s"] / 60.0, 0.01), 1)
    print(json.dumps(stats, indent=2))
    with open(os.path.join(cdir, "last_run.json"), "w") as f:
        json.dump({"at": now_iso(), "window": [args.since, args.until],
                   "kinds": kinds, "stats": stats}, f, indent=2)
    if stats["capped"]:
        # walk truncated at --max-docs: exit 3 so the driver knows NOT to
        # advance its cursor (the window re-walks; seen-set skips held rows)
        sys.exit(3)


if __name__ == "__main__":
    main()
