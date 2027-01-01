#!/usr/bin/env bash
set -euo pipefail
zip_path=$(realpath "$1")
source_path=$(realpath "$2")
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
python -I "$here/preflight.py" "$zip_path" "$work/check" "$source_path"
cd check
python -V
bandit --version
flake8 --version
detect-secrets --version
status=0
bandit -r bathyassist_qgis --ignore-nosec -f json \
  -o "$work/bandit.json" || status=1
flake8 --isolated --disable-noqa --count bathyassist_qgis || status=1
detect-secrets scan --all-files bathyassist_qgis > "$work/secrets.json"
python -I - "$work" <<'PY'
import json
from pathlib import Path
import sys

folder = Path(sys.argv[1])
scan = json.loads((folder / "bandit.json").read_text(encoding="utf8"))
secrets = json.loads((folder / "secrets.json").read_text(encoding="utf8"))
total = sum(len(group) for group in secrets["results"].values())
print("Bandit", len(scan["results"]), "detect-secrets", total)
for item in scan["results"]:
    print(item["filename"], item["line_number"], item["test_id"])
for path, items in secrets["results"].items():
    for item in items:
        print(path, item.get("line_number"), item.get("type"))
if scan["errors"] or scan["results"] or total:
    sys.exit(1)
if scan["metrics"]["_totals"]["loc"] <= 0 or not secrets["plugins_used"]:
    sys.exit("Missing scan coverage")
PY
exit "$status"
