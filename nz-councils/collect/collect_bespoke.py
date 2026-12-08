#!/usr/bin/env python3
"""Bespoke-council collector: queue-driven walker for the council sites whose
candidate meeting pages registry/discovery.jsonl lists (platform=bespoke).

Per-site listing parse as we go: one candidate page fetch (2 s floor, one
connection at a time per host), generic anchor parse for published documents,
kind from the site's own words (agenda / minutes / attachment keywords),
meeting date from the page context, body from the nearest heading. A site that
resists is gap-rowed and moved past -- never a hold, never hammered.

Row shape (estate collector contract, same as collect_resolve.py):
  id       council/<meeting-key>/<kind>          (permanent, minted from the
           source url hash + parsed date so a later date re-parse cannot
           re-key a row)
  kind     agenda | minutes | attachment
  attachment rows carry parent_id (agenda row of the same parsed block when
  one exists), attachment_no, title. pages NOT computed (no PDF parsing).

Documents: whole as fetched, sha256 + capture block, no extraction into
fields. Politeness: one fetch per document address ever (url+sha cross-check
against the manifest before any fetch); every failed read = one gap ledger row
and moved past; a failed address is never re-fetched inside a run.

Usage:
  python3 collect/collect_bespoke.py --council kaipara [--max-docs 3] \
      [--candidates 1] [--dump-listing path]
"""
import argparse
import datetime as dt
import hashlib
import html
import json
import os
import re
import ssl
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
DISCOVERY = os.path.join(ROOT, "registry", "discovery.jsonl")

UA = "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"
PACE = 2.0
TIMEOUT = 60
_CTX = ssl.create_default_context()
_last = [0.0]

A_RE = re.compile(r'<a\b([^>]*)>(.*?)</a>', re.I | re.S)
ATTR = re.compile(r'(\w+)="([^"]*)"')
HREF_DOC = re.compile(r'\.(pdf|docx?)($|[?#])', re.I)
WRAPPER_HINTS = ("redirecttodoc", "?url=", "download", "getfile", "file=")
KIND_MIN = re.compile(r'minute|confirmed', re.I)
KIND_ATT = re.compile(r'attachment|appendix|supplement|submission', re.I)
KIND_AGN = re.compile(r'agenda|order paper|business paper', re.I)
DATE_RES = [
    re.compile(r'\b(\d{1,2})\s+([A-Za-z]{3,9})\s+(\d{4})\b'),
    re.compile(r'\b(\d{4})-(\d{2})-(\d{2})\b'),
    re.compile(r'\b(\d{1,2})/(\d{1,2})/(\d{4})\b'),
]
MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct",
     "nov", "dec"])}
HEADING_RE = re.compile(r'<h[1-4][^>]*>(.*?)</h[1-4]>', re.I | re.S)
MEETING_CTX = re.compile(r'meeting|agenda|minute|hui', re.I)
IFRAME_RE = re.compile(r'<iframe\b[^>]*src="([^"]+)"[^>]*>', re.I)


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


def _throttle():
    wait = PACE - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.time()


