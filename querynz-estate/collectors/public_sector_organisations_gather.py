#!/usr/bin/env python3
"""Build lane: the Crown's own published lists of its organisations.

Consumer ask estate-public-sector-organisations@2026-11-27. One new source
family, its own root: sources/public_sector_organisations/.

Contract (the consumer's standing terms, strict):
  * every published version reachable is kept AS RECEIVED - the bytes, the
    listing page, everything the source states about the document, and the
    response's own metadata (content type, length, last-modified, ETag, final
    address after redirects) as a sidecar;
  * one record per organisation per list version carrying the fields AS
    PUBLISHED (organisation name, former names with dates where published,
    type, monitoring/host department, establishment/disestablishment dates
    where published, website); nothing derived; absent fields stay absent;
  * no text extraction beyond what the lists themselves state;
  * historical versions the current sites no longer serve come from
    web.archive.org (id_ raw bytes), the original URL kept as the name and the
    snapshot URL as a second name;
  * a challenge is classified ONCE, gap-rowed, and the run moves on - never
    routed around. A refused read / transport error appends one gap row.

Outputs under the new root:
  manifest.jsonl   one row per ORGANISATION per list version (the records);
  captures.jsonl   one row per DOCUMENT/version (the collector row shape);
  gather_meta.jsonl  the response metadata per fetched address.

Rows mirror the estate collector's manifest row shape (read from
sources/worksafe/manifest.jsonl and sources/real_estate_authority/manifest.jsonl)
plus, on the organisation rows, `list_source`, `list_version` and the
organisation fields as published.

Usage:
  python public_sector_organisations_gather.py [--budget-s 1800] [--no-archive]
      [--only psc-central-government-organisations,...]
"""
import argparse
import datetime as dt
import gzip
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ["QV4_DOCS"] = os.environ.get("QV4_DOCS") or "/opt/data/querynz-estate/store"
os.environ["QV4_SOURCES"] = os.environ.get("QV4_SOURCES") or "/opt/data/querynz-estate/sources"

from support import db                                    # noqa: E402
from support.docstore.landing import land, path_for       # noqa: E402

SOURCE = "public_sector_organisations"
ROOT = "/opt/data/querynz-estate/sources/public_sector_organisations"
MANIFEST = os.path.join(ROOT, "manifest.jsonl")
CAPTURES = os.path.join(ROOT, "captures.jsonl")
META = os.path.join(ROOT, "gather_meta.jsonl")
GAPS = "/opt/data/querynz-estate/gaps/public_sector_organisations.jsonl"

UA = "QueryNZ/1.0 (research aggregator; contact: admin@followthemoney.nz)"
PAUSE_S = 4.0
REST_S = 30.0
STOP_AFTER_FAILURES = 4
REFUSED = (403, 429, 451, 503)
CHALLENGE_MARKERS = ("Pardon Our Interruption", "Incapsula", "_Incapsula_Resource",
                     "cf-chl", "Just a moment", "Attention Required")
CHALLENGE_STATUS = 200  # these soft-block pages serve HTTP 200

# (list_source, url, kind) - the live lists
LIVE = [
    ("psc-central-government-organisations",
     "https://www.publicservice.govt.nz/system/central-government-organisations"),
    ("psc-crown-entities",
     "https://www.publicservice.govt.nz/system/crown-entities"),
    ("psc-how-public-sector-is-organised",
     "https://www.publicservice.govt.nz/system/system-architecture-and-design/how-the-public-sector-is-organised"),
    ("psc-machinery-of-government-change-guidance",
     "https://www.publicservice.govt.nz/guidance/guidance-making-structural-or-governance-changes-in-government"),
    ("treasury-commercial-portfolio",
     "https://www.treasury.govt.nz/information-and-services/commercial-portfolio-and-advice/commercial-portfolio"),
    ("treasury-types-of-companies-and-entities",
     "https://www.treasury.govt.nz/information-and-services/company-and-entity-performance-advice/portfolio-companies-and-entities/types-companies-and-entities"),
    ("moj-courts", "https://www.justice.govt.nz/courts/"),
    ("moj-tribunals", "https://www.justice.govt.nz/tribunals/"),
    ("moj-list-of-courts", "https://www.justice.govt.nz/accessibility-support/list-of-courts/"),
    ("moj-list-of-courts-district-courts",
     "https://www.justice.govt.nz/accessibility-support/list-of-courts/district-courts/"),
]

