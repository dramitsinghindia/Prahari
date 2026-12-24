# prahari-cli

Developer CLI for building, validating, and publishing Prahari plugins and detection rules.

> **Status — monorepo today, not yet on PyPI.** The CLI ships from this monorepo and is fully functional today. `pip install prahari-cli` does not resolve: the upload is blocked on registry credentials, which is an account action rather than a code change. The CLI name (`prahari`) and command surface stay identical once it ships.

## Installation

```bash
# Today (from this monorepo):
git clone https://github.com/dramitsinghindia/Prahari.git
cd Prahari && pip install -e packages/prahari-cli

# Not yet on PyPI — the upload is blocked on registry credentials,
# which is an account action rather than a code change. Until then, install
# from source with the command above.
#   pipx install prahari-cli     # recommended (isolated venv)
#   pip install prahari-cli
```

## Commands

### Plugin Scaffold
```bash
prahari plugin scaffold my-enricher
prahari plugin scaffold my-connector --type connector
```

### Plugin Validate
```bash
prahari plugin validate ./my-enricher
prahari plugin validate ./my-enricher/plugin.yaml
```

### Plugin Publish
```bash
export PRAHARI_API_URL=https://api.example.com
export PRAHARI_API_KEY=sk-...
prahari plugin publish ./my-enricher
```

### Detection Validate
```bash
prahari detection validate ./detections/brute-force.yaml
```

### Key Generation
```bash
prahari keygen              # generates ~/.prahari/signing.key + signing.pub
```

## Environment Variables

| Variable | Description |
|---|---|
| `PRAHARI_API_URL` | Prahari API base URL (default: `http://localhost:8000`) |
| `PRAHARI_API_KEY` | API key for authentication |
| `PRAHARI_SIGNING_KEY` | Path to Ed25519 private key (default: `~/.prahari/signing.key`) |