def fetch(url):
    _throttle()
    if " " in url:
        url = urllib.parse.quote(url, safe="/:?&=%#+;,@" + chr(37))
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept": "text/html,*/*"})
    with urllib.request.urlopen(req, timeout=TIMEOUT, context=_CTX) as r:
        return r.read(), dict(r.headers), r.status


def _txt(s):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s or "")).split())


def _attrs(tag):
    return {k.lower(): v for k, v in ATTR.findall(tag)}


def parse_date(text):
    """(iso or None) from the first date-looking string in text."""
    m = DATE_RES[1].search(text)
    if m:
        return "%s-%s-%s" % (m.group(1), m.group(2), m.group(3))
    m = DATE_RES[0].search(text)
    if m:
        mon = MONTHS.get(m.group(2)[:3].lower())
        if mon:
            return "%s-%02d-%02d" % (m.group(3), mon, int(m.group(1)))
    m = DATE_RES[2].search(text)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), m.group(3)
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return "%s-%02d-%02d" % (y, mo, d)
    return None


def parse_listing(page_html, page_url):
    """Generic anchor walk. Returns dicts:
    {url, kind, title, label, date_iso, body, order}.
    A bare published file is only accepted with MEETING context (kind words in
    the link, or a date / meeting word in the surrounding block) so site
    assets (forms, dog-control flyers) never enter the corpus."""
    text = page_html
    headings = [(hm.start(), _txt(hm.group(1))) for hm in HEADING_RE.finditer(text)]
    out = []
    for am in A_RE.finditer(text):
        a = _attrs(am.group(1))
        href_raw = html.unescape(a.get("href", ""))
        if not href_raw or href_raw.startswith(("#", "mailto:", "javascript:")):
            continue
        low = href_raw.lower()
        is_doc = bool(HREF_DOC.search(low)) or any(h in low for h in WRAPPER_HINTS)
        if not is_doc:
            continue
        label = _txt(am.group(2))
        title = html.unescape(a.get("title", ""))
        probe = " ".join([label, title, href_raw])
        has_kind_word = bool(KIND_MIN.search(probe) or KIND_ATT.search(probe)
                             or KIND_AGN.search(probe))
        ctx = text[max(0, am.start() - 700):am.start() + 300]
        ctx_date = parse_date(ctx)
        link_date = parse_date(title) or parse_date(label)
        # strong gate: the site's own kind word on the LINK, plus a parseable
        # date on the link or in its block. Nav regions are saturated with the
        # word "meeting", so context words alone never qualify.
        if not (has_kind_word and (link_date or ctx_date is not None)):
            continue  # bare site asset or nav PDF, not a meeting document
        if KIND_MIN.search(probe):
            kind = "minutes"
        elif KIND_ATT.search(probe):
            kind = "attachment"
        elif KIND_AGN.search(probe):
            kind = "agenda"
        else:
            # classify by neighbouring words in the block
            if KIND_MIN.search(ctx):
                kind = "minutes"
            elif KIND_ATT.search(ctx):
                kind = "attachment"
            else:
                kind = "agenda"
        body = ""
        for pos, h in headings:
            if pos < am.start():
                body = h
            else:
                break
        date_iso = link_date or ctx_date
        url = urllib.parse.urljoin(page_url, href_raw)
        out.append({"url": url, "kind": kind,
                    "title": title or label, "label": label,
                    "date_iso": date_iso, "body": body,
                    "order": am.start()})
    return out


def parse_with_iframe(page_html, page_url, fetch_fn):
    """Listing parse; if the page embeds a meeting-portal iframe (e.g. an
    eScribe published-meetings frame), follow it ONE level and merge."""
    docs = parse_listing(page_html, page_url)
    if docs:
        return docs, None
    for im in IFRAME_RE.finditer(page_html):
        src = html.unescape(im.group(1))
        if "meet" not in src.lower():
            continue
        iframe_url = urllib.parse.urljoin(page_url, src)
        try:
            body, _h, _s = fetch_fn(iframe_url)
        except Exception:  # noqa: BLE001
            return [], iframe_url
        return parse_listing(body.decode("utf-8", "replace"), iframe_url), iframe_url
    return [], None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--council", required=True)
    ap.add_argument("--max-docs", type=int, default=0, help="0 = unbounded")
    ap.add_argument("--candidates", type=int, default=1,
                    help="candidate meeting pages to try this run")
    ap.add_argument("--dump-listing", help="save the listing HTML here (dev)")
    args = ap.parse_args()

    disc = None
    for d in load_jsonl(DISCOVERY):
        if d.get("id") == args.council:
            disc = d
            break
    if not disc or not disc.get("candidates"):
        print("no bespoke candidates for", args.council)
        return 1

    cdir = os.path.join(DATA, args.council)
    docdir = os.path.join(cdir, "docs")
    os.makedirs(docdir, exist_ok=True)
    manifest_path = os.path.join(cdir, "manifest.jsonl")
    gap_path = os.path.join(ROOT, "gaps", args.council + ".jsonl")

    existing = load_jsonl(manifest_path)
    seen_urls = {r["url"] for r in existing if r.get("url")}
    seen_sha = {r["capture"]["sha256"] for r in existing if r.get("capture")}
    print("existing manifest rows:", len(existing), "unique urls:", len(seen_urls))

    stats = {"docs_seen": 0, "docs_fetched": 0, "docs_skipped": 0,
             "bytes": 0, "gaps": 0, "errors": 0}
    failed_urls = set()
    host = urllib.parse.urlparse(disc["candidates"][0]["url"]).netloc
    done = 0

    for cand in disc["candidates"]:
        if done >= args.candidates:
            break
        if args.max_docs and stats["docs_fetched"] >= args.max_docs:
            break
        page_url = cand["url"]
        try:
            body, _h, status = fetch(page_url)
        except Exception as e:  # noqa: BLE001
            stats["gaps"] += 1
            append_jsonl(gap_path, {"source": host, "url": page_url,
                                    "reason": "listing-fetch: " + repr(e)[:160],
                                    "status": "failed", "at": now_iso(),
                                    "listing": "candidate score %s" % cand.get("score"),
                                    "kind": "listing"})
            continue
        page_html = body.decode("utf-8", "replace")
        if args.dump_listing and not os.path.exists(args.dump_listing):
            with open(args.dump_listing, "w") as f:
                f.write(page_html)
        docs, iframe_url = parse_with_iframe(page_html, page_url, fetch)
        if iframe_url:
            print("%s: followed meeting iframe %s -> %d document links"
                  % (args.council, iframe_url, len(docs)))
        else:
            print("%s: %d document links on %s" % (args.council, len(docs), page_url))
        if not docs:
            # the page resists this parse: one gap row, move past
            stats["gaps"] += 1
            append_jsonl(gap_path, {"source": host, "url": iframe_url or page_url,
                                    "reason": "listing-parse: 0 meeting documents",
                                    "status": "failed", "at": now_iso(),
                                    "listing": "candidate score %s" % cand.get("score"),
                                    "kind": "listing"})
            continue
        done += 1

        # parent linkage: per (date, body) block the first agenda row
        block_order = []
        blocks = {}
        for d in docs:
            bkey = (d["date_iso"] or "nodate", d["body"][:80])
            if bkey not in blocks:
                blocks[bkey] = {"agenda": None, "att_n": 0}
                block_order.append(bkey)
        for bkey in block_order:
            for d in docs:
                dk = (d["date_iso"] or "nodate", d["body"][:80])
                if dk == bkey and d["kind"] == "agenda":
                    blocks[bkey]["agenda"] = d["url"]
                    break

        for d in docs:
            if args.max_docs and stats["docs_fetched"] >= args.max_docs:
                break
            stats["docs_seen"] += 1
            if d["url"] in seen_urls or d["url"] in failed_urls:
                stats["docs_skipped"] += 1
                continue
            uh = hashlib.sha1(d["url"].encode()).hexdigest()[:10]
            date_part = (d["date_iso"] or "nodate").replace("-", "")
            body_part = re.sub(r"[^a-z0-9]+", "-", (d["body"] or "").lower())[:40].strip("-")
            mkey = "%s_%s_%s" % (date_part, body_part, uh)
            row_id = "%s/%s/%s" % (args.council, mkey, d["kind"])
            parent_id = None
            ano = None
            if d["kind"] == "attachment":
                bkey = (d["date_iso"] or "nodate", d["body"][:80])
                parent_url = blocks[bkey]["agenda"]
                if parent_url:
                    pk = hashlib.sha1(parent_url.encode()).hexdigest()[:10]
                    parent_id = "%s/%s_%s_%s/agenda" % (
                        args.council, date_part, body_part, pk)
                blocks[bkey]["att_n"] += 1
                ano = blocks[bkey]["att_n"]
                row_id = "%s/%s/attachment/%d" % (args.council, mkey, ano)

            label = "%s#%s" % (args.council, row_id)
            try:
                body_bytes, headers, status = fetch(d["url"])
            except Exception as e:  # noqa: BLE001
                stats["errors"] += 1
                stats["gaps"] += 1
                failed_urls.add(d["url"])
                append_jsonl(gap_path, {"source": host, "url": d["url"],
                                        "reason": "doc-fetch: " + repr(e)[:160],
                                        "status": "failed", "at": now_iso(),
                                        "listing": label, "kind": d["kind"]})
                continue
            sha = hashlib.sha256(body_bytes).hexdigest()
            if sha in seen_sha:
                stats["docs_skipped"] += 1
                seen_urls.add(d["url"])
                continue
            ext = os.path.splitext(urllib.parse.urlparse(d["url"]).path)[1].lower()
            if ext not in (".pdf", ".doc", ".docx", ".htm", ".html"):
                ct = (headers.get("Content-Type") or "").lower()
                ext = ".pdf" if "pdf" in ct else ".bin"
            path = os.path.join(docdir, sha[:2] + os.sep + sha + ext)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if not os.path.exists(path):
                with open(path, "wb") as f:
                    f.write(body_bytes)

            row = {
                "id": row_id,
                "council": args.council,
                "body": d["body"],
                "meeting_date": d["date_iso"],
                "kind": d["kind"],
                "url": d["url"],
                "title": d["title"],
                "source": {"platform": "bespoke", "instance": host,
                           "source_meeting_id": mkey,
                           "source_doc_id": uh,
                           "source_doc_name": d["url"].rsplit("/", 1)[-1][:120],
                           "listing_page": page_url},
                "capture": {"fetched_at": now_iso(), "url": d["url"],
                            "http_status": status, "sha256": sha,
                            "bytes": len(body_bytes),
                            "content_type": headers.get("Content-Type") or ""},
                "updated_at": now_iso(),
                "file": os.path.relpath(path, cdir),
            }
            if d["kind"] == "attachment":
                row["parent_id"] = parent_id
                row["attachment_no"] = ano
            append_jsonl(manifest_path, row)
            seen_urls.add(d["url"])
            seen_sha.add(sha)
            stats["docs_fetched"] += 1
            stats["bytes"] += len(body_bytes)
            print("  landed", label, d["kind"], d["date_iso"], len(body_bytes), "bytes")

    print(json.dumps(stats, indent=2))
    with open(os.path.join(cdir, "last_run.json"), "w") as f:
        json.dump({"at": now_iso(), "platform": "bespoke", "stats": stats}, f, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
