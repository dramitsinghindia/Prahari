#!/usr/bin/env python3
"""Build one folder that installs Prahari on a computer with no internet.

Run it on a computer that has internet and Docker, from a checkout of the release
to be packaged:

    python scripts/build_offline_kit.py

It writes ``prahari-offline-<version>/`` holding every container image, the AI
model, the source of this release, the two public reference files the product
would otherwise download, an installer for Linux and for Windows, and a checksum
of each. Carry the folder across; ``install.sh`` or ``install.ps1`` inside it does
the rest and never contacts a network.

Only the Python standard library and Docker are needed. A model that a running
Prahari already downloaded is copied from it.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
from collections import deque
from collections.abc import Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import IO, Any

ROOT = Path(__file__).resolve().parent.parent
INSTALLERS = ROOT / "infra" / "offline"
DEFAULT_MODEL = "gemma4:e4b-it-q4_K_M"
#: File name -> addresses to try, the publisher's own first.
DATA = {
    "known_exploited_vulnerabilities.json": (
        "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json",
        "https://raw.githubusercontent.com/cisagov/kev-data/develop/known_exploited_vulnerabilities.json",
    ),
    "enterprise-attack.json": ("https://raw.githubusercontent.com/mitre/cti/master/enterprise-attack/enterprise-attack.json",),
}
_CHUNK = 8 * 1024 * 1024
_MODEL_CONTAINER = "prahari-offline-model"


def run(*command: str, env: dict[str, str] | None = None) -> str:
    """Run a command and return its output, or stop with what it said."""
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", cwd=ROOT, env=env)  # noqa: S603
    if result.returncode:
        raise SystemExit(f"\nFAILED: {' '.join(command)}\n{result.stderr.strip()}")
    return result.stdout


def compose_images(version: str, full: bool) -> list[str]:
    """Every image the stack starts, first-party ones at this release's tag."""
    command = ["docker", "compose", "-f", "docker-compose.yml", *(["--profile", "full"] if full else []), "config", "--images"]
    return sorted(set(run(*command, env={**os.environ, "PRAHARI_VERSION": version}).split()))


def compress(source: IO[bytes], target: Path) -> None:
    """Gzip on every core. Concatenated gzip members are one valid gzip file."""
    workers = os.cpu_count() or 2
    with ThreadPoolExecutor(workers) as pool, target.open("wb") as out:
        pending: deque[Future[bytes]] = deque()
        while chunk := source.read(_CHUNK):
            pending.append(pool.submit(gzip.compress, chunk, 1, mtime=0))
            if len(pending) > workers * 2:
                out.write(pending.popleft().result())
        for done in pending:
            out.write(done.result())


def save_images(images: list[str], platform: str, target: Path) -> None:
    for number, image in enumerate(images, 1):
        print(f"  [{number}/{len(images)}] {image}", flush=True)
        # A release tag never changes, so one already here is the one wanted.
        local = subprocess.run(["docker", "image", "inspect", "-f", "{{.Os}}/{{.Architecture}}", image], capture_output=True, text=True)  # noqa: S603, S607
        if local.stdout.strip() != platform:
            run("docker", "pull", "--quiet", "--platform", platform, image)
    print("  packing (several minutes)", flush=True)
    with subprocess.Popen(["docker", "save", *images], stdout=subprocess.PIPE) as process:  # noqa: S603, S607
        assert process.stdout is not None
        compress(process.stdout, target)
    if process.returncode:
        raise SystemExit("FAILED: docker save")


def model_manifest(model: str) -> str:
    """Where Ollama keeps a model's manifest."""
    name, _, tag = model.partition(":")
    name = name if "/" in name else f"library/{name}"
    return f"models/manifests/registry.ollama.ai/{name}/{tag or 'latest'}"


def model_files(manifest: dict[str, Any]) -> list[str]:
    digests = [manifest["config"]["digest"], *(layer["digest"] for layer in manifest["layers"])]
    return [f"models/blobs/{digest.replace(':', '-')}" for digest in dict.fromkeys(digests)]


def _has_model(container: str, model: str) -> bool:
    return subprocess.run(["docker", "exec", container, "ollama", "show", model], capture_output=True).returncode == 0  # noqa: S603, S607


def save_model(model: str, ollama_image: str, target: Path) -> None:
    """Copy one model out of Ollama, from a running Prahari when it has it."""
    container = "prahari-ollama"
    started = not _has_model(container, model)
    if started:
        container = _MODEL_CONTAINER
        subprocess.run(["docker", "rm", "-f", "-v", container], capture_output=True)  # noqa: S603, S607
        run("docker", "run", "-d", "--name", container, ollama_image)
        for _ in range(60):
            if subprocess.run(["docker", "exec", container, "ollama", "list"], capture_output=True).returncode == 0:  # noqa: S603, S607
                break
            time.sleep(1)
        print(f"  downloading {model}", flush=True)
        if subprocess.run(["docker", "exec", container, "ollama", "pull", model]).returncode:  # noqa: S603, S607
            raise SystemExit(f"FAILED: could not download {model}")
    else:
        print(f"  {model} copied from the running Prahari", flush=True)
    try:
        manifest_path = model_manifest(model)
        manifest = json.loads(run("docker", "exec", container, "cat", f"/root/.ollama/{manifest_path}"))
        with target.open("wb") as out:
            command = ["docker", "exec", container, "tar", "-C", "/root/.ollama", "-cf", "-", manifest_path, *model_files(manifest)]
            if subprocess.run(command, stdout=out).returncode:  # noqa: S603
                raise SystemExit("FAILED: could not copy the model")
    finally:
        if started:
            subprocess.run(["docker", "rm", "-f", "-v", container], capture_output=True)  # noqa: S603, S607


