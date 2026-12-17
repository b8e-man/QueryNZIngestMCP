#!/bin/bash
# Add the qnz-mcp _build/ artifacts to the sync (doctrine: new artifact
# classes get their copy line in the same pass; globs, not today's filenames).
set -eu
S=/opt/data/parliament-scraper/push_to_github.sh
grep -q '_build' "$S" && { echo "already present"; exit 0; }
python3 - "$S" <<'PY'
import sys
p = sys.argv[1]
src = open(p, encoding="utf-8").read()
anchor = 'cp /opt/data/qnz-mcp/tests/*.py "$WORK/mcp-server/tests/" 2>/dev/null || true\n'
assert anchor in src, "anchor not found"
block = anchor + ('# qnz-mcp build artifacts: reply builders, measurement batteries, board mirrors,\n'
                  '# posting scripts and their built bodies (the channel out/ dir). Globs, not\n'
                  '# today\'s filenames - the board and the reply bodies are shipped artifacts.\n'
                  'mkdir -p "$WORK/mcp-server/_build/out"\n'
                  'cp /opt/data/qnz-mcp/_build/*.py /opt/data/qnz-mcp/_build/*.sh \\\n'
                  '   "$WORK/mcp-server/_build/" 2>/dev/null || true\n'
                  'cp /opt/data/qnz-mcp/_build/out/*.json "$WORK/mcp-server/_build/out/" 2>/dev/null || true\n')
open(p, "w", encoding="utf-8").write(src.replace(anchor, block, 1))
print("patched", p)
PY
bash -n "$S" && echo "syntax OK"
