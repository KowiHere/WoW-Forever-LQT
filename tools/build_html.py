#!/usr/bin/env python3
"""Embed data/forever-db.json into src/tracker.html -> wow-forever-tracker.html (single offline file)."""
import json
from pathlib import Path

import subprocess
import sys

root = Path(__file__).resolve().parent.parent
# Annotate quest chains (idempotent) before embedding
subprocess.run([sys.executable, "-I", str(root / "tools/chains.py"), str(root / "data/forever-db.json")], check=True)
db = json.loads((root / "data/forever-db.json").read_text())
payload = json.dumps(db, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
html = (root / "src/tracker.html").read_text().replace("__DB_JSON__", payload)
out = root / "wow-forever-tracker.html"
out.write_text(html)
print(f"wrote {out} ({out.stat().st_size // 1024} KiB)")