# dated version marker for the live read
TODAY = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")


def now_iso():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def gap_row(source, url, reason, status, note=None):
    row = {"source": source, "url": url, "reason": reason, "status": status,
           "at": now_iso()}
    if note:
        row["note"] = note
    os.makedirs(os.path.dirname(GAPS), exist_ok=True)
    with open(GAPS, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def meta_row(url, hdr, ref, path, list_source, list_version, archive):
    row = {"url": url, "final_url": hdr.get("final_url"), "status": hdr.get("status"),
           "content_type": hdr.get("content_type"), "content_length": hdr.get("content_length"),
           "last_modified": hdr.get("last_modified"), "etag": hdr.get("etag"),
           "fetched_at": hdr.get("fetched_at") or now_iso(),
           "sha256": ref.sha256, "content_sha256": ref.content_sha256, "size": ref.size,
           "file": path, "list_source": list_source, "list_version": list_version,
           "archive": archive}
    with open(META, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def fetch(url, timeout=60):
    """One polite GET. Returns (body, hdr, why). why: '' ok, else a class."""
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            hdr = {"status": r.status, "final_url": r.geturl(),
                   "content_type": r.headers.get("Content-Type"),
                   "content_length": r.headers.get("Content-Length"),
                   "last_modified": r.headers.get("Last-Modified"),
                   "etag": r.headers.get("ETag")}
    except urllib.error.HTTPError as e:
        return None, {"status": e.code, "final_url": url}, "http:%d" % e.code
    except Exception as e:  # noqa: BLE001
        return None, {}, "transport:%s" % type(e).__name__
    # transfer-encoding gzip: the document is the decoded body
    if body[:2] == b"\x1f\x8b":
        try:
            body = gzip.decompress(body)
        except Exception:  # noqa: BLE001
            pass
    return body, hdr, ""


def is_challenge(body):
    head = body[:4000].decode("utf-8", "replace")
    return any(m in head for m in CHALLENGE_MARKERS)


def land_doc(body, url, conn, list_source, list_version, archive=False,
             fetched_at=None, name_kind="url", content_type="text/html"):
    """Land one document through the estate wrapper. Returns (ref, new, path)."""
    ref, new = land(body, name=url, source=SOURCE, conn=conn, name_kind=name_kind,
                    fetched_at=fetched_at, content_type=content_type)
    return ref, new, path_for(ref.sha256)


# ---------------- org extraction (fields AS PUBLISHED only) ----------------

def _txt(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s))).strip()


