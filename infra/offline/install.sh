#!/bin/sh
# Install or upgrade Prahari from this folder. Contacts no network.
set -eu

KIT=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
DIR=/opt/prahari
YES=''
while [ $# -gt 0 ]; do
  case "$1" in
    --dir) DIR=${2:?--dir needs a path}; shift 2 ;;
    --yes) YES=1; shift ;;
    *) echo "usage: $0 [--dir /opt/prahari] [--yes]" >&2; exit 2 ;;
  esac
done

say() { printf '\n==> %s\n' "$*"; }
die() { printf '\nSTOPPED: %s\n' "$*" >&2; exit 1; }
kit() { sed -n "s/^$1=//p" "$KIT/kit.env"; }
setting() { sed -n "s/^$1=//p" "$DIR/.env" 2>/dev/null | tail -n 1; }
# Replace a setting in .env, or add it. Values here never hold a newline.
put() {
  (umask 077; : >"$DIR/.env.new")
  KEY=$1 VALUE=$2 awk 'BEGIN { k = ENVIRON["KEY"]; v = ENVIRON["VALUE"] }
    index($0, k "=") == 1 { if (!done) print k "=" v; done = 1; next } { print }
    END { if (!done) print k "=" v }' "$DIR/.env" >"$DIR/.env.new"
  cat "$DIR/.env.new" >"$DIR/.env"; rm -f "$DIR/.env.new"
}
compose() {
  (cd "$DIR" && if [ -f docker-compose.ports.yml ]; then
    docker compose -f docker-compose.yml -f docker-compose.ports.yml "$@"
  else docker compose "$@"; fi)
}

VERSION=$(kit VERSION); MODEL=$(kit MODEL); PROFILE=$(kit PROFILE); HELPER=$(kit HELPER_IMAGE)

say "Checking this computer"
command -v docker >/dev/null || die "Docker is not installed. Install it from your Linux distribution's media first."
docker info >/dev/null 2>&1 || die "Docker is not running, or this user may not use it. Try again with sudo."
docker compose version >/dev/null 2>&1 || die "the 'docker compose' command is missing. Install the Docker Compose plugin."
os=$(docker version --format '{{.Server.Os}}/{{.Server.Arch}}')
[ "$os" = "$(kit PLATFORM)" ] || die "this kit is for $(kit PLATFORM) and this computer is $os."
memory=$(docker info --format '{{.MemTotal}}')
[ "$memory" -ge 11000000000 ] || echo "    Docker has $((memory / 1000000000)) GB of memory. Prahari needs 12, or 8 with the Qwen3 model."
mkdir -p "$DIR" || die "cannot create $DIR. Try again with sudo, or choose a folder with --dir."
[ "$(df -Pk "$DIR" | awk 'NR==2 {print $4}')" -ge 5000000 ] || die "$DIR needs 5 GB of free space."
root=$(docker info --format '{{.DockerRootDir}}')
room=30; [ ! -f "$DIR/.env" ] || room=20
# A second try after a failure has the images already.
if ! docker image inspect "$HELPER" >/dev/null 2>&1 && [ -d "$root" ] &&
  [ "$(df -Pk "$root" | awk 'NR==2 {print $4}')" -lt "${room}000000" ]; then
  die "$root, where Docker keeps its data, needs $room GB of free space."
fi

say "Checking the files (a minute or two)"
(cd "$KIT" && sha256sum -c --quiet SHA256SUMS) || die "a file is damaged or was changed. Copy the kit again."
echo "    Fingerprint: $(sha256sum "$KIT/SHA256SUMS" | cut -d' ' -f1)"
echo "    It must match the one written down when the kit was built."
if [ -z "$YES" ]; then
  printf '    Does it match? Type yes to continue: '
  read -r answer; [ "$answer" = yes ] || die "nothing was installed."
fi

say "Loading the programs (several minutes)"
gzip -dc "$KIT/images.tar.gz" | docker load >/dev/null || die "Docker could not load the images."

