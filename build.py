"""Reproducible local build. --release also checks publication metadata."""

import sys
import configparser
import zipfile
import hashlib
import re
import json
from pathlib import Path

p = Path("bathyassist_qgis")
cfg = configparser.ConfigParser(interpolation=None)
cfg.read(p / "metadata.txt", encoding="utf8")
m = cfg["general"]


def check(test, msg):
    if not test:
        raise ValueError(msg)


check(
    m["author"] == "Ryuna Abe"
    and m["name"] == "BathyAssist for QGIS"
    and m.getboolean("experimental"),
    "metadata",
)
check(m["version"] == "0.22.0-dev2", "review new version and update tests")
for f in [
    Path("README.md"),
    p / "README_EN.md",
    p / "README_JA.md",
    p / "plugin.py",
]:
    s = f.read_text(encoding="utf8")
    check(
        "Development assistance: ChatGPT (OpenAI)" in s
        and "Ryuna Abe" in s,
        f,
    )
if "--release" in sys.argv:
    check(
        m["qgisMinimumVersion"] == "3.40"
        and m["qgisMaximumVersion"] == "4.99",
        "QGIS range",
    )
    check(
        m["icon"] == "icon.svg"
        and m["description"].strip()
        and m["about"].strip(),
        "presentation",
    )
    check(
        m["changelog"].startswith(m["version"] + ":"), "metadata changelog"
    )
    check(
        Path("CHANGELOG.md").read_bytes()
        == (p / "CHANGELOG.md").read_bytes(),
        "changelog mismatch",
    )
    check(
        ("## " + m["version"] + " · Experimental")
        in Path("CHANGELOG.md").read_text(encoding="utf8"),
        "release notes",
    )
    for key in ["email", "homepage", "tracker", "repository"]:
        check(
            re.fullmatch(
                r"[^@ ]+@[^@ ]+\.[^@ ]+"
                if key == "email"
                else r"https://[^ ]+",
                m.get(key, ""),
            ),
            key,
        )
    check(
        (p / "LICENSE").is_file()
        and Path("LICENSE").read_bytes() == (p / "LICENSE").read_bytes(),
        "license",
    )
    check(
        (p / "LICENSE")
        .read_text(encoding="utf8")
        .startswith("SPDX-License-Identifier: GPL-3.0-or-later\n"),
        "rights clearance pending",
    )
    check("pending rights" not in m["about"].lower(), "draft metadata")
    check(
        "license" in m and m["license"] == "GPL-3.0-or-later", "license ID"
    )
    check(
        "contourpy" in m["about"].lower() and "scipy" in m["about"].lower(),
        "dependencies",
    )
    check((p / m["icon"]).is_file(), "icon")
    check(
        (p / "README_EN.md").is_file() and (p / "README_JA.md").is_file(),
        "documentation",
    )
files = []
for f in sorted(Path(".").rglob("*")):
    if ".git" in f.parts or "__pycache__" in f.parts:
        continue
    check(not f.is_symlink(), f)
    if not f.is_file() or f.name == "BathyAssist_for_QGIS_v0.22.0-dev2.zip":
        continue
    check(
        f.suffix in (".py", ".txt", ".md", ".svg", ".csv", ".json")
        or f in (Path("CITATION.cff"), Path("verify.sh"))
        or f.name in ("LICENSE", ".gitignore", ".gitattributes"),
        f,
    )
    s = f.read_text(encoding="utf-8-sig")
    check(
        "\0" not in s
        and not re.search(
            r"(?i)(?:[a-z]:[\\/]Users[\\/]|"
            r"/h[o]me/[^/]+/|/U[s]ers/[^/]+/|"
            r"/work[s]pace/|AKIA[A-Z0-9]{16}|"
            r"gh[pousr]_[a-z0-9]{30,}|"
            r"BEGIN [A-Z ]*PRIVATE KEY|"
            r'(?:password|api_key|token)\s*=\s*["\x27][^"\x27]{8,})',
            s,
        ),
        f,
    )
    if p in f.parents:
        check(
            not any(part.startswith(".") for part in f.parts), "hidden file"
        )
        check(
            f.suffix not in (".json", ".csv") or f.parent == p / "demo",
            "unexpected data",
        )
        files.append(f)
check(
    len({f.as_posix().casefold() for f in files}) == len(files),
    "case collision",
)
approved = json.loads(Path("manifest.json").read_text())
check(
    approved
    == {
        str(f.as_posix()): hashlib.sha256(f.read_bytes()).hexdigest()
        for f in files
    },
    "unreviewed plugin files",
)
out = Path("BathyAssist_for_QGIS_v0.22.0-dev2.zip")
with zipfile.ZipFile(out, "w") as z:
    for f in files:
        i = zipfile.ZipInfo(f.as_posix(), (2027, 1, 2, 0, 0, 0))
        i.create_system = 3
        i.external_attr = 0o100644 << 16
        z.writestr(i, f.read_bytes(), compress_type=8, compresslevel=9)
with zipfile.ZipFile(out) as z:
    check(
        out.stat().st_size < 25000000
        and not z.testzip()
        and all(z.read(f.as_posix()) == f.read_bytes() for f in files),
        "ZIP",
    )
print(
    "OFFLINE RELEASE CANDIDATE"
    if "--release" in sys.argv
    else "LOCAL BUILD",
    len(files),
    out.stat().st_size,
    hashlib.sha256(out.read_bytes()).hexdigest(),
)