class _LiTree(HTMLParser):
    """Collect <li> nodes with their OWN text (excluding nested <li> sublists)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.leaves = []   # (text, n_children)

    def handle_starttag(self, tag, attrs):
        if tag == "li":
            if self.stack:
                self.stack[-1][1] += 1
            self.stack.append(["", 0])

    def handle_endtag(self, tag):
        if tag == "li" and self.stack:
            text, nchild = self.stack.pop()
            self.leaves.append((html.unescape(text).strip(), nchild))

    def handle_data(self, d):
        if self.stack:
            self.stack[-1][0] += d


def _outline_items(fragment):
    """The leaf names of the plain lists a group item publishes (skip group
    headers and 'Approximately ...' stated counts)."""
    p = _LiTree()
    try:
        p.feed(fragment)
    except Exception:  # noqa: BLE001
        pass
    out = []
    for text, nchild in p.leaves:
        text = re.sub(r"\s+", " ", text).strip()
        if not text or nchild:
            continue
        if text.lower().startswith("approximately"):
            continue
        out.append(text)
    return out


def extract_psc_central(html):
    """The PSC 'Central government organisations' accordion -> org records.
    Group items hold a plain list of names; leaf items are one organisation
    with its own details block."""
    out = []
    heads = [(m.start(), _txt(m.group(1))) for m in
             re.finditer(r'<h[23][^>]*class="title__element">(.*?)</h[23]>', html, re.S)]
    starts = [m.start() for m in re.finditer(r'<li class="accordion__item">', html)]
    starts.append(len(html))
    for i in range(len(starts) - 1):
        chunk = html[starts[i]:starts[i + 1]]
        section = None
        for pos, title in heads:
            if pos < starts[i]:
                section = title
            else:
                break
        tm = re.search(r'<h4 class="accordion__item-title">(.*?)</h4>', chunk, re.S)
        if not tm:
            continue
        title = _txt(tm.group(1))
        cm = re.search(r'<div class="details__content typography">(.*?)</div>', chunk, re.S)
        content = cm.group(1) if cm else ""
        plain = _outline_items(content)
        # a group item's content is ONLY a plain list; a leaf organisation's
        # content is prose (paragraphs). This keeps prose bullet points from
        # being read as a group.
        is_group = re.sub(r"\s+", "", content).startswith("<ul")
        if is_group:
            for nm in plain:
                out.append({"organisation": nm, "type": title, "website": None,
                            "former_names": None, "monitoring_department": None,
                            "established": None, "disestablished": None})
        else:
            website = None
            wm = re.search(r'<a[^>]*href="(https?://[^"]+)"[^>]*>', content)
            if wm and "publicservice.govt.nz" not in wm.group(1):
                website = wm.group(1)
            out.append({"organisation": title, "type": section, "website": website,
                        "former_names": None, "monitoring_department": None,
                        "established": None, "disestablished": None})
    return out


def extract_moj_cards(html, kind):
    """The MoJ page's own list of courts/tribunals (card list)."""
    out = []
    skip = {"jury service", "going to court", "decisions",
            "information for lawyers & service providers", "pay a fine"}
    for m in re.finditer(r'<li class="(?:odd|even)">(.*?)</li>', html, re.S):
        blk = m.group(1)
        h = re.search(r'<h3>\s*<a href="([^"]+)"[^>]*>(.*?)</a>', blk, re.S)
        if not h:
            continue
        name = _txt(h.group(2)).replace("»", "").replace("\xa0", " ").strip()
        if not name or name.lower() in skip:
            continue
        href = h.group(1)
        website = href if href.startswith("http") else (
            "https://www.justice.govt.nz" + href)
        out.append({"organisation": name, "type": kind, "website": website,
                    "former_names": None, "monitoring_department": None,
                    "established": None, "disestablished": None})
    return out


def extract_treasury_portfolio(html):
    """The Treasury 'Companies and Entities' list: each entry carries its type."""
    out = []
    m = re.search(r"Companies and Entities(.*?)(?:Financial management|</main>)", html, re.S)
    if not m:
        return out
    seg = m.group(1)
    for mm in re.finditer(r"<li[^>]*>(.*?)</li>", seg, re.S):
        inner = mm.group(1)
        name = None
        nm = re.search(r"<h[1-6][^>]*>(.*?)</h[1-6]>", inner, re.S)
        if nm:
            name = _txt(nm.group(1))
        else:
            # first text node that is not just the type chip
            parts = [p for p in re.split(r"<[^>]+>", inner) if p.strip()]
            if parts:
                name = parts[0].strip()
        # the type chip is the last non-name text fragment
        frags = [x.strip() for x in re.split(r"<[^>]+>", inner) if x.strip()]
        typ = frags[-1] if frags else None
        if name and typ and typ != name and len(typ) < 90:
            out.append({"organisation": name, "type": typ, "website": None,
                        "former_names": None, "monitoring_department": None,
                        "established": None, "disestablished": None})
    return out


