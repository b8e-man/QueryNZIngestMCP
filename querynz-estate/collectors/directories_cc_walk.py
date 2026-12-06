#!/usr/bin/env python3
"""Common Crawl index walks: every crawl's index rows for the three hosts,
each distinct WARC record later via the captures budget. Budget: <=100 index
queries/night. One query = one GET against one crawl index for one host
(url pattern <host>/* via matchType=domain equivalent). Each response lands
whole as a document (kind=cc-rows). State per corpus so the walk resumes.
"""
import json
import sys

sys.path.insert(0, "/opt/data/scripts")
import directories_lib as dl

CC_COLLINFO = "https://index.commoncrawl.org/collinfo.json"


def cc_query_url(index_id, host):
    # CC index API: url=<host>/* is the domain-walk shape
    return ("https://index.commoncrawl.org/" + index_id +
            "-index?url=" + host + "%2F*&output=json")


def main():
    budget = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    r = dl.http_get(CC_COLLINFO, "cc-collinfo", None)
    if not r["ok"] or r["status"] != 200:
        dl.ledger("index.commoncrawl.org", CC_COLLINFO, "http-%s" % r["status"],
                  r["status"], note="cc-walk")
        print("collinfo failed (ledgered)")
        return 1
    dl.land("whitepages", "cc-collinfo", CC_COLLINFO, r, {"route": "cc-walk"})
    colls = json.loads(r["body"].decode("utf-8", "replace"))
    # newest first per CC convention
    ids = [c["id"] for c in colls]
    print("common crawl indexes: %d (%s ... %s)" % (len(ids), ids[0], ids[-1]))

    per_corpus = {"whitepages.co.nz": "whitepages",
                  "yellow.co.nz": "yellow",
                  "yellowpages.co.nz": "yellow"}
    queries = 0
    for host in dl.CDX_HOSTS:
        corpus = per_corpus[host]
        st = dl.load_state(corpus, "cc_walk_%s.json" % host,
                           {"done": [], "last_error": None})
        for cid in ids:
            if queries >= budget:
                break
            if cid in st["done"]:
                continue
            u = cc_query_url(cid, host)
            rr = dl.http_get(u, "cc-walk", corpus)
            queries += 1
            if dl.looks_challenged(rr):
                dl.ledger("index.commoncrawl.org", u, dl.looks_challenged(rr),
                          rr["status"], note="cc-walk")
                continue
            if rr["status"] in (404, 400):
                # index not covering this host: a read with an empty answer is
                # still a read; record as done with zero rows, not a failure
                st["done"].append(cid)
                continue
            if not rr["ok"] or rr["status"] != 200:
                dl.ledger("index.commoncrawl.org", u, "http-%s" % rr["status"],
                          rr["status"], note="cc-walk")
                st["last_error"] = {"cid": cid, "at": dl.now_iso()}
                break  # gentle: stop this host tonight, resume next run
            n = len([l for l in rr["body"].splitlines() if l.strip()])
            dl.land(corpus, "cc-rows", u, rr,
                    {"crawl": cid, "host": host, "cc_rows": n,
                     "fields": "urlkey,timestamp,original,mimetype,statuscode,digest,length"})
            st["done"].append(cid)
            print("cc %s %s: %d rows landed" % (host, cid, n))
        dl.save_state(corpus, "cc_walk_%s.json" % host, st)
        if queries >= budget:
            break
    print("cc walk done, queries used: %d" % queries)
    return 0


if __name__ == "__main__":
    sys.exit(main())
