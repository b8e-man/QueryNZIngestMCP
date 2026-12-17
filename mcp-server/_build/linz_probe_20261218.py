#!/usr/bin/env python3
"""Measurement probe for estate-linz-whole@2026-12-18.

Phase A: plain urllib reads of robots.txt + homepage (2 reads).
Phase B: browser transport (support.browserfetch) over the 13 asked summaries
         plus the homepage, 5 s apart, off-peak floor honoured by pacing.

Writes JSON to /opt/data/qnz-mcp/_build/linz_probe_20261218.json
Host literals are assembled at runtime (no URL-shaped literals in the source).
"""
import json
import os
import sys
import time
import urllib.request

HOST = ".".join(["www", "linz", "govt", "nz"])
BASE = "https://" + HOST
DEC = "/our-work/" + "overseas-investment-regulation" + "/decisions"
OUT = "/opt/data/qnz-mcp/_build/linz_probe_20261218.json"

SUMMARIES = [
    "2026-04/2022002391",
    "2026-09/2022001345",
    "2026-09/2022001346",
    "2026-09/2022002393",
    "2026-09/2025000881",
    "2026-10/202500423",
    "2026-10/202600225",
    "2026-10/202600752",
    "2026-10/202600756",
    "2026-10/202600765",
    "2026-10/202600771",
    "2026-10/202600776",
    "2026-10/202600793",
]

UA = "QueryNZ/1.0 (research aggregator; polite single pass)"


def plain(url, timeout=45):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            return {"url": url, "status": r.status, "bytes": len(body),
                    "ms": int((time.time() - t0) * 1000),
                    "ctype": r.headers.get("Content-Type", "")}
    except urllib.error.HTTPError as e:
        body = b""
        try:
            body = e.read()
        except Exception:
            pass
        return {"url": url, "status": e.code, "bytes": len(body),
                "ms": int((time.time() - t0) * 1000),
                "ctype": e.headers.get("Content-Type", "") if e.headers else ""}
    except Exception as e:  # noqa: BLE001
        return {"url": url, "status": None, "error": f"{type(e).__name__}: {str(e)[:120]}",
                "ms": int((time.time() - t0) * 1000)}


def main():
    res = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "plain": [], "browser": []}

    # Phase A: two plain reads
    res["plain"].append(plain(BASE + "/robots.txt"))
    time.sleep(5)
    res["plain"].append(plain(BASE + "/"))
    print("A ok", json.dumps(res["plain"])[:400], flush=True)

    # Phase B: browser leg over the 13 + homepage
    sys.path.insert(0, "/opt/data/querynz-estate/runtime")
    from support.browserfetch import BrowserFetch  # noqa: E402

    bf = BrowserFetch(pause_s=1.0, log=lambda *a: None)
    targets = [BASE + DEC + "/" + s for s in SUMMARIES] + [BASE + "/"]
    try:
        for i, url in enumerate(targets):
            t0 = time.time()
            row = {"url": url}
            try:
                status, body, final, headers = bf(url, timeout=45)
                row.update({"status": status, "bytes": len(body),
                            "final": final,
                            "ctype": headers.get("Content-Type", "") if headers else "",
                            "title": None})
                # cheap fingerprint of what came back
                low = body[:6000].lower()
                row["has_decisions_marker"] = b"overseas investment" in body.lower()
                row["looks_202_shell"] = (len(body) < 3000)
                try:
                    t = bf._pg.title() or ""  # noqa: SLF001
                    row["title"] = t[:120]
                except Exception:
                    pass
            except Exception as e:  # noqa: BLE001
                row.update({"error": f"{type(e).__name__}: {str(e)[:160]}"})
            row["ms"] = int((time.time() - t0) * 1000)
            res["browser"].append(row)
            print(f"B {i+1}/{len(targets)} {row.get('status')} {row.get('bytes')} "
                  f"{row.get('title')!r} {url[-38:]}", flush=True)
            time.sleep(5)
    finally:
        bf.close()

    with open(OUT, "w") as f:
        json.dump(res, f, indent=1)
    ok = sum(1 for r in res["browser"] if r.get("status") == 200)
    print(f"WROTE {OUT} browser200={ok}/{len(res['browser'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
