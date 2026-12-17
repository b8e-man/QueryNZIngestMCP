import json, os
# Find the fetch library the estate lanes use (fetchgate) and how capture walkers store pages
import subprocess
r = subprocess.run(["grep","-rl","import fetchgate","/opt/data/querynz-estate"],capture_output=True,text=True)
print(r.stdout[:800])
r2 = subprocess.run(["grep","-rl","fetchgate","/opt/data/qnz-mcp"],capture_output=True,text=True)
print(r2.stdout[:800])
# where is fetchgate module
r3 = subprocess.run(["find","/opt/data","-maxdepth","3","-name","fetchgate*","-not","-path","*/node_modules/*"],capture_output=True,text=True)
print(r3.stdout[:500])