UPGRADE=''
if [ -f "$DIR/.env" ]; then
  UPGRADE=1
  say "Upgrading $DIR from $(setting PRAHARI_VERSION) to $VERSION"
  compose up -d --pull never --no-build postgres >/dev/null 2>&1 || die "the database did not start, so it was not backed up."
  i=0
  until compose exec -T postgres pg_isready -h 127.0.0.1 -U prahari -d prahari >/dev/null 2>&1; do
    i=$((i + 1)); [ $i -lt 60 ] || die "the database did not answer, so it was not backed up."; sleep 2
  done
  mkdir -p "$DIR/backups"; chmod 700 "$DIR/backups"
  dump="$DIR/backups/before-$VERSION-$(date -u +%Y%m%dT%H%M%SZ).sql"
  compose exec -T postgres pg_dump -U prahari -d prahari >"$dump" && [ -s "$dump" ] || die "the database backup failed. Nothing was changed."
  cp -p "$DIR/.env" "$dump.env"
  echo "    Database and settings saved in $DIR/backups"
fi

say "Copying Prahari to $DIR"
tar -xzf "$KIT/prahari.tar.gz" -C "$DIR"
cp "$KIT"/data/*.json "$DIR/infra/offline-data/"
chmod 644 "$DIR"/infra/offline-data/*.json
# Python comes from Prahari's own image, so this computer does not need it.
docker run --rm --network none --user "$(id -u):$(id -g)" -v "$DIR:/work" -w /work -e PRAHARI_REPO_ROOT=/work --entrypoint python "$HELPER" \
  scripts/ensure_env.py || die "the settings file could not be written."
put PRAHARI_VERSION "$VERSION"
put PRAHARI_PULL_POLICY never
put PRAHARI_AIRGAPPED true
put CISA_KEV_URL file:///app/offline/known_exploited_vulnerabilities.json
put PRAHARI_ATTCK_DATA_PATH /app/offline/enterprise-attack.json
# Everything Prahari can reach here is on this site's own network.
put PRAHARI_SSRF_ALLOW_PRIVATE 1
if [ -n "$MODEL" ]; then put PRAHARI_LLM_LOCAL_MODEL "$MODEL"; fi
if [ -n "$PROFILE" ]; then
  put COMPOSE_PROFILES "$PROFILE"; put PRAHARI_LAKE_WRITER_ENABLED true; put PRAHARI_GRAPH_ENABLED true
fi

if [ -n "$MODEL" ]; then
  say "Copying the AI model"
  compose run --rm --no-deps -T --pull never --entrypoint tar ollama -C /root/.ollama -xf - <"$KIT/model.tar" >/dev/null ||
    die "the AI model could not be copied."
fi

if [ -n "$UPGRADE" ]; then
  say "Updating the database"
  compose run --rm -T --pull never api python -m app.scripts.run_migrations || die "the database update failed. The backup is $dump"
elif command -v python3 >/dev/null; then
  (cd "$DIR" && python3 scripts/resolve_port_conflicts.py) || true
fi

say "Starting Prahari"
compose up -d --pull never --no-build || die "a service did not start. The message above says which."
i=0
while :; do
  state=$(compose ps -a --format '{{.Service}}|{{.State}}|{{.Health}}|{{.ExitCode}}')
  broken=$(echo "$state" | awk -F'|' '($2=="exited"&&$4!="0")||$2=="dead"||$3=="unhealthy"{print $1}' | tr '\n' ' ')
  [ -z "$broken" ] || die "not running: $broken. See why with: cd $DIR && docker compose logs $broken"
  echo "$state" | awk -F'|' '$3=="starting"||$2=="created"||$2=="restarting"{f=1} END{exit !f}' || break
  i=$((i + 1)); [ $i -lt 100 ] || die "still starting after five minutes. Check with: cd $DIR && docker compose ps"
  sleep 3
done
compose run --rm -T --pull never api python -m app.scripts.bootstrap_admin || die "Prahari runs, but the administrator was not created."

console=$(setting PRAHARI_CONSOLE_URL)
say "Prahari $VERSION is running at ${console:-http://localhost:3000}"
if [ -n "$MODEL" ]; then echo "    The AI model loads in the background; the first answers can take a few minutes."; fi
echo "    To open it from other computers, see $DIR/apps/docs/docs/operations/offline-install.md"
