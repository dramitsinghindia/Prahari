#!/usr/bin/env python3
"""Give every published package the version in ``VERSION``.

A registry accepts each version once. While the packages kept numbers of their
own, nobody moved them and every release rebuilt the same ``0.1.0``, which npm and
PyPI would have refused from the second release on.

The packages are the ones ``.github/release-packages.yml`` lists. Each keeps its
number in a manifest and, for some, in a source file its users can read; both are
written.

    python3 scripts/sync_package_versions.py           # write
    python3 scripts/sync_package_versions.py --check   # fail when one is behind
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Iterator
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
_VERSION = r"[0-9][0-9A-Za-z.+-]*"
_MANIFESTS = {
    "package.json": re.compile(rf'(?m)^(  "version": "){_VERSION}(")'),
    "pyproject.toml": re.compile(rf'(?m)^(version = "){_VERSION}(")'),
}
_SOURCES = {
    "src/version.ts": re.compile(rf'(?m)^(export const VERSION = "){_VERSION}(")'),
    # The MCP registry's manifest names the server's version and its package's.
    "server.json": re.compile(rf'(?m)^( +"version": "){_VERSION}(")'),
    "src/*/__init__.py": re.compile(rf'(?m)^(__version__ = "){_VERSION}(")'),
}


def places(root: Path) -> Iterator[tuple[Path, re.Pattern[str]]]:
    """Every file holding a package's version, and how it is written there."""
    declared = yaml.safe_load((root / ".github/release-packages.yml").read_text(encoding="utf-8"))["packages"]
    for package in declared:
        folder = root / package["directory"]
        manifest = next(name for name in _MANIFESTS if (folder / name).is_file())
        yield folder / manifest, _MANIFESTS[manifest]
        for glob, pattern in _SOURCES.items():
            for path in sorted(folder.glob(glob)):
                if pattern.search(path.read_text(encoding="utf-8")):
                    yield path, pattern


def sync(root: Path, *, write: bool) -> list[str]:
    """Return the files that were behind, after correcting them when ``write``."""
    version = (root / "VERSION").read_text(encoding="utf-8").strip()
    behind = []
    for path, pattern in places(root):
        text = path.read_text(encoding="utf-8")
        updated, found = pattern.subn(rf"\g<1>{version}\g<2>", text)
        if not found:
            raise SystemExit(f"{path.relative_to(root)} has no version this script can read")
        if updated != text:
            behind.append(path.relative_to(root).as_posix())
            if write:
                path.write_text(updated, encoding="utf-8")
    return behind


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Give every published package the version in VERSION.")
    parser.add_argument("--check", action="store_true", help="write nothing; fail when a package is behind")
    parser.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    behind = sync(args.root, write=not args.check)
    if args.check and behind:
        print("package versions: FAIL - these do not match VERSION:")
        print("".join(f"  {path}\n" for path in behind) + "Run python3 scripts/sync_package_versions.py")
        return 1
    print(f"package versions: {'OK' if not behind else 'updated ' + ', '.join(behind)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
