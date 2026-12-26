#!/usr/bin/env python3
"""Check a running Prahari from the outside, on Windows, macOS or Linux.

    python tests/e2e/system_check/run_system_check.py

Run it from a checkout whose stack is up and has an administrator. It needs
Python and Docker only: no ``make``, no shell, no packages.

It checks that every container is healthy, every service answers, a caller
with no credential is refused, the golden pipeline passes, the API's main
reads answer, and the language model, not the rule-based fallback, triaged the
alert the pipeline raised.

What it changes: the golden pipeline adds one alert, and minting creates the
tokens it uses. Tokens are held in memory and never printed.

Exit code is 0 only when nothing failed.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
GOLDEN = REPO / "tests" / "e2e" / "golden_pipeline" / "run_golden_pipeline.py"

#: service, container port, path that answers without a credential. The same
#: list ``scripts/doctor.sh`` probes.
SERVICES = (
    ("api", 8000, "/health"),
    ("web", 3000, "/login"),
    ("ingest-worker", 8080, "/readyz"),
    ("fusion", 8003, "/health"),
    ("agents", 8084, "/health"),
    ("realtime", 4000, "/health"),
    ("connectors", 8003, "/api/v1/health"),
    ("actions", 8085, "/health"),
    ("threatintel", 8005, "/health"),
    ("qdrant", 6333, "/readyz"),
    ("litellm", 4000, "/health/liveliness"),
    ("ollama", 11434, "/api/tags"),
)

#: One read per console area. None takes a required parameter.
READS = (
    "/api/v1/health/ready",
    "/api/v1/health/pipeline",
    "/api/v1/health/audit-chain",
    "/api/v1/system/version",
    "/api/v1/alerts",
    "/api/v1/cases",
    "/api/v1/investigations",
    "/api/v1/connectors",
    "/api/v1/detection/rules",
    "/api/v1/playbooks",
    "/api/v1/marketplace",
    "/api/v1/hunts",
    "/api/v1/threat-intel/feeds",
    "/api/v1/metrics/dashboard",
    "/api/v1/metrics/funnel",
    "/api/v1/costs/dashboard",
)

_results: list[tuple[str, bool]] = []


def record(name: str, ok: bool, detail: str = "") -> bool:
    _results.append((name, ok))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}{' - ' + detail if detail else ''}", flush=True)
    return ok


def compose_command() -> list[str]:
    command = ["docker", "compose"]
    # Written by scripts/resolve_port_conflicts.py when a default port is taken.
    if (REPO / "docker-compose.ports.yml").exists():
        command += ["-f", "docker-compose.yml", "-f", "docker-compose.ports.yml"]
    return command


def compose(*args: str, timeout: int = 180) -> tuple[int, str, str]:
    try:
        done = subprocess.run(
            [*compose_command(), *args],
            cwd=REPO,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, "", type(exc).__name__
    return done.returncode, done.stdout, done.stderr


def http(url: str, *, method: str = "GET", token: str = "", body: dict | None = None, timeout: int = 60) -> tuple[int, str]:
    request = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None)
    request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")
    except (urllib.error.URLError, OSError) as exc:
        return 0, str(exc)


def parse_containers(output: str) -> list[dict]:
    """``docker compose ps --format json``: an array, or one object per line."""
    text = output.strip()
    if text.startswith("["):
        return json.loads(text)
    return [json.loads(line) for line in text.splitlines() if line.strip().startswith("{")]


def container_problem(row: dict) -> str | None:
    """Why this container is not all right, or ``None``."""
    state, health = row.get("State", ""), row.get("Health", "")
    if state == "exited" and row.get("ExitCode") == 0:
        return None  # a one-shot that did its job
    if state != "running":
        return f"{state or 'unknown'} (exit {row.get('ExitCode')})"
    return health if health in ("unhealthy", "starting") else None


def base_url(service: str, port: int) -> str | None:
    code, out, _ = compose("port", service, str(port))
    match = re.search(r":(\d+)\s*$", out.strip())
    return f"http://localhost:{match[1]}" if code == 0 and match and match[1] != "0" else None


def mint(kind: str) -> str:
    code, out, _ = compose("run", "--rm", "-T", "api", "python", "-m", f"app.scripts.mint_{kind}_token", "--quiet")
    lines = out.split()
    return lines[-1] if code == 0 and lines else ""


def triage_tier(log: str, alert_id: str) -> str | None:
    """Which path decided *alert_id*, from the agents worker's own log line."""
    tier = None
    for line in re.sub(r"\x1b\[[0-9;]*m", "", log).splitlines():
        if "auto_triage_worker.reflex_timings" in line and alert_id in line:
            match = re.search(r"\btier\"?\s*[=:]\s*[\"']?(\w+)", line)
            tier = match[1] if match else tier
    return tier


def check_containers() -> bool:
    print("\nContainers")
    code, out, err = compose("ps", "-a", "--format", "json")
    try:
        rows = parse_containers(out) if code == 0 else []
    except ValueError:
        rows = []
    if not rows:
        return record("the stack is running", False, err.strip()[-200:] or "docker compose listed no containers")
    for row in sorted(rows, key=lambda r: r.get("Service", "")):
        problem = container_problem(row)
        record(row.get("Service", "?"), problem is None, problem or "")
    return True


