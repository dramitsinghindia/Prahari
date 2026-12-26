# Reference data for a site without internet

Normally empty. The offline installer puts two public files here, and the
`threatintel` and `ingest` services read them instead of downloading:

| File | From | Used for |
|---|---|---|
| `known_exploited_vulnerabilities.json` | CISA | The threat-intelligence page and patch priorities |
| `enterprise-attack.json` | MITRE | Names and tactics for ATT&CK techniques |

To refresh them, replace the files and restart the two services. They are read
only when `.env` says so; see `apps/docs/docs/operations/offline-install.md`.