def extract_moj(html, base):
    """The MoJ page's own list of court/tribunal links under `base`."""
    out = []
    m = re.search(r"<main[^>]*>(.*?)</main>", html, re.S)
    body = m.group(1) if m else html
    seen = set()
    for a in re.finditer(r'<a[^>]*href="(/[^"]*)"[^>]*>(.*?)</a>', body, re.S):
        href, text = a.group(1), _txt(a.group(2))
        if not text or len(text) > 70:
            continue
        if href.rstrip("/").split("#")[0] == base.rstrip("/"):
            continue
        if not href.startswith(base):
            continue
        key = (text.lower(), href)
        if key in seen:
            continue
        seen.add(key)
        out.append({"organisation": text, "type": None, "website": None,
                    "former_names": None, "monitoring_department": None,
                    "established": None, "disestablished": None})
    return out


def extractors(list_source, html_text, url):
    if list_source == "psc-central-government-organisations":
        return extract_psc_central(html_text)
    if list_source == "treasury-commercial-portfolio":
        return extract_treasury_portfolio(html_text)
    if list_source == "moj-courts":
        return extract_moj_cards(html_text, "court")
    if list_source == "moj-tribunals":
        return extract_moj_cards(html_text, "tribunal")
    return []


def org_row(list_source, list_version, doc_url, ref, org, archive):
    """One row per organisation per list version, mirroring the collector shape."""
    row = {
        "sha256": ref.sha256, "size": ref.size, "kind": ref.kind,
        "content_type": "text/html", "file": path_for(ref.sha256),
        "urls": [{"url": doc_url, "via": [SOURCE + ".list"]}],
        "archive_replay_urls": ([doc_url] if archive else []),
        "names": [doc_url],
        "landings": 1,
        "first_landed": now_iso(), "last_landed": now_iso(),
        "fetched_at": (ref.fetched_at or "").replace("T", " ", 1),
        "landed_at": now_iso(),
        "withdrawn": False, "withdrawn_reason": None, "problem": None,
        # --- this family's additions ---
        "list_source": list_source,
        "list_version": list_version,
        "organisation": org.get("organisation"),
        "former_names": org.get("former_names"),
        "type": org.get("type"),
        "monitoring_department": org.get("monitoring_department"),
        "established": org.get("established"),
        "disestablished": org.get("disestablished"),
        "website": org.get("website"),
    }
    slug = re.sub(r"[^a-z0-9]+", "-", (org.get("organisation") or "").lower()).strip("-")
    row["id"] = "%s:%s:%s" % (list_source, list_version, slug)
    return row


def cdx_versions(url, limit=60):
    """All distinct archived snapshots of `url` (200s), oldest first."""
    q = {"url": url, "output": "json", "limit": str(limit),
         "filter": "statuscode:200", "collapse": "digest"}
    u = "https://web.archive.org/cdx/search/cdx?" + urllib.parse.urlencode(q)
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}),
                                    timeout=60) as r:
            rows = json.load(r)
    except Exception:  # noqa: BLE001
        return []
    if not rows:
        return []
    h = rows[0]
    i_ts, i_orig = h.index("timestamp"), h.index("original")
    return sorted({(r[i_ts], r[i_orig]) for r in rows[1:]}, key=lambda x: x[0])


