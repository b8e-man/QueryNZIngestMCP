#!/usr/bin/env python3
"""Unit-check the gaps id extraction exactly as it now sits in server.py:
extract GAP_CITE_RE, GAP_CITE_LOOSE, _gap_key, _gap_ids_from_files from the
module source via AST and run them on a queue-shaped sample."""
import ast
import json
import os
import tempfile

SRC = open("/opt/data/qnz-mcp/server.py").read()
ast.parse(SRC)  # syntax gate

tree = ast.parse(SRC)
want_assign = {"GAP_CITE_RE", "GAP_CITE_LOOSE"}
want_func = {"_gap_key", "_gap_ids_from_files"}
ns = {"re": __import__("re"), "os": os, "json": json, "urllib": __import__("urllib.parse")}
import urllib.parse
ns["urllib"] = urllib

found_a, found_f = set(), set()
for node in tree.body:
    if isinstance(node, ast.Assign):
        for t in node.targets:
            if isinstance(t, ast.Name) and t.id in want_assign:
                code = ast.get_source_segment(SRC, node)
                exec(code, ns)
                found_a.add(t.id)
    if isinstance(node, ast.FunctionDef) and node.name in want_func:
        code = ast.get_source_segment(SRC, node)
        exec(code, ns)
        found_f.add(node.name)

assert found_a == want_assign, found_a
assert found_f == want_func, found_f

sample = [
    {"url": "https://www.justice.govt.nz/jdo_documents/workspace___SpacesStore_x.pdf",
     "case_name": "R v LUKA (SENTENCING) [2026] NZHC 1938 [6 July 2026]"},
    {"url": "https://www.justice.govt.nz/assets/Documents/Decisions/2013-NZHC-349-Sisson.pdf"},
    {"case_name": "GATFIELD v HINTON [2026] NZSC 141 [2 October 2026]"},
    {"path": "pdfs/unknown/workspace___SpacesStore_y.pdf"},
]
fd, path = tempfile.mkstemp(suffix=".jsonl")
with os.fdopen(fd, "w") as f:
    for row in sample:
        f.write(json.dumps(row) + "\n")

ids = ns["_gap_ids_from_files"]([path])
os.unlink(path)
print("ids:", sorted(ids))
assert ns["_gap_key"]("NZHC", 2026, "1938") in ids, "spaced shape missed"
assert ns["_gap_key"]("NZHC", 2013, "349") in ids, "hyphen shape missed"
assert ns["_gap_key"]("NZSC", 2026, "141") in ids
assert len(ids) == 3, ids
print("OK: both citation shapes extracted, dedupe clean")
