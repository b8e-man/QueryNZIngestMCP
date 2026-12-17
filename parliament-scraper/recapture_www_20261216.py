#!/usr/bin/env python3
"""One-off: recapture 87 azure-host paths at www.parliament.nz.

Estate ask estate-hansard-index-host@2026-12-16 (in-b820083aed08b9a5): 87
parliament-pb-sitemap records (corpus id 'parliament-hansard-index' on the
consumer side) carry a url on the legacy Azure host; the consumer's reader
sets aside non-parliament.nz addresses. For each path: verify the page
exists at https://www.parliament.nz<path> (chromium — www HTML sits behind
Radware; plain urllib gets the challenge page), then append a
www-addressed row to data/pb_index.jsonl:
  - path not in pb_index  -> new row (new seq, new arrival)
  - path already has a www row -> `_correction: 1` row carrying the
    recapture provenance (enrichment; updated_at moves)
Pages that do not exist at www get no row; they are reported as missing.

Radware pacing (repo discipline): <=5 pages per chromium session, ~20s
between pages, ~7min between sessions, HARD STOP on any challenge (the
rate limit resets slowly — do not push through). Skips sessions while the
hourly scrape_pb tick holds a chromium. All progress checkpoints to
state/recapture_www_state.json after every page; safe to re-run.

Output: progress line per session on stdout; final summary block.
"""
import fcntl
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

BASE = Path("/opt/data/parliament-scraper")
STATE_F = BASE / "state" / "recapture_www_state.json"
LOCK_F = BASE / "state" / "recapture_www.lock"
PB_INDEX = BASE / "data" / "pb_index.jsonl"
RAW_DIR = BASE / "raw" / "www_recapture"
SIDE = Path("/opt/data/qnz-mcp/state/parliament-pb-sitemap.jsonl")
WWW = "https://www.parliament.nz"
PROBE_PATH = "/en/pb/definitely-not-a-real-page-recapture-probe-000/"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
PAGES_PER_SESSION = 5
PAGE_GAP = 20          # s between pages inside a session
SESSION_GAP = 420      # s between sessions
MAX_TRIES_PER_PAGE = 2  # one automatic retry pass for transient errors


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_state():
    if STATE_F.exists():
        return json.loads(STATE_F.read_text())
    return {"pages": {}, "probe": None}


def save_state(st):
    tmp = str(STATE_F) + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f, indent=1)
    os.replace(tmp, STATE_F)


def target_paths():
    """The 87 azure-host paths from the served corpus sidecar."""
    paths = []
    for line in SIDE.read_text().splitlines():
        if "azurewebsites" not in line:
            continue
        u = json.loads(line)["id"]
        paths.append(urlparse(u).path)
    # stable order: as-enumerated, deduped
    seen, out = set(), []
    for p in paths:
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out


def scrape_pb_running():
    r = subprocess.run(["pgrep", "-af", "scrape_pb.py|scrape_records.py"],
                       capture_output=True, text=True)
    return bool(r.stdout.strip())


class Fetcher:
    """Chromium session that solves the Radware JS challenge."""

    def start(self):
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = "/opt/data/.cache/ms-playwright"
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        self.browser = self._pw.chromium.launch(headless=True,
                                                args=["--no-sandbox"],
                                                timeout=60_000)
        self.ctx = self.browser.new_context(user_agent=UA)

    def get(self, url, timeout=45_000):
        """-> (challenged, final_url, title, h1, nbytes, html|None, err)"""
        page = self.ctx.new_page()
        try:
            page.goto(url, timeout=timeout, wait_until="domcontentloaded")
            body = page.content()
            for _ in range(12):           # ~30s to clear the challenge
                head = body[:3000]
                if "Radware" not in head and "perfdrive" not in head:
                    break
                time.sleep(2.5)
                body = page.content()
            head = body[:3000]
            challenged = "Radware" in head or "perfdrive" in head
            m = re.search(r"<title[^>]*>(.*?)</title>", body, re.S | re.I)
            title = (m.group(1).strip() if m else "")
            m1 = re.search(r"<h1[^>]*>(.*?)</h1>", body, re.S | re.I)
            h1 = re.sub(r"<[^>]+>", "", m1.group(1)).strip() if m1 else ""
            return challenged, page.url, title, h1, len(body), body, ""
        except Exception as e:
            return False, url, "", "", 0, None, f"{type(e).__name__}: {e}"[:160]
        finally:
            try:
                page.close()
            except Exception:
                pass

    def stop(self):
        try:
            self.browser.close()
        except Exception:
            pass
        try:
            self._pw.stop()
        except Exception:
            pass


