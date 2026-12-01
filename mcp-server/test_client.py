#!/usr/bin/env python3
"""End-to-end MCP smoke/timing test against a running qnz-mcp server."""
import asyncio
import json
import sys
import time

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

URL = "http://127.0.0.1:8646/mcp"


async def timed(sess, name, tool, args):
    t = time.time()
    res = await sess.call_tool(tool, args)
    ms = (time.time() - t) * 1000
    payload = json.loads(res.content[0].text)
    print(f"{name:42} {ms:9.1f} ms")
    return payload


async def main():
    async with streamable_http_client(URL) as (read, write):
        async with ClientSession(read, write) as sess:
            t = time.time()
            await sess.initialize()
            print(f"{'initialize':42} {(time.time()-t)*1000:9.1f} ms")

            c = await timed(sess, "corpora()", "corpora", {})
            for item in c.get("corpora", []):
                print(f"    {item['name']:34} records={item['records']}"
                      f" 24h={item['arrivals_last_24h']}"
                      f" newest={item['newest_arrival']}")

            r = await timed(sess, "records(beehive, limit=3)",
                            "records", {"corpus": "beehive", "limit": 3})
            rid = r["records"][0]["id"]
            have = {k: sum(k in x for x in r["records"])
                    for k in ("updated_at", "capture", "annotation")}
            print(f"    blocks in 3 recs: {have}")

            r2 = await timed(sess, "records(beehive, limit=3, no text)",
                             "records", {"corpus": "beehive", "limit": 3,
                                         "include_text": False})
            leaks = [k for rec in r2["records"] for k, v in rec.items()
                     if (isinstance(v, str) and len(v) > 300)
                     or k in ("text", "body_text")]
            print(f"    include_text=false leaks: {leaks or 'NONE'}")

            await timed(sess, "search('housing', beehive, limit=3)",
                        "search", {"query": "housing", "corpus": "beehive",
                                   "limit": 3})
            g = await timed(sess, f"get({rid[:24]}...)", "get",
                            {"record_id": rid, "corpus": "beehive"})
            print(f"    get() blocks: updated_at={('updated_at' in g)}"
                  f" capture={('capture' in g)} annotation={('annotation' in g)}"
                  f" capture_keys={sorted((g.get('capture') or {}).keys())[:8]}")
            await timed(sess, "measure(['housing'], beehive)",
                        "measure", {"keywords": ["housing"],
                                    "corpora_filter": ["beehive"]})

            print("-- second pass (warm) --")
            await timed(sess, "corpora()", "corpora", {})
            await timed(sess, "records(beehive, limit=3)",
                        "records", {"corpus": "beehive", "limit": 3})
            await timed(sess, "search('housing', beehive, limit=3)",
                        "search", {"query": "housing", "corpus": "beehive",
                                   "limit": 3})
            await timed(sess, "search('a', all corpora, limit=1)",
                        "search", {"query": "a", "limit": 1})
            await timed(sess, "records(wq, limit=1, no text)",
                        "records", {"corpus": "parliament-written-questions",
                                    "limit": 1, "include_text": False})
            ch = await timed(sess, "changes(beehive, since=2026-01-01, 3)",
                             "changes", {"corpus": "beehive",
                                         "since": "2026-01-01", "limit": 3})
            print(f"    changes total={ch.get('total')}")
            hd = await timed(sess, "records(hansard-debates, limit=1)",
                             "records", {"corpus": "parliament-hansard-debates",
                                         "limit": 1})
            print(f"    hansard-debates total={hd.get('total')}")


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
