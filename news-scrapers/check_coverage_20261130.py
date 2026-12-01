import json, glob

for s in ("odt.co.nz", "nbr.co.nz"):
    path = f"/opt/data/news-scrapers/data/{s}/manifest.jsonl"
    today = []
    with open(path) as f:
        for line in f:
            try:
                r = json.loads(line)
            except Exception:
                continue
            if str(r.get("fetched_at", "")).startswith("2026-11-30"):
                today.append(r)
    print(f"== {s}: landed today = {len(today)}")
    pubs = sorted(str(r.get("published") or r.get("published_at") or r.get("date"))
                  for r in today
                  if (r.get("published") or r.get("published_at") or r.get("date")))
    nodate = [r for r in today
              if not (r.get("published") or r.get("published_at") or r.get("date"))]
    if nodate:
        print("   rows with no published date:", len(nodate),
              "|", str(nodate[0].get("title"))[:55])
    if pubs:
        print("   published range:", pubs[0], "->", pubs[-1])
        missing_days = []
        from datetime import date, timedelta
        d0 = date.fromisoformat(pubs[0][:10])
        d1 = date.fromisoformat(pubs[-1][:10])
        have = {p[:10] for p in pubs}
        d = d0
        while d <= d1:
            if d.isoformat() not in have:
                missing_days.append(d.isoformat())
            d += timedelta(days=1)
        print("   days with zero landings inside range:", missing_days or "none")
    for r in (today[:2] + today[-2:]):
        print("  ", r.get("published") or r.get("published_at") or r.get("date"), "|",
              str(r.get("title"))[:55], "|", r.get("fetched_at"))
