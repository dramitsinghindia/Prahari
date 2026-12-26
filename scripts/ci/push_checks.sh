#!/usr/bin/env bash
# The checks that run on every push to main, and the ones to run before one.
#
#   scripts/ci/push_checks.sh static           lint and the fast repository gates
#   scripts/ci/push_checks.sh tests [BASE]     tests for what changed since BASE
#
# `make check` runs both. push-checks.yml calls the same script, so a green run
# here and a green run there mean the same thing. The full suite, with its live
# databases and scanners, runs on pull requests.
#
# Environments are built in PUSH_CHECKS_ENV (default: .venv-checks, ignored by
# git) and reused while the lockfile they came from is unchanged.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"
ENVS="${PUSH_CHECKS_ENV:-$PWD/.venv-checks}"
PYTHON="${PYTHON:-$(command -v python3 || command -v python)}"
mkdir -p "$ENVS"

RESULTS="$(mktemp -d)"
trap 'rm -rf "$RESULTS"' EXIT

run() {
  local name="$1" id; shift
  id="$(tr -c 'A-Za-z0-9\n' '_' <<<"$name")"
  if "$@" >"$RESULTS/$id.log" 2>&1; then
    echo "  ok    $name"
  else
    { echo "  FAIL  $name"; tail -n 40 "$RESULTS/$id.log" | sed 's/^/        /'; } | tee "$RESULTS/$id.failed"
  fi
}

in_dir() { (cd "$1" && shift && "$@"); }

# Where a virtualenv keeps its executables: Scripts on Windows, bin elsewhere.
bin() { if [ -d "$ENVS/$1/Scripts" ]; then echo "$ENVS/$1/Scripts"; else echo "$ENVS/$1/bin"; fi; }

# venv NAME STAMP INSTALL... : build once per STAMP, reuse afterwards.
venv() {
  local dir="$ENVS/$1" stamp="$2"; shift 2
  if [ "$(cat "$dir/.stamp" 2>/dev/null)" != "$stamp" ]; then
    rm -rf "$dir"
    "$PYTHON" -m venv "$dir"
    "$(bin "$(basename "$dir")")/python" -m pip install --quiet --disable-pip-version-check "$@"
    echo "$stamp" >"$dir/.stamp"
  fi
}

static_checks() {
  venv static "ruff>=0.16.8,<0.17" "ruff>=0.16.8,<0.17" pyyaml
  local py ruff
  py="$(bin static)/python" ruff="$(bin static)/ruff"
  # Independent and read-only, so they run at the same time.
  run "ruff check" "$ruff" check services/ scripts/ tests/ tools/ &
  run "ruff format" "$ruff" format --check . &
  run "attribution" "$py" scripts/check_attribution.py --all &
  run "corpus figures" "$py" scripts/generate_corpus_stats.py --check &
  run "connector count" "$py" scripts/generate_connector_count.py --check &
  run "llms.txt" "$py" scripts/generate_llms_txt.py --check &
  run "marketplace index" "$py" scripts/build_marketplace.py --check &
  run "package versions" "$py" scripts/sync_package_versions.py --check &
  local gate
  for gate in check_claim_gate_matrix check_competitor_names check_repo_self_links \
    check_module_reachability check_tenant_query_predicates check_workflow_concurrency \
    check_detection_fields readme_gates; do
    run "$gate" "$py" "scripts/$gate.py" &
  done
  wait
}

test_service() {
  local svc="$1" req="$ENVS/$1.txt"
  "$PYTHON" scripts/service_requirements.py "$svc" --locked >"$req"
  venv "$svc" "$(cksum <"$req")" --no-deps -r "$req"
  run "services/$svc tests" in_dir "services/$svc" "$(bin "$svc")/python" -m pytest tests/ -q --tb=short
}

changed_tests() {
  local base="${1:-}" changed svc mod
  # A first push, or a base that is not in this clone, has nothing to compare
  # with. Everything is tested then: "could not tell" must not read as "nothing
  # changed".
  if [ -n "$base" ] && git cat-file -e "$base^{commit}" 2>/dev/null; then
    changed="$(git diff --name-only "$base"; git ls-files --others --exclude-standard)"
  else
    echo "  no usable base revision; testing everything"
    changed="$(git ls-files)"
  fi

  local ran=0
  for svc in $("$PYTHON" scripts/service_requirements.py --list); do
    if [ -d "services/$svc/tests" ] && grep -q "^services/$svc/" <<<"$changed"; then
      ran=1; test_service "$svc"
    fi
  done
  while read -r mod; do
    mod="$(dirname "$mod")"
    if grep -q "^$mod/" <<<"$changed"; then
      ran=1; run "$mod go test" in_dir "$mod" go test ./...
    fi
  done < <(git ls-files '*go.mod' ':!plans')
  if grep -qE '^(apps/web|packages/(types|ui|report-card))/|^pnpm-lock.yaml' <<<"$changed"; then
    ran=1
    run "pnpm install" pnpm install --frozen-lockfile
    run "web lint" pnpm --dir apps/web run lint
    run "web type-check" pnpm --dir apps/web run type-check
    run "web tests" pnpm --dir apps/web run test
  fi
  [ "$ran" = 1 ] || echo "  no service, Go module or console file changed; nothing to test"
}

case "${1:-}" in
  static) static_checks ;;
  tests) changed_tests "${2:-}" ;;
  *) echo "usage: $0 static | tests [BASE]" >&2; exit 2 ;;
esac

if ls "$RESULTS"/*.failed >/dev/null 2>&1; then
  echo "FAILED:"
  head -qn 1 "$RESULTS"/*.failed
  exit 1
fi
echo "All checks passed."