def is_missing(st, title, h1):
    t = (title or "").strip().lower()
    h = (h1 or "").strip().lower()
    probe = st.get("probe") or {}
    pt = (probe.get("title") or "").strip().lower()
    ph = (probe.get("h1") or "").strip().lower()
    if pt and t == pt and (not ph or h == ph):
        return True
    if "page not found" in t or "page not found" in h:
        return True
    if t in ("404", "404 not found", "not found"):
        return True
    return False


def safe_name(path):
    s = re.sub(r"[^A-Za-z0-9._/-]", "_", path.strip("/"))[:170]
    return s.replace("/", "__")


def existing_pb_rows():
    """path -> row url currently in pb_index (www/www3 hosts)."""
    have = {}
    with open(PB_INDEX) as f:
        for line in f:
            try:
                r = json.loads(line)
            except Exception:
                continue
            u = r.get("url") or ""
            host = urlparse(u).netloc
            if host in ("www.parliament.nz", "www3.parliament.nz"):
                have.setdefault(urlparse(u).path, u)
    return have


def append_row(row):
    with open(PB_INDEX, "a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def main():
    lock = open(LOCK_F, "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("recapture: another instance holds the lock — exit")
        return

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    st = load_state()
    paths = target_paths()
    print(f"recapture: {len(paths)} target paths; "
          f"{sum(1 for p in paths if p in st['pages'])} already done")

    have_rows = existing_pb_rows()
    todo = [p for p in paths if p not in st["pages"]]

    sessions = 0
    while todo:
        if scrape_pb_running():
            print(f"{now()} recapture: scrape_pb tick running — wait 120s")
            time.sleep(120)
            continue

        f = Fetcher()
        f.start()
        challenged_at = None
        try:
            # once: learn the host's not-found signature from a fake path
            if not st.get("probe"):
                ch, fu, title, h1, nb, html, err = f.get(WWW + PROBE_PATH)
                if ch:
                    print(f"{now()} recapture: CHALLENGED on probe — stop, "
                          f"resume later")
                    return
                st["probe"] = {"title": title, "h1": h1, "final_url": fu,
                               "bytes": nb, "at": now()}
                save_state(st)
                print(f"{now()} probe: title={title!r} h1={h1!r} bytes={nb} "
                      f"final={fu}")
                time.sleep(PAGE_GAP)

            batch = todo[:PAGES_PER_SESSION]
            for i, path in enumerate(batch):
                url = WWW + path
                ch, final_url, title, h1, nb, html, err = f.get(url)
                if ch:
                    challenged_at = now()
                    st["challenged_at"] = challenged_at
                    print(f"{now()} recapture: CHALLENGED at {path} — hard "
                          f"stop (resume later; state saved)")
                    break
                rec = {"path": path, "final_url": final_url, "title": title,
                       "h1": h1, "bytes": nb, "fetched_at": now()}
                if err:
                    rec.update(status="error", error=err)
                else:
                    missing = is_missing(st, title, h1)
                    fn = RAW_DIR / (safe_name(path) + ".html")
                    if html is not None:
                        fn.write_bytes(html.encode("utf-8", "ignore"))
                        rec["raw_file"] = str(fn.relative_to(BASE))
                    rec.update(status=("missing" if missing else "exists"))
                    if not missing:
                        rel = rec.get("raw_file", "")
                        if path in have_rows:
                            append_row({"url": have_rows[path],
                                        "_correction": "1",
                                        "recaptured_at": rec["fetched_at"],
                                        "bytes": nb,
                                        "raw_file": rel})
                            rec["served"] = "correction(enriched)"
                        else:
                            append_row({"url": url, "lastmod": "",
                                        "enumerated_at": rec["fetched_at"],
                                        "recaptured_at": rec["fetched_at"],
                                        "bytes": nb, "raw_file": rel})
                            rec["served"] = "new-row"
                st["pages"][path] = rec
                save_state(st)
                print(f"{now()} [{len(st['pages'])}/{len(paths)}] {rec['status']:8} "
                      f"{path[:70]} {('title=' + title[:50]) if title else err}")
                if i < len(batch) - 1:
                    time.sleep(PAGE_GAP)
        finally:
            f.stop()
            save_state(st)
        sessions += 1

        todo = [p for p in paths if p not in st["pages"]]
        if not todo:
            break
        if challenged_at:
            # rate-limited: stop this run entirely; a later re-run resumes
            break
        time.sleep(SESSION_GAP)

    # transient-error retry pass (bounded, one attempt each)
    errs = [p for p, r in st["pages"].items() if r.get("status") == "error"]
    if errs:
        print(f"{now()} retry pass: {len(errs)} errored paths")
        f = Fetcher()
        f.start()
        try:
            for path in errs:
                if scrape_pb_running():
                    time.sleep(120)
                ch, final_url, title, h1, nb, html, err = f.get(WWW + path)
                if ch:
                    print(f"{now()} CHALLENGED on retry — stop")
                    break
                rec = st["pages"][path]
                if err:
                    rec.update(error=err, tries=rec.get("tries", 1) + 1)
                else:
                    missing = is_missing(st, title, h1)
                    fn = RAW_DIR / (safe_name(path) + ".html")
                    if html is not None:
                        fn.write_bytes(html.encode("utf-8", "ignore"))
                        rec["raw_file"] = str(fn.relative_to(BASE))
                    rec.update(status=("missing" if missing else "exists"),
                               final_url=final_url, title=title, h1=h1,
                               bytes=nb, fetched_at=now())
                    if not missing:
                        rel = rec.get("raw_file", "")
                        if path in have_rows:
                            append_row({"url": have_rows[path],
                                        "_correction": "1",
                                        "recaptured_at": rec["fetched_at"],
                                        "bytes": nb, "raw_file": rel})
                            rec["served"] = "correction(enriched)"
                        else:
                            append_row({"url": WWW + path, "lastmod": "",
                                        "enumerated_at": rec["fetched_at"],
                                        "recaptured_at": rec["fetched_at"],
                                        "bytes": nb, "raw_file": rel})
                            rec["served"] = "new-row"
                        rec.pop("error", None)
                st["pages"][path] = rec
                save_state(st)
                time.sleep(PAGE_GAP)
        finally:
            f.stop()
            save_state(st)

    # final summary
    done = st["pages"]
    ok = [p for p, r in done.items() if r.get("status") == "exists"]
    miss = [p for p, r in done.items() if r.get("status") == "missing"]
    errp = [(p, r.get("error")) for p, r in done.items()
            if r.get("status") == "error"]
    newr = sum(1 for r in done.values() if r.get("served") == "new-row")
    corr = sum(1 for r in done.values()
               if r.get("served") == "correction(enriched)")
    print("=== RECAPTURE SUMMARY ===")
    print(f"done={len(done)}/{len(paths)} exists={len(ok)} "
          f"(new-rows={newr} corrections={corr}) missing={len(miss)} "
          f"errored={len(errp)}")
    for p in miss:
        print("MISSING " + p)
    for p, e in errp:
        print(f"ERROR {p} {e}")
    if len(done) < len(paths):
        print(f"INCOMPLETE: {len(paths) - len(done)} paths not reached "
              f"(challenge stop) — re-run to resume")


if __name__ == "__main__":
    main()
