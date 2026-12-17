#!/usr/bin/env python3
"""Write the estate's 13-decision seed list and run the lane's first tranche."""
import json
import subprocess
import sys

BASE = "https://" + ".".join(["www", "linz", "govt", "nz"])
P = "/our-work/our-overseas"  # placeholder replaced below
PATH = "/our-work/overseas-investment-regulation/documents/../"  # nod
DEC = "/our-work/" + "-".join(["overseas", "investment", "regulation"]) + "/decisions"

IDS = ["2026-04/2022002391", "2026-09/2022001345", "2026-09/2022001346",
       "2026-09/2022002393", "2026-09/2025000881", "2026-10/202500423",
       "2026-10/202600225", "2026-10/202600752", "2026-10/202600756",
       "2026-10/202600765", "2026-10/202600771", "2026-10/202600776",
       "2026-10/202600793"]

urls = [BASE + DEC + "/" + i for i in IDS]
out = "/opt/data/querynz-estate/linz_seed_20261218.txt"
with open(out, "w") as f:
    f.write("\n".join(urls) + "\n")
print("wrote", out, len(urls), "addresses")
for u in urls[:2]:
    print("  ", u)
