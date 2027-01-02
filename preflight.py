"""Offline release preflight. Never imports the submitted plugin."""

from configparser import ConfigParser
from hashlib import sha256
from pathlib import Path, PureWindowsPath
import stat
import sys
from urllib.parse import urlsplit
from zipfile import ZipFile


ROOT = "bathyassist_qgis"
SUFFIXES = {
    ".py",
    ".md",
    ".txt",
    ".svg",
    ".png",
    ".html",
    ".css",
    ".json",
    ".csv",
    ".ui",
    ".ts",
    ".xml",
    ".cff",
    ".qml",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def inspect_zip(package, dest, source):
    require(package.stat().st_size <= 25000000, "ZIP exceeds 25 MB")
    seen = set()
    files = set()
    size = 0
    with ZipFile(package) as archive:
        require(len(archive.infolist()) <= 5000, "Too many files")
        for member in archive.infolist():
            name = member.filename
            parts = name.rstrip("/").split("/")
            require(parts[0] == ROOT, "Wrong plugin ID")
            require(member.orig_filename == name, "Truncated name")
            require(name.casefold() not in seen, "Duplicate name")
            seen.add(name.casefold())
            require("\\" not in name and ":" not in name, "Bad separator")
            for part in parts:
                require(
                    part and not part.startswith("."), "Hidden or empty"
                )
                require(part not in ("__pycache__", "__MACOSX"), "Cache")
                require(not part.endswith((" ", ".")), "Ambiguous path")
                require(not PureWindowsPath(part).is_reserved(), "Reserved")
                require(part.isprintable(), "Control character")
            mode = member.external_attr >> 16
            if member.is_dir():
                require(stat.S_IFMT(mode) in (0, stat.S_IFDIR), "Bad dir")
                require(not mode & 0o7022, "Writable or special folder")
                continue
            require(stat.S_IFMT(mode) in (0, stat.S_IFREG), "Special file")
            require(not mode & 0o7133, "Executable or special permission")
            require(not member.flag_bits & 1, "Encrypted member")
            size += member.file_size
            require(size <= 128000000, "Expanded size exceeds local limit")
            path = dest.joinpath(*parts)
            require(path.suffix in SUFFIXES or path.name == "LICENSE", name)
            raw = archive.read(member)
            require(
                not raw.startswith((b"MZ", b"\x7fELF", b"PK\x03\x04")),
                "Unexpected binary",
            )
            if path.suffix == ".py":
                compile(raw, name, "exec", dont_inherit=True)
            local = source.joinpath(*parts[1:])
            require(local.is_file() and not local.is_symlink(), name)
            require(local.read_bytes() == raw, "Source differs " + name)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as handle:
                handle.write(raw)
            files.add(name)
    require(ROOT + "/__init__.py" in files, "No entry point")
    require(ROOT + "/metadata.txt" in files, "No metadata")
    expected = {
        ROOT + "/" + path.relative_to(source).as_posix()
        for path in source.rglob("*.py")
    }
    require(
        expected == {p for p in files if p.endswith(".py")},
        "Unexpected Python source inventory",
    )
    parser = ConfigParser(interpolation=None)
    parser.read(dest / ROOT / "metadata.txt", encoding="utf-8-sig")
    meta = parser["general"]
    for key in (
        "name",
        "description",
        "about",
        "version",
        "author",
        "email",
        "qgisMinimumVersion",
        "changelog",
    ):
        require(meta[key].strip(), "Empty " + key)
    require(meta["version"] == "0.22.0-dev5", "Version mismatch")
    require("0.22.0-dev5" in meta["changelog"], "Missing changelog")
    require(meta.getboolean("experimental") is True, "Experimental flag")
    for key in ("homepage", "tracker", "repository"):
        url = urlsplit(meta[key])
        require(url.scheme == "https" and url.hostname, "Check " + key)
    print(
        "Package files",
        len(files),
        "SHA256",
        sha256(package.read_bytes()).hexdigest(),
    )


if __name__ == "__main__":
    inspect_zip(*(Path(arg) for arg in sys.argv[1:]))
