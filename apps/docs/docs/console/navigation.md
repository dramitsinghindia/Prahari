---
sidebar_position: 0
title: Finding your way around
description: What each page of the console is for, how the menu is grouped, and where to find a page by its old name.
---

# Finding your way around

The menu groups pages by what you are doing. **Overview** and **Respond** start
open because an analyst uses them all day. Select any other heading to open it;
your choice is remembered in that browser, and the group holding the current
page is always open.

Point at an item to read what it does. The button at the foot of the menu
shrinks it to icons.

![The dashboard, with the menu as it first opens](/img/console/dashboard.png)

## The pages

| Group | Page | What it is for |
| --- | --- | --- |
| Overview | Dashboard | What is happening right now |
| | [System Health](./operations-dashboard) | Whether events are arriving and being processed |
| | Performance Trends | Response speed, false alarms and AI cost over time |
| Respond | [Work Queue](./queue) | What to work on next, most urgent first |
| | Alerts | Every alert, by user, device or list |
| | Cases | Alerts grouped into one investigation |
| | Attack Stories | Alerts linked across devices and days |
| | AI Copilot | Questions in plain English |
| | Shift Handover | Open work passed to the next team |
| Investigate | Threat Hunting | Ask a question, save it, run it on a schedule |
| | Search All Data | Events, identities, configuration and threat data |
| | [Search Your SIEMs](./federated-search) | One search across every SIEM you have connected |
| | Attack Graph | How users, devices and techniques connect |
| | Threat Intelligence | Look up a suspicious address, domain or file |
| Detection | Detection Rules | Write rules and switch them on or off |
| | [Rule Library](./rule-library) | Browse and install ready-made rules |
| | [Noisy Rules](./rule-tuning) | Rules that raise too many false alarms |
| | MITRE Coverage | Which attack techniques your rules cover |
| | Weak Coverage | Techniques with the fewest active rules. It lists only techniques at least one rule names |
| | Attack Simulation | Safe attack tests and drills |
| | [AI Accuracy Check](../evaluation/replay) | Compare the AI with your analysts' past decisions |
| Watch | Access Review | Permissions people hold, and whether they use them |
| | File Changes | Changes to files that should not change |
| | Decoy Traps | Fake credentials that alert when used |
| | AI Tools in Use | AI apps, agents and keys seen in your estate |
| Automate & connect | Connectors | Bring in data from your security tools |
| | Response Playbooks | Steps to run when something happens |
| | Marketplace | Ready-made rules, playbooks and plugins |
| Reports | Weekly Report | A summary for management, to print or save as PDF |
| | Response Targets | Whether you respond within your SLA |
| | Compliance | Controls and evidence for SOC 2, ISO 27001 and others |
| | Costs | What the AI and the platform cost to run |
| | Audit Log | Who did what in Prahari, and when |
| Administration | Setup Guide | Get this deployment ready to use |
| | [Users](./users-administration) | Members and their roles. Administrators only |
| | Roles & Permissions | What each role may do |
| | Two-Step Login | A second check when signing in |
| | Managed Customers | The organisations you look after. Shown only to a tenant that manages others |
| | Settings | This deployment and your preferences |

## Finding a page by its old name

Press **Ctrl K** (or **⌘ K**) and type. Every page answers to its industry term
and to the name it had before, and web addresses did not change.

| Before | Now |
| --- | --- |
| SOC Operations | System Health |
| SOC Insights | Performance Trends |
| Investigation Queue | Work Queue |
| Campaigns | Attack Stories |
| Shifts | Shift Handover |
| Hunt | Threat Hunting |
| Explore | Search All Data |
| Federated Search | Search Your SIEMs |
| Detection Catalog | Rule Library |
| Detection Tuning | Noisy Rules |
| Coverage Advisor | Weak Coverage |
| Purple Team | Attack Simulation |
| Evaluate on History | AI Accuracy Check |
| File Integrity (FIM) | File Changes |
| Honeytokens | Decoy Traps |
| AI Estate | AI Tools in Use |
| Playbooks | Response Playbooks |
| Executive Digest | Weekly Report |
| SLA Tracking | Response Targets |

Two pages are no longer in the menu, because nothing measures what they would
show: attack-surface management (`/easm`) and team analytics
(`/analytics/team`). Their addresses still open and say so.

The menu, the page titles and the search read one list,
[`apps/web/src/lib/navigation.ts`](https://github.com/dramitsinghindia/Prahari/blob/main/apps/web/src/lib/navigation.ts).
