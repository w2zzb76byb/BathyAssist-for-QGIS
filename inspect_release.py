"""Require all three scanners, run all rules on a clean unpacked package."""

import json
import sys
import subprocess
import hashlib
import platform
import tempfile
import zipfile
import re
from pathlib import Path
from preflight import inspect_zip
from importlib.metadata import version

repo = Path(__file__).resolve().parent
dest = Path(sys.argv[1]).resolve()
dest.mkdir(exist_ok=True, parents=True)
pkg = "bathyassist_qgis"
path = repo / "BathyAssist_for_QGIS_v0.22.0-dev3.zip"
with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    inspect_zip(path, folder, repo / pkg)
    manifest = json.loads((repo / "manifest.json").read_bytes())
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None and set(z.namelist()) == set(manifest)
    for n, h in manifest.items():
        data = (folder / n).read_bytes()
        assert hashlib.sha256(data).hexdigest() == h
        if n.endswith(".py"):
            assert not re.search(
                rb"(?i)#\s*(?:noqa|nosec|flake8|pragma:\s*allowlist)", data
            )
            assert b"OpenAI Sans" not in data
    out = dict(
        archive=path.name,
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        size=path.stat().st_size,
        files=len(manifest),
        python_files=sum(n.endswith(".py") for n in manifest),
        python=platform.python_version(),
        tool_versions={
            tool: version(tool)
            for tool in (
                "bandit",
                "flake8",
                "detect-secrets",
                "pyflakes",
                "pycodestyle",
                "mccabe",
            )
        },
    )

    def scan(tool, cmd, filename):
        r = subprocess.run(
            [sys.executable, "-m", tool, *cmd],
            capture_output=True,
            cwd=folder,
        )
        if tool != "bandit":
            (dest / filename).write_bytes(r.stdout)
        (dest / (tool + ".stderr.txt")).write_bytes(r.stderr)
        out[tool + "_rc"] = r.returncode
        return (dest / filename).read_bytes()

    b = json.loads(
        scan(
            "bandit",
            [
                "-r",
                pkg,
                "--ignore-nosec",
                "-f",
                "json",
                "-o",
                str(dest / "bandit.json"),
            ],
            "bandit.json",
        )
    )
    f = scan(
        "flake8",
        ["--isolated", "--disable-noqa", "--count", "-j", "3", pkg],
        "flake8.txt",
    )
    d = json.loads(
        scan("detect_secrets", ["scan", "--all-files", pkg], "secrets.json")
    )
    out.update(
        bandit=len(b["results"]),
        bandit_errors=len(b["errors"]),
        bandit_files=len(b["metrics"]) - 1,
        loc=b["metrics"]["_totals"]["loc"],
        flake8=int(f.strip().splitlines()[-1]),
        detect_secrets=sum(map(len, d["results"].values())),
        detectors=len(d["plugins_used"]),
    )
    out["pass"] = (
        not any(
            out[x]
            for x in (
                "bandit",
                "bandit_errors",
                "flake8",
                "detect_secrets",
                "bandit_rc",
                "flake8_rc",
                "detect_secrets_rc",
            )
        )
        and out["loc"] > 0
        and out["detectors"] > 0
        and out["bandit_files"] == out["python_files"]
    )
    (dest / "scan.json").write_text(json.dumps(out, indent=2))
    print(out)
    if not out["pass"]:
        sys.exit(1)
