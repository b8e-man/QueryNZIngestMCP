"""Recapture 6 estate-news scoop.co.nz pages lost to the consumer's 10 Dec
power cut (ask estate-recapture-crash-lost@2026-12-15). Our 2-day retention
cull removed the bytes after the consumer's copy was destroyed; this refetches
each address and lands a NEW record through the normal capture path.
"""
import asyncio
import hashlib
import json
import sys

sys.path.insert(0, "/opt/data/news-scrapers/ingestion")

import httpx
from newsscrapers import base, scoop
import capture

URLS = [
    "https://www.scoop.co.nz/stories/AK2612/S00332/serious-crash-closes-sh74-in-chch.htm",
    "https://www.scoop.co.nz/stories/AK2612/S00331/flat-year-for-wairarapa-property-ahead-of-rating-valuations.htm",
    "https://www.scoop.co.nz/stories/AK2612/S00330/growth-forecast-helps-bring-down-ashburtons-proposed-rates-rise.htm",
    "https://www.scoop.co.nz/stories/AK2612/S00329/a-tall-order-for-santa.htm",
    "https://www.scoop.co.nz/stories/AK2612/S00328/illegal-campers-removed-from-remote-auckland-beach.htm",
    "https://www.scoop.co.nz/stories/AK2612/S00327/holiday-town-loses-bid-for-lower-speed-limit.htm",
]

CHALLENGE_MARKERS = ("incapsula", "cloudflare", "checking your browser",
                     "request unsuccessful", "just a moment")


async def main():
    results = []
    async with base.make_client(follow_redirects=True, timeout=45.0) as client:
        for url in URLS:
            row = {"url": url}
            try:
                resp = await client.get(url, headers={"User-Agent": base.UA})
                row["http_status"] = resp.status_code
                body = resp.text
                low = body[:4000].lower()
                if resp.status_code != 200:
                    row["outcome"] = "failed"
                    row["reason"] = f"HTTP {resp.status_code}"
                elif any(m in low for m in CHALLENGE_MARKERS) and len(body) < 4000:
                    row["outcome"] = "failed"
                    row["reason"] = "challenge/block shell"
                else:
                    ex = scoop.extract(body, url)
                    if ex is None or len(ex.text) < 200:
                        row["outcome"] = "failed"
                        row["reason"] = ("extract returned None"
                                         if ex is None else f"thin: {len(ex.text)} chars")
                    else:
                        import datetime as _dt
                        upstream = int.from_bytes(
                            hashlib.sha1(url.encode()).digest()[:8], "big") >> 1
                        ok = capture.land(
                            scoop.SOURCE, url=url, title=ex.title,
                            text=ex.text, author=ex.author,
                            published_at=ex.published_at,
                            categories=ex.categories, raw=resp.content,
                            upstream_id=upstream, fetch_mode="direct",
                            pipeline_status="ingested")
                        sha = hashlib.sha256(resp.content).hexdigest()
                        if ok:
                            row.update(outcome="landed", sha256=sha,
                                       chars=len(ex.text), title=ex.title,
                                       published_at=ex.published_at.isoformat()
                                       if ex.published_at else None)
                        else:
                            row["outcome"] = "failed"
                            row["reason"] = "land() refused (sha/url dedup)"
            except Exception as e:  # noqa: BLE001
                row["outcome"] = "failed"
                row["reason"] = f"{type(e).__name__}: {e}"
            results.append(row)
            print(json.dumps(row, ensure_ascii=False))
            await asyncio.sleep(3)
    with open("/opt/data/news-scrapers/ingestion/scripts/recapture_crash_lost_20261215_results.json", "w") as f:
        json.dump(results, f, indent=1)
    print("landed:", sum(1 for r in results if r["outcome"] == "landed"),
          "/", len(results))


if __name__ == "__main__":
    asyncio.run(main())
