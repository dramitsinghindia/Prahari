"""Published packages carry the release's version."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import sync_package_versions as versions  # noqa: E402


def _tree(root: Path) -> None:
    files = {
        "VERSION": "9.8.7\n",
        ".github/release-packages.yml": "packages:\n  - {name: a, directory: js}\n  - {name: b, directory: py}\n",
        "js/package.json": '{\n  "name": "a",\n  "version": "0.1.0",\n  "dependencies": {\n    "version": "0.1.0"\n  }\n}\n',
        "js/src/version.ts": 'export const VERSION = "0.1.0";\n',
        "py/pyproject.toml": '[project]\nversion = "0.1.0"\n\n[tool.x]\ntarget-version = "py311"\n',
        "py/src/pkg/__init__.py": '__version__ = "0.1.0"\n',
    }
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)


def test_every_place_a_version_is_kept_is_moved(tmp_path) -> None:
    _tree(tmp_path)
    assert versions.main(["--check", "--root", str(tmp_path)]) == 1
    assert '"0.1.0"' in (tmp_path / "js/src/version.ts").read_text(), "--check must not write"
    assert versions.main(["--root", str(tmp_path)]) == 0
    package = json.loads((tmp_path / "js/package.json").read_text())
    assert package["version"] == "9.8.7"
    assert package["dependencies"]["version"] == "0.1.0"
    assert 'version = "9.8.7"' in (tmp_path / "py/pyproject.toml").read_text()
    assert "9.8.7" in (tmp_path / "js/src/version.ts").read_text()
    assert "9.8.7" in (tmp_path / "py/src/pkg/__init__.py").read_text()
    assert versions.main(["--check", "--root", str(tmp_path)]) == 0


def test_the_packages_in_this_tree_match() -> None:
    assert versions.sync(ROOT, write=False) == []


def test_a_package_the_release_builds_reaches_the_release_page() -> None:
    jobs = yaml.safe_load((ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8"))["jobs"]
    for name in ("npm-publish", "pypi-publish"):
        names = [step.get("with", {}).get("name", "") for step in jobs[name]["steps"]]
        assert any(value.startswith("package.") for value in names), name
        assert name in jobs["package-assets"]["needs"]
