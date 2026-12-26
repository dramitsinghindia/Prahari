---
title: Install without internet
sidebar_label: Install without internet
sidebar_position: 5
description: Build one folder on a connected computer and install or upgrade Prahari from it on a site with no internet.
---

# Install without internet

For a site that has no internet at all. You build one folder on a computer that is
connected, carry it across, and run the installer inside it. The installer contacts
no network, and neither does Prahari afterwards.

The folder holds every program, the AI model, this release's source code, CISA's
list of exploited vulnerabilities and MITRE's ATT&CK data.

## 1. Build the folder

On a connected computer with Docker, Git and Python 3.11 or newer, and 45 GB of
free disk (25 GB where the folder goes, the rest for Docker):

```bash
git clone https://github.com/dramitsinghindia/Prahari.git
```

```bash
cd Prahari
```

```bash
python3 scripts/build_offline_kit.py --output ..
```

On Windows type `python` instead of `python3`.

| Option | Effect | Size |
|---|---|---|
| none | The default model, Gemma 4 | about 13 GB |
| `--model qwen3:4b-instruct-2507-q4_K_M` | For a target with only 8 GB of memory for Docker | about 9 GB |
| `--no-model` | No AI. Alerts are still raised, and triage follows fixed rules | about 6.5 GB |
| `--full` | Adds the services of the `full` profile | about 2 GB more |

It packages the release your copy of the source is on. To choose another, run
`git checkout v25.2.0`, with the version you want, first.

At the end it prints a **fingerprint**. Write it down and carry it separately from
the folder: it is how the other side knows nothing changed on the way.

## 2. Carry it across

Copy the whole folder to a drive formatted as exFAT or NTFS. FAT32 cannot hold files
this large.

## 3. Install

The target needs 64-bit Linux, or Windows with Docker Desktop, and Docker 24 or newer
with `docker compose`. Install Docker from your operating system's own media; the
folder does not contain it. Allow 12 GB of memory for Docker, or 8 GB with Qwen3, and
35 GB of disk.

**Linux**

```bash
sudo ./install.sh
```

**Windows**, in PowerShell inside the folder:

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

It checks every file, shows the fingerprint and waits for you to confirm that it
matches yours. About three minutes later it prints the console's address and the
administrator's password. The password is shown once.

It installs to `/opt/prahari` or `C:\prahari`. To choose another place use
`--dir /srv/prahari` or `-Dir D:\prahari`.

## Open it from other computers

The console answers only on its own computer until you say otherwise. In `.env`, in
the installed folder, set:

```bash
PRAHARI_CONSOLE_BIND_ADDR=0.0.0.0
PRAHARI_CONSOLE_URL=http://10.0.0.20:3000
```

with the computer's own address, then run `docker compose up -d` there. Before anyone
relies on it, put HTTPS in front: see [single host](../deployment/single-host.md).

To receive firewall logs, see [firewall logs](../connectors/firewalls.md). Its
commands work without internet.

## Upgrade

Build a folder from the newer release and run its installer the same way. It finds the
existing installation, backs up the database and settings to `backups`, and keeps your
data. If the backup fails, it changes nothing.

Do this at least monthly even without new features you need. It is also how the
vulnerability list and the detection rules are brought up to date.

To refresh only the vulnerability list and ATT&CK data, replace the two files in
`infra/offline-data`, then run `docker compose restart threatintel ingest-worker agents`.

## What the installer changes

It writes these to `.env`, so they still hold after you edit other settings:

| Setting | Effect |
|---|---|
| `PRAHARI_AIRGAPPED=true` | Public feeds and hosted AI are refused |
| `PRAHARI_PULL_POLICY=never` | Docker never looks for a newer image |
| `PRAHARI_VERSION` | Exactly the version in the folder |
| `PRAHARI_SSRF_ALLOW_PRIVATE=1` | Connectors may reach servers on your own network |

Installed this way on a computer that recorded every name looked up, Prahari asked
for none outside itself.

## Good to know

- Email, chat and cloud connectors need a server they can reach. Those on your own
  network work; cloud ones do not.
- If the folder goes to another organisation you are distributing the programs in it,
  including the AI model. Check their licences first. Prahari's own source is in the
  folder, as its licence requires.
- The folder is for ordinary Intel and AMD computers. For ARM add
  `--platform linux/arm64`; that has not been tested.