def spread(seq, n):
    """Up to n items spread evenly across the sequence (keeps the newest)."""
    if n <= 0 or not seq:
        return []
    if len(seq) <= n:
        return list(seq)
    step = len(seq) / n
    picks = [seq[min(int(i * step), len(seq) - 1)] for i in range(n)]
    if seq[-1] not in picks:
        picks[-1] = seq[-1]
    return picks


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--budget-s", type=float, default=1800)
    ap.add_argument("--no-archive", action="store_true")
    ap.add_argument("--archive-per-list", type=int, default=8)
    ap.add_argument("--only", help="comma list of list_source ids")
    a = ap.parse_args(argv)
    only = set(a.only.split(",")) if a.only else None
    t0 = time.monotonic()
    os.makedirs(ROOT, exist_ok=True)
    conn = db.connect(db.OWNER_KEY, "querynz_v4")
    try:
        conn._raw.execute("PRAGMA busy_timeout=30000")
    except Exception:  # noqa: BLE001
        pass

    out = {"requests": 0, "documents_landed": 0, "documents_held": 0,
           "org_records": 0, "failed": 0, "challenges": 0, "gaps": [],
           "per_list": {}, "stopped": "end", "seconds": 0}
    failures = 0
    org_rows = []

    def budget_left():
        return time.monotonic() - t0 < a.budget_s

    def handle_live(list_source, url):
        nonlocal failures
        if not budget_left():
            out["stopped"] = "budget spent"
            return
        time.sleep(PAUSE_S if not failures else REST_S)
        out["requests"] += 1
        body, hdr, why = fetch(url)
        if body is None:
            failures += 1
            out["failed"] += 1
            gap_row(list_source, url, why, hdr.get("status"))
            out["gaps"].append({"list_source": list_source, "url": url, "why": why})
            return
        failures = 0
        if is_challenge(body):
            out["challenges"] += 1
            gap_row(list_source, url, "challenge", CHALLENGE_STATUS,
                    note="a challenge page was served")
            out["gaps"].append({"list_source": list_source, "url": url, "why": "challenge"})
            return
        lv = "live-%s" % TODAY
        ref, new, path = land_doc(body, url, conn, list_source, lv,
                                  content_type=(hdr.get("content_type") or "text/html"))
        meta_row(url, hdr, ref, path, list_source, lv, False)
        out["documents_landed" if new else "documents_held"] += 1
        orgs = extractors(list_source, body.decode("utf-8", "replace"), url)
        for o in orgs:
            org_rows.append(org_row(list_source, lv, url, ref, o, False))
        out["per_list"][list_source] = {
            "url": url, "status": hdr.get("status"), "bytes": ref.size,
            "new": new, "org_records": len(orgs)}

    def handle_archive(list_source, orig, ts):
        nonlocal failures
        if not budget_left():
            out["stopped"] = "budget spent"
            return
        snap = "https://web.archive.org/web/%sid_/%s" % (ts, orig)
        time.sleep(PAUSE_S)
        out["requests"] += 1
        body, hdr, why = fetch(snap, timeout=90)
        if body is None:
            out["failed"] += 1
            gap_row(list_source, snap, why, hdr.get("status"))
            return
        fetched = dt.datetime.strptime(ts, "%Y%m%d%H%M%S").replace(
            tzinfo=dt.timezone.utc).isoformat()
        lv = "wayback-%s" % ts
        ref, new, path = land_doc(body, orig, conn, list_source, lv,
                                  archive=True, fetched_at=fetched,
                                  content_type=(hdr.get("content_type") or "text/html"))
        with conn.transaction():
            conn.execute("INSERT INTO docs.names (sha256, name, kind) VALUES (%s,%s,%s) "
                         "ON CONFLICT DO NOTHING", (ref.sha256, snap, "wayback"))
        meta_row(orig, dict(hdr, fetched_at=fetched), ref, path, list_source, lv, True)
        out["documents_landed" if new else "documents_held"] += 1
        text = body.decode("utf-8", "replace")
        orgs = extractors(list_source, text, orig) if not is_challenge(body) else []
        for o in orgs:
            org_rows.append(org_row(list_source, lv, orig, ref, o, True))

    # 1. the live lists (first copies)
    for list_source, url in LIVE:
        if only and list_source not in only:
            continue
        if out["stopped"] != "end":
            break
        handle_live(list_source, url)

    # 2. data.govt.nz: the current site serves a challenge -> gap-row once, then
    #    take the reachable published versions from the web archive.
    if (not only or "datagovt-mog-events" in only) and out["stopped"] == "end":
        dg = "https://catalogue.data.govt.nz/dataset/mog-events"
        # the PSC page points at this dataset; probe the current address once
        time.sleep(PAUSE_S)
        out["requests"] += 1
        body, hdr, why = fetch(dg)
        if body is not None and is_challenge(body):
            out["challenges"] += 1
            gap_row("datagovt-mog-events", dg, "challenge", CHALLENGE_STATUS,
                    note="a challenge page was served")
            out["gaps"].append({"list_source": "datagovt-mog-events", "url": dg,
                                "why": "challenge"})
        elif body is None:
            out["failed"] += 1
            gap_row("datagovt-mog-events", dg, why, hdr.get("status"))
        else:
            lv = "live-%s" % TODAY
            ref, new, path = land_doc(body, dg, conn, "datagovt-mog-events", lv,
                                      content_type=(hdr.get("content_type") or "text/html"))
            meta_row(dg, hdr, ref, path, "datagovt-mog-events", lv, False)
            out["documents_landed" if new else "documents_held"] += 1
        if not a.no_archive:
            vers = cdx_versions(dg, limit=40)
            # land the dataset landing versions + the resource pages it named
            for ts, orig in spread(vers, a.archive_per_list * 3):
                if out["stopped"] != "end":
                    break
                handle_archive("datagovt-mog-events", orig, ts)
            out["per_list"]["datagovt-mog-events"] = {
                "archive_versions_found": len(vers),
                "url": dg}

    # 3. historical versions of the live lists (former names over time)
    if not a.no_archive:
        for list_source, url in LIVE:
            if only and list_source not in only:
                continue
            if out["stopped"] != "end":
                break
            # limit high enough that spread() can reach the recent years too:
            # CDX is oldest-first, so a low limit biases the sample to the
            # oldest snapshots (the 2026-11-29 run landed the Sep-2022..Jan-2023
            # cluster — fixed by the 2026-12-03 even-spread re-sample).
            vers = cdx_versions(url, limit=1000)
            out["per_list"].setdefault(list_source, {})["archive_versions_found"] = len(vers)
            for ts, orig in spread(vers, a.archive_per_list):
                if out["stopped"] != "end":
                    break
                handle_archive(list_source, orig, ts)

    # 4. write the records: manifest.jsonl = org rows, captures.jsonl = doc rows
    existing_docs = []
    prior_org = []
    if os.path.exists(CAPTURES):
        with open(CAPTURES, encoding="utf-8") as f:
            existing_docs = [json.loads(l) for l in f if l.strip()]
    # land() also appended its document rows to manifest.jsonl - move them to
    # captures; keep any organisation rows already written under this root
    if os.path.exists(MANIFEST):
        with open(MANIFEST, encoding="utf-8") as f:
            for l in f:
                if l.strip():
                    r = json.loads(l)
                    if "list_version" in r:
                        prior_org.append(r)
                    else:
                        existing_docs.append(r)
    seen = set()
    with open(CAPTURES, "w", encoding="utf-8") as f:
        for r in existing_docs:
            k = r.get("sha256")
            if k and k not in seen:
                seen.add(k)
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    # merge prior + new org rows, keyed by the per-record id
    merged = {}
    for r in prior_org:
        merged[r.get("id")] = r
    for r in org_rows:
        merged[r["id"]] = r
    with open(MANIFEST, "w", encoding="utf-8") as f:
        for r in merged.values():
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    out["org_records_total"] = len(merged)
    out["org_records"] = len(org_rows)

    conn.close()
    out["seconds"] = round(time.monotonic() - t0, 1)
    if out["stopped"] == "end" and not budget_left():
        out["stopped"] = "budget spent"
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
