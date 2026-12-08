#!/usr/bin/env python3
"""InfoCouncil collector: agendas + minutes + attachments -> manifest + raw bytes.

Same row shape as collect_resolve.py (id council/<meeting-key>/<kind>, capture
block whole-as-fetched, source block, updated_at), with attachment rows that
carry the PARENT agenda/minutes row id, the attachment number and the
site-stated title. pages is deliberately NOT computed (no PDF parsing -- the
consumer holds the bytes; their estate-council-meetings-go@2026-12-06 ask #3
listed pages, the bring-forward report declares it not computed).

Per-body year walks: the site's YEAR select is the archive axis (one listing
page per year covers ALL bodies), so the wave drives us one --year at a time.

Filename grammar parsed as tokens (infocouncil_api.parse_doc_path):
  <BODY>_<yyyymmdd>_<AGN|MIN|ATT>_<docid>[_SUP|_ATT|_ATT_EXCLUDED...][_AT][_WEB].(htm|pdf)
  AGN -> agenda, MIN -> minutes, ATT -> attachment.
  _WEB / .htm renderings are secondary rows: id gets a /web suffix.

Politeness: one connection at a time per host (api.fetch paces 2 s), one fetch
per document address ever (url+sha cross-check against the manifest before any
fetch), every failed read = one gap ledger row and moved past, a URL is never
re-fetched after a failure inside a run.

Usage:
  python3 collect/collect_infocouncil.py --council southland-district --year 2025 \
      [--max-docs 3] [--emit-years] [--base URL] [--kinds agenda,minutes,attachment]
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import infocouncil_api as api  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
REGISTRY = os.path.join(ROOT, "registry", "platforms.json")
YEAR_STATE = os.path.join(ROOT, "state", "years")
KIND_MAP = {"AGN": "agenda", "MIN": "minutes", "ATT": "attachment"}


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
                try:
                    out.append(json.loads(line))
                except Exception:  # noqa: BLE001
                    continue
    return out


def append_jsonl(path, row):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps(row) + "\n")


def base_for(council, override):
    if override:
        return override
    reg = json.load(open(REGISTRY))
    for r in reg:
        if r.get("id") == council:
            if r.get("infocouncil"):
                return r["infocouncil"]
            raise SystemExit("council %s has no infocouncil URL in registry" % council)
    raise SystemExit("council %s not in registry" % council)


def emit_years(council, base):
    """One default-page fetch, cached in state/years/<council>.json."""
    os.makedirs(YEAR_STATE, exist_ok=True)
    path = os.path.join(YEAR_STATE, council + ".json")
    if os.path.exists(path):
        print(open(path).read())
        return
    body, _h, status = api.fetch(base)
    years = api.archive_years(body.decode("utf-8", "replace"))
    if not years:
        years = [dt.date.today().year]
    payload = json.dumps({"council": council, "at": now_iso(), "status": status,
                          "years": sorted(years)}, indent=1)
    with open(path, "w") as f:
        f.write(payload)
    print(payload)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--council", required=True)
    ap.add_argument("--year", type=int, help="archive year to walk")
    ap.add_argument("--base", help="override the registry infocouncil URL")
    ap.add_argument("--emit-years", action="store_true",
                    help="write state/years/<council>.json and exit")
    ap.add_argument("--kinds", default="agenda,minutes,attachment")
    ap.add_argument("--max-docs", type=int, default=0, help="0 = unbounded")
    ap.add_argument("--dump-listing", help="save the year-page HTML here (dev)")
    args = ap.parse_args()

    base = base_for(args.council, args.base)
    host = api.urllib.parse.urlparse(base).netloc  # noqa: attr-defined
    kinds = [k.strip() for k in args.kinds.split(",") if k.strip()]

    if args.emit_years:
        emit_years(args.council, base)
        return

    cdir = os.path.join(DATA, args.council)
    docdir = os.path.join(cdir, "docs")
    os.makedirs(docdir, exist_ok=True)
    manifest_path = os.path.join(cdir, "manifest.jsonl")
    gap_path = os.path.join(ROOT, "gaps", args.council + ".jsonl")

    existing = load_jsonl(manifest_path)
    seen_urls = {r["url"] for r in existing if r.get("url")}
    seen_sha = {r["capture"]["sha256"] for r in existing if r.get("capture")}
    print("existing manifest rows:", len(existing), "unique urls:", len(seen_urls))

    stats = {"meetings": 0, "docs_seen": 0, "docs_fetched": 0, "docs_skipped": 0,
             "bytes": 0, "gaps": 0, "errors": 0}
    failed_urls = set()  # never re-hammer a failed address inside a run
    year = args.year

    url = base
    sep = "&" if "?" in base else "?"
    if year is not None:
        url = base + sep + "year=" + str(year)
    try:
        body, _h, status = api.fetch(url)
    except Exception as e:  # noqa: BLE001
        append_jsonl(gap_path, {"source": host, "url": url,
                                "reason": "listing-fetch: " + repr(e)[:160],
                                "status": "failed", "at": now_iso(),
                                "listing": "year %s" % year, "kind": "listing"})
        print(json.dumps({"error": "listing fetch failed", "gaps": 1}))
        return 1
    html_text = body.decode("utf-8", "replace")
    if args.dump_listing:
        with open(args.dump_listing, "w") as f:
            f.write(html_text)
    meetings = api.parse_listing(html_text, base)
    stats["meetings"] = len(meetings)
    print("year %s: %d meeting rows" % (year, len(meetings)))

    # meeting key = <body-code>_<yyyymmdd> (minted from source identifiers).
    # Collision-safe: a repeated body+date gets a run-order suffix.
    key_use = {}
    # per (meeting key, parent kind) attachment numbering, in site order
    att_no = {}

    for m in meetings:
        papers = m.get("papers") or []
        if not papers:
            continue
        body_code = papers[0].get("body_code") or "X"
        ymd = (m.get("date_iso") or papers[0].get("date") or "").replace("-", "")
        base_key = "%s_%s" % (body_code, ymd or "undated")
        n = key_use.get(base_key, 0)
        key_use[base_key] = n + 1
        mkey = base_key if n == 0 else "%s-%d" % (base_key, n + 1)

        # group papers by parent kind + doc id so web/pdf variants of one
        # attachment share a number
        seen_docids = {}
        for p in papers:
            kind = KIND_MAP.get(p.get("kind", ""), "agenda")
            if kind not in kinds:
                continue
            stats["docs_seen"] += 1
            if args.max_docs and stats["docs_fetched"] >= args.max_docs:
                break
            doc_url = p["doc_url"]
            if doc_url in seen_urls or doc_url in failed_urls:
                stats["docs_skipped"] += 1
                continue

            is_web = (p.get("ext") == "htm") or p.get("is_web")
            if kind == "attachment":
                parent_kind = "minutes" if "minutes" in (p.get("group") or "").lower() \
                    else "agenda"
                dkey = (parent_kind, p.get("doc_id") or p["doc_url"])
                if dkey not in seen_docids:
                    att_no[(mkey, parent_kind)] = att_no.get((mkey, parent_kind), 0) + 1
                    seen_docids[dkey] = att_no[(mkey, parent_kind)]
                ano = seen_docids[dkey]
                row_id = "%s/%s/attachment/%d%s" % (
                    args.council, mkey, ano, "/web" if is_web else "")
                parent_id = "%s/%s/%s" % (args.council, mkey, parent_kind)
            else:
                row_id = "%s/%s/%s%s" % (args.council, mkey, kind,
                                         "/web" if is_web else "")
                parent_id = None
                ano = None

            label = "%s#%s" % (args.council, row_id)
            try:
                body_bytes, headers, status = api.fetch(doc_url)
            except Exception as e:  # noqa: BLE001
                stats["errors"] += 1
                stats["gaps"] += 1
                failed_urls.add(doc_url)
                append_jsonl(gap_path, {"source": host, "url": doc_url,
                                        "reason": "doc-fetch: " + repr(e)[:160],
                                        "status": "failed", "at": now_iso(),
                                        "listing": "year %s | %s" % (year, label),
                                        "kind": kind})
                continue

            sha = hashlib.sha256(body_bytes).hexdigest()
            if sha in seen_sha:
                stats["docs_skipped"] += 1
                seen_urls.add(doc_url)
                continue

            ext = ".htm" if (p.get("ext") == "htm") else (
                ".pdf" if doc_url.lower().endswith(".pdf") else ".bin")
            path = os.path.join(docdir, sha[:2] + os.sep + sha + ext)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if not os.path.exists(path):
                with open(path, "wb") as f:
                    f.write(body_bytes)

            row = {
                "id": row_id,
                "council": args.council,
                "body": m.get("title") or p.get("body_code", ""),
                "meeting_date": m.get("date_iso") or p.get("date"),
                "kind": kind,
                "url": doc_url,
                "title": p.get("title") or p.get("label") or "",
                "source": {"platform": "infocouncil", "instance": host,
                           "source_meeting_id": mkey,
                           "source_doc_id": p.get("doc_id")
                                            or doc_url.rsplit("/", 1)[-1],
                           "source_doc_name": doc_url.rsplit("/", 1)[-1],
                           "suffix_tokens": p.get("suffix_tokens"),
                           "stated_bytes": p.get("size_bytes")},
                "capture": {"fetched_at": now_iso(), "url": doc_url,
                            "http_status": status, "sha256": sha,
                            "bytes": len(body_bytes),
                            "content_type": headers.get("Content-Type") or ""},
                "updated_at": now_iso(),
                "file": os.path.relpath(path, cdir),
            }
            if kind == "attachment":
                row["parent_id"] = parent_id
                row["attachment_no"] = ano
            append_jsonl(manifest_path, row)
            seen_urls.add(doc_url)
            seen_sha.add(sha)
            stats["docs_fetched"] += 1
            stats["bytes"] += len(body_bytes)
            print("  landed", label, kind, row["meeting_date"], len(body_bytes), "bytes")

    stats["elapsed_s"] = None
    print(json.dumps({k: v for k, v in stats.items() if k != "elapsed_s"}, indent=2))
    with open(os.path.join(cdir, "last_run.json"), "w") as f:
        json.dump({"at": now_iso(), "platform": "infocouncil", "year": year,
                   "stats": {k: v for k, v in stats.items() if k != "elapsed_s"}},
                  f, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
