---
id: firewalls
title: Firewall logs
sidebar_label: Firewall logs
---

Point your firewall's syslog at Prahari. The attacks and malware it detects
become alerts; everything else is kept for searching.

| Firewall | Format to send |
|---|---|
| Cisco ASA, Cisco Firepower (FTD) | the default syslog format |
| Palo Alto (PAN-OS) | the default (CSV) format, not CEF |
| FortiGate | `default`, not CEF or CSV |
| Sophos Firewall (SFOS) | Device Standard Format |
| Check Point | Log Exporter, `syslog` format |
| OPNsense, pfSense | the default; both syslog styles work |

Suricata (EVE JSON) and Snort alerts sent to syslog are read too, whether they run
on the firewall or on a server of their own.

These were checked against recorded logs from real devices, not against a live
firewall of each kind. Any other firewall that can send CEF or LEEF also works,
through the [syslog listener](syslog-listener.md).

## What becomes an alert

| The firewall reports | In Prahari |
|---|---|
| An intrusion, malware, a command-and-control connection or a malicious site | An alert, at the firewall's own severity |
| One failed admin or VPN sign-in | Kept and searchable |
| 5 failed sign-ins for one user, or 10 from one address, within 10 minutes | A high alert |
| A connection allowed or blocked, a page visited, a setting changed | Kept and searchable |

An alert carries the source and destination address, the user, the file hash and
the web address whenever the firewall sent them.

## Set it up

**1. Create a token.** In the console open **Connectors → Universal capture
(push)**, choose the **Syslog (RFC 5424 / RFC 3164)** template and select **Mint
URL**. Copy the token; it is shown once.

**2. Add it to `.env`:**

```bash
PRAHARI_SYSLOG_TOKEN=paste-the-token-here
PRAHARI_SYSLOG_TIMEZONE=Asia/Kolkata
```

Many firewalls send their local time and do not say which zone it is in.
`PRAHARI_SYSLOG_TIMEZONE` tells Prahari; without it, events from a firewall set
to Indian time appear 5½ hours in the future. A firewall that does state its
zone is read correctly either way.

**3. Start with the syslog port open:**

```bash
docker compose -f docker-compose.yml -f infra/compose/docker-compose.syslog.yml up -d
```

Use both files every time you start Prahari, or the port closes again.

**4. Point the firewall at it.** Send syslog to the Prahari server's address,
port **5514**, over UDP or TCP. If your firewall can only use port 514, add
`PRAHARI_SYSLOG_PORT=514` to `.env`.

- **Cisco ASA**: `logging enable`, `logging timestamp`, `logging trap informational`,
  `logging host inside 10.0.0.20 udp/5514`. `logging device-id hostname` puts the
  firewall's name on every event.
- **Cisco Firepower**: in the management center, add the server as a syslog alert
  and turn on syslog for the access control policy's connection, intrusion, file
  and malware events.
- **Palo Alto**: Device → Server Profiles → Syslog, then a Log Forwarding profile
  covering Traffic and Threat, attached to your security rules.
- **FortiGate**: `config log syslogd setting`, `set status enable`,
  `set server 10.0.0.20`, `set port 5514`, `set format default`.
- **Sophos Firewall**: System services → Log settings → Add. Choose Device
  Standard Format, then tick the log types to send.
- **Check Point**: `cp_log_export add name prahari target-server 10.0.0.20
  target-port 5514 protocol udp format syslog`, then `cp_log_export restart`.
- **OPNsense**: System → Settings → Logging → Remote.
- **pfSense**: Status → System Logs → Settings → Remote Logging. For Snort or
  Suricata alerts, also turn on sending alerts to the system log in that package.

Menus move between versions; your firewall's own manual is the authority.

**5. Check it arrived.** `http://localhost:8081/readyz` on the Prahari server
shows how many messages the `syslog` listener has received.

## Keep the port private

Syslog has no password, so anyone who can reach the port can write events into
Prahari. Allow only your firewalls to it, and never open it to the internet.
Docker's published ports bypass some host firewalls, so also set
`PRAHARI_SYSLOG_BIND_ADDR` to the server's internal address.

## Limits

- Logs only. Prahari does not change your firewall's rules from here.
- A Cisco event sent with the word `*****` in place of the user name has that
  setting on the device (`no logging hide username` shows it).
- DHCP, DNS and other service messages from OPNsense and pfSense are kept as
  ordinary syslog.
- The sender's own network address is not recorded, so a device that leaves
  its name out of its messages, as pfSense does by default, shows no host.