def check_services() -> dict[str, str]:
    print("\nServices answer")
    bases: dict[str, str] = {}
    for service, port, path in SERVICES:
        base = base_url(service, port)
        if base is None:
            record(service, False, "no published port; is it running?")
            continue
        bases[service] = base
        status, _ = http(base + path, timeout=30)
        record(service, 200 <= status < 300, f"{base}{path} HTTP {status}")
    return bases


def check_refusals(bases: dict[str, str]) -> None:
    print("\nA caller with no credential is refused")
    for service in ("api", "web"):
        if service not in bases:
            continue
        url = f"{bases[service]}/api/v1/cases"
        for method, body in (("GET", None), ("POST", {"title": "anonymous write probe"})):
            status, _ = http(url, method=method, body=body)
            record(f"{method} through {service}", status in (401, 403), f"HTTP {status}")


def check_pipeline(bases: dict[str, str], ingest_token: str, api_token: str) -> str | None:
    print("\nGolden pipeline")
    env = {
        **os.environ,
        "PYTHONIOENCODING": "utf-8",
        "PRAHARI_INGEST_TOKEN": ingest_token,
        "PRAHARI_API_TOKEN": api_token,
        "PRAHARI_API_URL": bases["api"],
        "PRAHARI_INGEST_URL": bases["ingest-worker"],
    }
    done = subprocess.run(
        [sys.executable, str(GOLDEN)], cwd=REPO, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    for line in done.stdout.splitlines():
        if "[PASS]" in line or "[FAIL]" in line:
            print("    " + line.strip().encode("ascii", "replace").decode())
    record("one real event became an alert", done.returncode == 0, "" if done.returncode == 0 else f"exit {done.returncode}")
    match = re.search(r"retrievable by id.*?([0-9a-f]{8}-[0-9a-f-]{27})", done.stdout)
    return match[1] if match else None


def check_reads(api: str, token: str) -> None:
    print("\nSigned-in reads")
    for path in READS:
        status, body = http(api + path, token=token)
        record(path, status == 200, "" if status == 200 else f"HTTP {status} {body[:160]}")


def check_triage(api: str, token: str, alert_id: str | None, wait_minutes: int) -> None:
    print("\nAI triage")
    if alert_id is None:
        record("the alert was triaged", False, "the pipeline raised no alert to triage")
        return
    print(f"  waiting up to {wait_minutes} minutes for a verdict on {alert_id} (slow without a graphics card)", flush=True)
    started = time.time()
    alert: dict = {}
    while True:
        status, body = http(f"{api}/api/v1/alerts/{alert_id}", token=token)
        alert = json.loads(body) if status == 200 else {}
        if alert.get("ai_summary") or status in (401, 403) or time.time() - started > wait_minutes * 60:
            break
        time.sleep(10)
    if not record(
        "the alert was triaged",
        bool(alert.get("ai_summary")),
        f"after {time.time() - started:.0f}s, last HTTP {status}",
    ):
        return
    summary = " ".join(str(alert["ai_summary"]).split()).encode("ascii", "replace").decode()
    print(f"    verdict={alert.get('disposition')} score={alert.get('ai_score')} status={alert.get('status')}")
    print(f"    summary: {summary[:400]}")
    # The worker writes the line that names the tier after the investigation the
    # verdict starts, which is minutes later on a slow host.
    asked = time.time()
    while True:
        _, log, _ = compose("logs", "--no-color", "--since", f"{wait_minutes + 10}m", "agents")
        tier = triage_tier(log, alert_id)
        if tier or time.time() - asked > 300:
            break
        time.sleep(10)
    detail = f"tier={tier or 'not found in the agents log'}"
    if tier in ("cached", "memory"):
        detail += "; an earlier decision was reused, so this run says nothing about the model"
    record("the language model made the decision, not the fallback", tier == "llm", detail)


def main() -> int:
    parser = argparse.ArgumentParser(description="Check a running Prahari from the outside.")
    parser.add_argument("--triage-minutes", type=int, default=15, help="how long to wait for a verdict (default 15; the token lasts 30)")
    args = parser.parse_args()

    print("Prahari system check")
    if check_containers():
        bases = check_services()
        check_refusals(bases)
        print("\nCredentials")
        api_token, ingest_token = mint("api"), mint("ingest")
        minted = record("an API token was minted", bool(api_token), "" if api_token else "is there an administrator? run bootstrap_admin")
        minted = record("an ingest token was minted", bool(ingest_token)) and minted
        if minted and {"api", "ingest-worker"} <= bases.keys():
            alert_id = check_pipeline(bases, ingest_token, api_token)
            check_reads(bases["api"], api_token)
            check_triage(bases["api"], api_token, alert_id, args.triage_minutes)

    failed = [name for name, ok in _results if not ok]
    print(f"\n{'FAIL' if failed else 'PASS'}: {len(_results) - len(failed)}/{len(_results)} checks")
    for name in failed:
        print(f"  failed: {name}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
