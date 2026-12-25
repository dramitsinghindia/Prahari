# Live demo at `prahari.example.com` — uptime, fallbacks, and how to revive it

No public demo is running. `prahari.example.com` stands for the domain you would
use to run one: a real Prahari instance on Fly.io, fronted by a Cloudflare Tunnel. Treat it
as best-effort.

## If `prahari.example.com` is down right now

**Always-on fallback:** open the repo in
[GitHub Codespaces](https://codespaces.new/dramitsinghindia/Prahari?quickstart=1).
The devcontainer at [`.devcontainer/devcontainer.json`](../../.devcontainer/devcontainer.json)
will bring up Node 22, Python 3.11, Go 1.26, Docker-in-Docker, and the
GitHub CLI for you. Then:

```bash
pnpm prahari:demo --no-open
```

Click the forwarded port `3000` in the **Ports** panel when prompted —
that's the Prahari console.

If you have Docker locally, the same one-liner works on your machine:

```bash
git clone https://github.com/dramitsinghindia/Prahari && cd Prahari && pnpm prahari:demo
```

## What "down" usually means

In rough order of likelihood:

1. **Fly.io machine went to sleep.** The smallest paid plan can scale to
   zero when idle. First request after sleep is ~30 s slow as the
   machine warms up — wait, then refresh.
2. **The `release_command` (migrations + seed) failed on the latest
   deploy.** Common after a schema migration. Maintainers will roll back
   or hotfix.
3. **Cloudflare Tunnel reconnect.** The tunnel agent occasionally needs
   a restart after a Cloudflare control-plane refresh.
4. **The maintainer's free Fly.io minutes ran out.** Should be rare, but
   not impossible.

## Bringing it back (for maintainers)

You'll need:

- Fly CLI installed (`flyctl auth login` against the Prahari org)
- Cloudflare API token with `Tunnel:Edit` for the `prahari.example.com` zone

Then:

```bash
# 1. Check Fly state
flyctl status -a prahari-api
flyctl status -a prahari-agents
flyctl status -a prahari-web
flyctl status -a prahari-realtime

# 2. Look at the release_command output of the most recent deploy
flyctl releases -a prahari-api | head
flyctl logs -a prahari-api | tail -200

# 3. If it's just sleeping, wake it
flyctl machine start --select -a prahari-api
flyctl machine start --select -a prahari-agents
flyctl machine start --select -a prahari-web
flyctl machine start --select -a prahari-realtime

# 4. If migrations / seed failed, redeploy from main
git checkout main
git pull --rebase origin main
./infra/fly/fly-demo-deploy.sh

# 5. Cloudflare Tunnel: only if DNS / TLS regressed
cloudflared tunnel info prahari
cloudflared tunnel route dns prahari prahari.example.com
```

The deploy script ([`infra/fly/fly-demo-deploy.sh`](../../infra/fly/fly-demo-deploy.sh))
is idempotent — re-running is safe. It runs migrations and the demo
seed (`python -m app.scripts.seed_demo`) as the release_command, so
the `INC-RT-001` LockBit case is always present after a successful
deploy.

## After the deploy: customer-journey checklist

Broken items are repeatedly found only after a deploy, so after every
deploy to `prahari.example.com`, walk the journey:

- [ ] Landing page (`/`) renders without console errors.
- [ ] CTAs ("Try the demo", "Run on Fly.io", "Run on Render") all
      resolve.
- [ ] Sign-in button lands on `/dashboard` (deprecated `/signup` should
      redirect there — not 404).
- [ ] `/dashboard` loads the demo with real `/metrics` data and an
      active investigation.
- [ ] `/cases/INC-RT-001` opens with the Investigation Ledger populated
      (this is the canonical screencast path).
- [ ] At least one alert in `/alerts` and at least one hunt in `/hunt`
      load.
- [ ] `/docs` (Docusaurus) and `/papers/*` render.
- [ ] Footer links resolve.

Any broken link in this checklist is a `prahari.example.com` deploy regression
and should be fixed before declaring the deploy done.

## When the demo will move to a paid SLA

If demand for an always-on hosted demo gets significant enough to
warrant funding it, the funding model lives in
[`.github/FUNDING.yml`](../../.github/FUNDING.yml). Until then, this file is
the operations runbook.
