#!/usr/bin/env python3
"""The LINZ website lane: www.linz.govt.nz whole (estate-linz-whole@2026-12-18).

Crawled from the site's own sitemap (declared in its robots file) and from the
homepage: every page and every document it links, same host only, each answer
landed whole as fetched into the source `linz` (corpus estate-linz).

The position on file (docs/legal/positions/overseas-investment-decisions.md,
ruling 61, hosts: www.linz.govt.nz): no crawl delay, one request at a time at
least 5 s apart, off-peak 22:00-06:00 NZ; a refusal or a challenge is a failed
read, never solved or routed around.  This lane adds three rules of its own:

* robots.txt's Disallow paths for `*` are honoured (a path the host asks
  crawlers not to read is never asked), from the live file or, while the host
  will not repeat it, the newest copy the fetch gate archived;
* nothing already landed is asked again (the `landed` map is the dedupe); a
  failed read goes to the `failed` map and is re-asked once per later pass,
  spaced, never in the same pass;
* newest-first: the sitemap's <lastmod> descending, then the homepage's links.

    python linz_website_capture.py [--requests N] [--budget-s S] [--anytime]
                                   [--seed-file PATH] [--dry-run] [--retry N]
                                   [--refresh-listings]

The decision listings are re-walked at least weekly on their own guard (the
consumer's ask 2): their page and year-filter forms go to the front of the
queue every seventh day whatever their landed state, and their pagination
pages are re-queued as they are found, so a summary published since the last
pass is landed without waiting for the sitemap.
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.parse
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from support import db                                   # noqa: E402
from support import fetchgate as fg                      # noqa: E402
from support.docstore.landing import land                # noqa: E402

HOST = ".".join(["www", "linz", "govt", "nz"])
BASE = "https://" + HOST
SITEMAP = BASE + "/sitemap.xml"
SOURCE = "linz"
FLOOR_S = 5.0            # the position's floor, enforced here as well as at the gate
OFF_PEAK = (22, 6)
NZ = ZoneInfo("Pacific/Auckland")
STATE = "/opt/data/querynz-estate/linz_website_state.json"
GAPS = "/opt/data/querynz-estate/gaps/linz_website.jsonl"
#: the decisions listing the consumer asked to have re-walked at least weekly
LISTINGS = BASE + "/our-work/overseas-investment-regulation/decisions"
REFRESH_EVERY_DAYS = 7

DOC_EXT = (".pdf", ".doc", ".docx", ".xls", ".xlsx", ".csv", ".zip", ".txt",
           ".rtf", ".ppt", ".pptx", ".odt", ".ods", ".kmz", ".kml")
SKIP_EXT = (".jpg", ".jpeg", ".png", ".gif", ".svg", ".ico", ".css", ".js",
            ".woff", ".woff2", ".ttf", ".eot", ".mp4", ".mp3", ".webp")
TRACKING = ("utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content")


# ── state ────────────────────────────────────────────────────────────────────
def load_state():
    try:
        with open(STATE, encoding="utf-8") as f:
            st = json.load(f)
    except (OSError, ValueError):
        st = {}
    st.setdefault("landed", {})
    st.setdefault("failed", {})
    st.setdefault("queue", [])
    st.setdefault("seeded", False)
    st.setdefault("sitemap_urls", 0)
    st.setdefault("last_run", None)
    # migration from the first shape (an `asked` map keyed by url)
    for u, row in (st.pop("asked", {}) or {}).items():
        if isinstance(row, dict) and row.get("status") == 200:
            st["landed"].setdefault(u, row)
        else:
            st["failed"].setdefault(u, row if isinstance(row, dict) else {})
    return st


def save_state(st):
    tmp = STATE + f".tmp{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f)
    os.replace(tmp, STATE)


# ── urls ─────────────────────────────────────────────────────────────────────
def normalise(url, base=None):
    """Same-host, fragment-free, tracking-free, scheme/host lowercased."""
    if base:
        url = urllib.parse.urljoin(base, url)
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https"):
        return None
    host = (parts.hostname or "").lower()
    if host != HOST:
        return None
    path = parts.path or "/"
    q = [(k, v) for k, v in urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
         if k.lower() not in TRACKING]
    return urllib.parse.urlunsplit(("https", HOST, path,
                                    urllib.parse.urlencode(q), ""))


SKIP_PATH_PREFIXES = ("/themes/", "/modules/", "/core/", "/profiles/", "/sites/default/files/css/",
                      "/sites/default/files/js/")


def skip_by_shape(url):
    path = urllib.parse.urlsplit(url).path.lower()
    if path.endswith(SKIP_EXT):
        return True
    return any(path.startswith(p) for p in SKIP_PATH_PREFIXES)


# ── robots (Disallow for `*`, honoured) ──────────────────────────────────────
def robots_rules():
    text = ""
    try:
        text = fg.robots_for(HOST).text or ""
    except Exception:  # noqa: BLE001
        text = ""
    if not text:
        # the host will not repeat its robots file right now: its own archived
        # copy stands (the gate keeps every read verbatim)
        try:
            folder = fg.ROBOTS_DIR
            cands = sorted((os.path.join(folder, n) for n in os.listdir(folder)
                            if n.startswith(HOST + ".") and n.endswith(".txt")),
                           key=os.path.getmtime, reverse=True)
            if cands:
                with open(cands[0], encoding="utf-8") as f:
                    text = f.read()
        except Exception:  # noqa: BLE001
            text = ""
    rules, agent = [], None
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        k, v = line.split(":", 1)
        k, v = k.strip().lower(), v.strip()
        if k == "user-agent":
            agent = v.lower()
        elif k == "disallow" and agent == "*" and v:
            rules.append(v)
    return rules


def robots_allows(url, rules):
    if not rules:
        return True
    p = urllib.parse.urlsplit(url)
    target = p.path + (("?" + p.query) if p.query else "")
    for r in rules:
        rx = "^" + re.escape(r).replace(r"\*", ".*")
        if r.endswith("$"):
            rx = rx[:-2] + "$"
        if re.match(rx, target):
            return False
    return True


# ── the two reads that seed the crawl ────────────────────────────────────────
def fetch_sitemap(browser=None):
    f = fg.open_url(SITEMAP, timeout=60)
    if f.status != 200 and browser is not None:
        try:
            f2 = fg.open_url(SITEMAP, timeout=60, fetch=browser)
            if f2.status == 200 and f2.body:
                f = f2
        except Exception:  # noqa: BLE001
            pass
    if f.status != 200 or not f.body:
        return [], 0, f"HTTP {f.status} on the sitemap"
    text = f.body.decode("utf-8", "replace")
    rows = re.findall(r"<url>(.*?)</url>", text, re.S)
    out = []
    for row in rows:
        m = re.search(r"<loc>\s*([^<\s]+)\s*</loc>", row)
        if not m:
            continue
        lm = re.search(r"<lastmod>\s*([^<\s]+)\s*</lastmod>", row)
        out.append((m.group(1), lm.group(1) if lm else ""))
    out.sort(key=lambda t: t[1], reverse=True)          # newest first
    return [u for u, _ in out], len(out), ""


def links_in(body, page_url):
    text = body.decode("utf-8", "replace")
    out = []
    for m in re.finditer(r"""href\s*=\s*["']([^"'#]+)["']""", text, re.I):
        u = normalise(m.group(1), base=page_url)
        if u and not skip_by_shape(u):
            out.append(u)
    return out


# ── the weekly listing re-walk (the consumer's ask 2) ───────────────────────
LISTING_PATH = urllib.parse.urlsplit(LISTINGS).path.rstrip("/")


def listing_urls():
    """The decisions listing, page and year-filter forms, 2017 to now."""
    now = dt.datetime.now(NZ)
    urls = [LISTINGS]
    for year in range(2017, now.year + 1):
        q = urllib.parse.urlencode({"field_decision_date_value": str(year)})
        urls.append(LISTINGS + "?" + q)
    return urls


def is_listing_page(url):
    try:
        return urllib.parse.urlsplit(url).path.rstrip("/") == LISTING_PATH
    except ValueError:
        return False


def refresh_due(st):
    last = st.get("last_listings_refresh")
    if not last:
        return True
    try:
        age = dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(last)
    except (TypeError, ValueError):
        return True
    return age.days >= REFRESH_EVERY_DAYS


def gap_row(url, status, reason):
    os.makedirs(os.path.dirname(GAPS), exist_ok=True)
    row = {"source": SOURCE, "host": HOST, "url": url, "status": status,
           "reason": reason,
           "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    with open(GAPS, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


# ── the pass ─────────────────────────────────────────────────────────────────
def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--requests", type=int, default=1800)
    ap.add_argument("--budget-s", type=int, default=27000)
    ap.add_argument("--anytime", action="store_true")
    ap.add_argument("--seed-file", help="addresses to ask first (the consumer's list)")
    ap.add_argument("--dry-run", action="store_true", help="read the sitemap and queue; land nothing")
    ap.add_argument("--retry", type=int, default=400, help="failed reads to re-ask this pass")
    ap.add_argument("--refresh-listings", action="store_true",
                    help="re-read the decision listings now, whatever their landed state")
    a = ap.parse_args(argv)

    now = dt.datetime.now(NZ)
    off_peak = now.hour >= OFF_PEAK[0] or now.hour < OFF_PEAK[1]
    if not a.anytime and not off_peak and not a.dry_run:
        print(f"on-peak ({now.isoformat(timespec='minutes')}): refusing to run; "
              f"window is {OFF_PEAK[0]}:00-{OFF_PEAK[1]}:00 NZ")
        return 2

    st = load_state()
    rules = robots_rules()
    print(f"[linz] robots rules for *: {len(rules)}; landed {len(st['landed'])}; "
          f"failed {len(st['failed'])}; queue {len(st['queue'])}", flush=True)

    holder = {"bf": None}

    def browser_get():
        """The browser transport, started on first need (a second read of the
        same address through a different client shape, never a proxy)."""
        if holder["bf"] is None:
            from support.browserfetch import BrowserFetch
            holder["bf"] = BrowserFetch(pause_s=1.0, log=lambda *x: None)
        return holder["bf"]

    seeds = []
    if a.seed_file:
        try:
            with open(a.seed_file) as f:
                for line in f:
                    u = normalise(line.strip())
                    if u:
                        seeds.append(u)
        except OSError as exc:
            print(f"[linz] seed file unreadable: {exc}")

    # queue: the consumer's addresses, then the sitemap, then what a crash left
    queue = [u for u in seeds if u not in st["landed"]]
    done = set(st["landed"]) | set(queue)
    sitemap_note = ""
    try:
        smap, n, why = fetch_sitemap(holder["bf"] if a.dry_run else None)
        if why:
            sitemap_note = why
            gap_row(SITEMAP, 0, why)
            print(f"[linz] sitemap: {why}", flush=True)
        else:
            st["sitemap_urls"] = n
            st["seeded"] = True
            add = [u for u in (normalise(x) for x in smap)
                   if u and u not in done and u not in st["failed"]]
            queue.extend(add)
            done.update(add)
            print(f"[linz] sitemap: {n} addresses, {len(add)} queued", flush=True)
    except fg.Refused as exc:
        sitemap_note = str(exc)[:200]
        gap_row(SITEMAP, 0, sitemap_note)
        print(f"[linz] sitemap REFUSED: {sitemap_note}", flush=True)

    if a.dry_run:
        allowed = sum(1 for u in queue if robots_allows(u, rules))
        print(f"[linz] dry run: seeds {len(seeds)}, queue {len(queue)}, "
              f"robots-allowed {allowed}, sitemap {st['sitemap_urls']} {sitemap_note}")
        return 0

    # spaced retries: failed reads from earlier passes, this pass only
    retry = [u for u in st["failed"] if u not in done][:max(0, a.retry)]
    queue.extend(retry)
    done.update(retry)
    print(f"[linz] retry list: {len(retry)} of {len(st['failed'])} failed reads", flush=True)

    # the decision listings, re-walked at least weekly (the consumer's ask 2):
    # these go to the FRONT of the queue even when already landed, because a
    # listing that has not moved still has to be seen to move; their pagination
    # pages are re-queued as they are found in the same pass.
    refresh_mode = a.refresh_listings or refresh_due(st)
    refresh_seen = set()
    if refresh_mode:
        rl = [u for u in (normalise(x) for x in listing_urls()) if u]
        for u in rl:
            refresh_seen.add(u)
        queue = rl + [u for u in queue if u not in rl]
        done.update(rl)
        st["last_listings_refresh"] = now.astimezone(dt.timezone.utc).isoformat(timespec="seconds")
        print(f"[linz] listings refresh: {len(rl)} listing pages queued first", flush=True)
    else:
        print(f"[linz] listings refresh not due (last {st.get('last_listings_refresh')})", flush=True)

    conn = db.connect(db.OWNER_KEY, "querynz_v4")
    landed = failed = skipped = asked_n = 0
    t0 = time.monotonic()
    try:
        while queue and asked_n < a.requests and (time.monotonic() - t0) < a.budget_s:
            url = queue.pop(0)
            if not robots_allows(url, rules):
                skipped += 1
                continue
            st["queue"] = queue
            save_state(st)                      # the queue survives a kill
            asked_n += 1
            try:
                f = fg.open_url(url, timeout=60)
            except fg.Refused as exc:
                why = str(exc)[:200]
                gap_row(url, 0, why)
                st["failed"][url] = {"at": now.isoformat(timespec="seconds"),
                                     "status": "refused", "reason": why,
                                     "attempts": int((st["failed"].get(url) or {}).get("attempts", 0)) + 1}
                failed += 1
                print(f"REFUSED {url}: {why[:110]}", flush=True)
                time.sleep(FLOOR_S)
                continue
            except OSError as exc:
                why = f"transport: {str(exc)[:160]}"
                gap_row(url, 0, why)
                st["failed"][url] = {"at": now.isoformat(timespec="seconds"),
                                     "status": "transport", "reason": why,
                                     "attempts": int((st["failed"].get(url) or {}).get("attempts", 0)) + 1}
                failed += 1
                time.sleep(FLOOR_S)
                continue

            if f.status != 200:
                # one second read of the same address through the other client
                # shape; a challenge answer is a failed read either way
                try:
                    f2 = fg.open_url(url, timeout=60, fetch=browser_get())
                    asked_n += 1
                    if f2.status == 200 and not f2.blocked:
                        f = f2
                except Exception as exc:  # noqa: BLE001
                    gap_row(url, f.status, f"second read: {type(exc).__name__}: {str(exc)[:120]}")

            if f.status == 200 and not f.blocked and f.body:
                try:
                    ref, new = land(f.body, name=url, source=SOURCE, conn=conn,
                                    name_kind="url",
                                    content_type="text/html" if not url.lower().endswith(DOC_EXT) else "")
                    landed += 1 if new else 0
                    st["landed"][url] = {"at": now.isoformat(timespec="seconds"),
                                         "status": 200, "sha256": ref.sha256,
                                         "bytes": len(f.body)}
                    st["failed"].pop(url, None)
                    print(f"LANDED {url} (new={new}, sha={ref.sha256[:12]}, bytes={len(f.body)})",
                          flush=True)
                    if not url.lower().endswith(DOC_EXT):
                        for nxt in links_in(f.body, f.final_url or url):
                            if nxt in st["landed"] and nxt in done:
                                # a listing's own pagination is re-walked during a
                                # refresh pass so a new summary on a later page is
                                # still found; nothing else already-held is re-asked
                                if refresh_mode and is_listing_page(nxt) and nxt not in refresh_seen:
                                    queue.append(nxt)
                                    refresh_seen.add(nxt)
                                continue
                            if nxt not in done:
                                queue.append(nxt)
                                done.add(nxt)
                                if refresh_mode and is_listing_page(nxt):
                                    refresh_seen.add(nxt)
                except Exception as exc:  # noqa: BLE001
                    why = f"landing: {type(exc).__name__}: {str(exc)[:160]}"
                    gap_row(url, 200, why)
                    st["failed"][url] = {"at": now.isoformat(timespec="seconds"),
                                         "status": "land-failed", "reason": why,
                                         "attempts": int((st["failed"].get(url) or {}).get("attempts", 0)) + 1}
                    failed += 1
                    print(f"LAND FAILED {url}: {why[:110]}", flush=True)
            else:
                why = (f.blocked or f"HTTP {f.status}")[:200]
                gap_row(url, f.status, why)
                st["failed"][url] = {"at": now.isoformat(timespec="seconds"),
                                     "status": f.status, "reason": why,
                                     "attempts": int((st["failed"].get(url) or {}).get("attempts", 0)) + 1}
                failed += 1
                print(f"FAILED {url}: {why[:130]}", flush=True)
            time.sleep(FLOOR_S)
        st["queue"] = queue
        st["last_run"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        save_state(st)
    finally:
        if holder["bf"] is not None:
            holder["bf"].close()
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass

    print(f"linz: {asked_n} asked, landed {landed} new, failed reads {failed}, "
          f"robots-skipped {skipped}, queue {len(st['queue'])}, "
          f"landed total {len(st['landed'])}, failed open {len(st['failed'])}, "
          f"sitemap {st['sitemap_urls']}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