def save_data(folder: Path) -> None:
    folder.mkdir()
    for name, addresses in DATA.items():
        for address in addresses:
            try:
                request = urllib.request.Request(address, headers={"User-Agent": "Prahari/1.0"})  # noqa: S310
                with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310
                    body = response.read()
                json.loads(body)
            except (OSError, ValueError) as exc:
                print(f"  {name}: {address.split('/')[2]} did not answer ({exc})")
                continue
            (folder / name).write_bytes(body)
            print(f"  {name}")
            break
        else:
            raise SystemExit(f"FAILED: {name} could not be downloaded")


def digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def files_in(kit: Path) -> Iterator[Path]:
    return (path for path in sorted(kit.rglob("*")) if path.is_file() and path.name != "SHA256SUMS")


def write_checksums(kit: Path) -> str:
    """Write SHA256SUMS and return its own digest, which vouches for all the rest."""
    lines = [f"{digest(path)}  {path.relative_to(kit).as_posix()}\n" for path in files_in(kit)]
    (kit / "SHA256SUMS").write_bytes("".join(lines).encode())
    return digest(kit / "SHA256SUMS")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build a folder that installs Prahari without internet.")
    parser.add_argument("--output", type=Path, default=Path.cwd(), help="where to create the kit's folder (default: here)")
    parser.add_argument(
        "--model", default=os.environ.get("PRAHARI_LLM_LOCAL_MODEL") or DEFAULT_MODEL, help=f"AI model (default: {DEFAULT_MODEL})"
    )
    parser.add_argument("--no-model", action="store_true", help="leave the AI model out; triage then uses fixed rules")
    parser.add_argument("--full", action="store_true", help="include the services of the full profile")
    parser.add_argument("--platform", default="linux/amd64", help="the target's Docker platform (default: linux/amd64)")
    parser.add_argument("--version", default=None, help="image tag to package (default: this checkout's release)")
    args = parser.parse_args(argv)

    version = args.version or "v" + (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    kit = args.output.resolve() / f"prahari-offline-{version}"
    if kit.exists():
        raise SystemExit(f"{kit} already exists; delete it or choose another --output")
    images = compose_images(version, args.full)
    needed = 30 if args.full else 25
    free = shutil.disk_usage(args.output).free / 1e9
    if free < needed:
        raise SystemExit(f"{args.output} has {free:.0f} GB free; building needs about {needed} GB")
    kit.mkdir(parents=True)

    print(f"Prahari {version} for {args.platform}\n\n1/4 Container images")
    save_images(images, args.platform, kit / "images.tar.gz")
    print("\n2/4 AI model")
    if args.no_model:
        print("  left out")
    else:
        save_model(args.model, next(image for image in images if image.startswith("ollama/")), kit / "model.tar")
    print("\n3/4 Reference data")
    save_data(kit / "data")
    print("\n4/4 Source, installer and checksums")
    run("git", "archive", "--format=tar.gz", f"--output={kit / 'prahari.tar.gz'}", "HEAD")
    with tarfile.open(kit / "prahari.tar.gz") as source:
        packaged = "v" + (source.extractfile("VERSION") or sys.exit("no VERSION")).read().decode().strip()
    if packaged != version:
        print(f"  NOTE: the source is {packaged} and the images are {version}")
    for name in ("install.sh", "install.ps1", "README.txt"):
        text = (INSTALLERS / name).read_text(encoding="utf-8").replace("\r\n", "\n")
        # Windows PowerShell and Notepad want their own line ends; sh cannot have them.
        (kit / name).write_bytes((text if name == "install.sh" else text.replace("\n", "\r\n")).encode())
    (kit / "install.sh").chmod(0o755)
    settings = {
        "VERSION": version,
        "PLATFORM": args.platform,
        "MODEL": "" if args.no_model else args.model,
        "PROFILE": "full" if args.full else "",
        "HELPER_IMAGE": next(image for image in images if "/prahari-core-api:" in image),
        "COMMIT": run("git", "rev-parse", "HEAD").strip(),
        "BUILT": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    (kit / "kit.env").write_bytes("".join(f"{key}={value}\n" for key, value in settings.items()).encode())
    fingerprint = write_checksums(kit)

    size = sum(path.stat().st_size for path in files_in(kit)) / 1e9
    print(f"\nReady: {kit} ({size:.1f} GB)")
    print("Copy the whole folder. A drive formatted FAT32 cannot hold it; use exFAT or NTFS.")
    print(f"\nFingerprint: {fingerprint}")
    print("Write it down and carry it separately. The installer shows the same one if nothing changed on the way.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
