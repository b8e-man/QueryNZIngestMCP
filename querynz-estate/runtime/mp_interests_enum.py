#!/usr/bin/env python3
"""Enumerate J.7-family tabled papers (Register of Pecuniary and Other
Specified Interests of Members of Parliament) from the parliament-scraper
tabled-papers index, and join each to its download URL + local-held copy
from the scraper's doc_pdfs manifest.

Work list: --list prints one JSON row per document (no fetching).
"""
import json
import sys

PAPERS = "/opt/data/parliament-scraper/data/api_queue/papers.jsonl"
DOCPDFS = "/opt/data/parliament-scraper/data/doc_pdfs_manifest.jsonl"


def load():
    papers = []
    seen = set()
    with open(PAPERS) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            if r.get("_linked"):
                continue
            title = r.get("title") or ""
            if "register of pecuniary" not in title.lower():
                continue
            pid = r["id"]
            if pid in seen:
                continue
            seen.add(pid)
            shoulder = (r.get("shoulder") or "").replace(" ", "")
            papers.append({
                "paper_id": pid,
                "title": title,
                "shoulder": shoulder,
                "parliament": r.get("parliamentNumber"),
                "publication_date": (r.get("publicationDate") or "")[:10],
                "year": (r.get("publicationDate") or "")[:4],
            })

    urls = {}
    with open(DOCPDFS) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            if r.get("corpus") != "papers" or r.get("status") != "ok":
                continue
            # keep the latest download attempt per row_id
            prior = urls.get(r["row_id"])
            if prior is None or r["fetched_at"] >= prior["fetched_at"]:
                urls[r["row_id"]] = r
    return papers, urls


def enumerate_docs():
    """Joined per-document rows (with download_url + local-copy sha)."""
    papers, urls = load()
    out = []
    for p in papers:
        u = urls.get(p["paper_id"])
        p = dict(p)
        p["download_url"] = u["download_url"] if u else None
        p["local_copy_path"] = u["path"] if u else None
        p["local_sha256"] = u["sha256"] if u else None
        p["local_bytes"] = u["bytes"] if u else None
        out.append(p)
    return out


def main():
    papers, urls = load()
    out = enumerate_docs()
    missing_url = [p["paper_id"] for p in out if not p["download_url"]]

    if "--list" in sys.argv:
        for p in sorted(out, key=lambda x: (x["year"], x["shoulder"])):
            print(json.dumps(p, ensure_ascii=False))
        print(f"# total={len(out)} missing_download_url={len(missing_url)}",
              file=sys.stderr)
    else:
        print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
