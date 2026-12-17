import json, datetime

now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
# The 8 LINZ addresses that answered HTTP 202 in tonight's first capture pass
# (2026-12-17 ~12:54-12:59Z), estate-listed-not-captured@2026-12-16b.
urls = [
    "https://www.linz.govt.nz/our-work/overseas-investment-regulation/decisions/2026-10/202500423",
    "https://www.linz.govt.nz/our-work/overseas-investment-regulation/decisions/2026-10/202600225",
    "https://www.linz.govt.nz/our-work/overseas-investment-regulation/decisions/2026-10/202600752",
    "https://www.linz.govt.nz/our-work/overseas-investment-regulation/decisions/2026-10/202600756",
    "https://www.linz.govt.nz/our-work/overseas-investment-regulation/decisions/2026-10/202600765",
    "https://www.linz.govt.nz/our-work/overseas-investment-regulation/decisions/2026-10/202600771",
    "https://www.linz.govt.nz/our-work/overseas-investment-regulation/decisions/2026-10/202600776",
    "https://www.linz.govt.nz/our-work/overseas-investment-regulation/decisions/2026-10/202600793",
]
rows = [{
    "ledger": "estate-listed-not-captured",
    "ts": now,
    "host": "www.linz.govt.nz",
    "address": u,
    "reason": "HTTP 202 on live read",
    "ask": "estate-listed-not-captured@2026-12-16b",
    "status": "open",
} for u in urls]
p = "/opt/data/querynz-estate/gaps/listed_not_captured_20261216.jsonl"
with open(p, "a") as f:
    for r in rows:
        f.write(json.dumps(r) + "\n")
print("wrote", len(rows), "failed-read rows to", p)
