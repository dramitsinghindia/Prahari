---
title: Regulatory reporting clocks
---

# Regulatory reporting clocks

When an incident triggers a reporting duty, the deadline runs from a moment
the regulator defines, and it is short. A case can carry one clock per
regime: Prahari computes the deadline, keeps it on the case, records the filing
and drafts the report from what the case holds.

## What Prahari decides, and what it does not

Prahari does **not** decide whether a duty applies. Whether an entity is in
scope, whether an incident is "significant" or "material" is a legal
judgement, so the reporting officer (or an analyst on their behalf) starts
the clocks that apply and says from when.

Prahari computes each deadline from that time, shows what is left or how far
past due it is, records when the report was filed with the authority's
reference, or records that it was not required with the reason, and builds a
draft.

## Regimes

### India

| Regime | Deadline | Clock starts | Source |
| --- | --- | --- | --- |
| CERT-In incident report | 6 hours | when the incident was noticed or brought to notice | [CERT-In directions, 28 April 2022](https://www.cert-in.org.in/PDF/CERT-In_Directions_70B_28.04.2022.pdf) |
| RBI cyber incident report, on DAKSH | 6 hours | detection | RBI cybersecurity directions, 2026, for [commercial banks](https://rbi.org.in/scripts/BS_ViewMasDirections.aspx?id=13643), [small finance banks](https://rbi.org.in/scripts/BS_ViewMasDirections.aspx?id=13634), [payments banks](https://rbi.org.in/scripts/BS_ViewMasDirections.aspx?id=13625), [urban co-operative banks](https://rbi.org.in/scripts/BS_ViewMasDirections.aspx?id=13616), [NBFCs](https://rbi.org.in/scripts/BS_ViewMasDirections.aspx?id=13592), [AIFIs](https://rbi.org.in/scripts/BS_ViewMasDirections.aspx?id=13597) and [credit information companies](https://rbi.org.in/scripts/BS_ViewMasDirections.aspx?id=13583) |
| SEBI CSCRF incident report | 6 hours | when noticed, detected or brought to notice, for incidents under the CERT-In directions | [SEBI circular, 20 August 2024](https://www.sebi.gov.in/sebi_data/attachdocs/aug-2024/1724326790365.pdf) |
| SEBI incident reporting portal, and other incidents | 24 hours | the same | the same circular |
| Telecom cyber security report | 6 hours, then further details at 24 hours | when the entity became **aware** | Telecommunications (Telecom Cyber Security) Rules, 2024, as amended |
| Critical telecommunication infrastructure report | 6 hours | when the incident **occurred** | [Critical Telecommunication Infrastructure Rules, 2024](https://www.dot.gov.in/static/uploads/2026/10/a6f244df245fbea1edc7822f687ed98d.pdf) |
| DPDP detailed breach report | 72 hours | awareness of the personal data breach | [DSCI brief on the notified rules](https://www.dsci.in/files/content/knowledge-centre/2025/Insight-Brief-on-DPDP-Rules.pdf), rule 7(2) |

:::note What has and has not been checked

The table was checked on 25 December 2026. The CERT-In, RBI, SEBI and critical
infrastructure deadlines were read in the regulator's own document. The telecom
rule was read as quoted from India Code, and the DPDP rule as quoted by DSCI.

- **Rural co-operative banks, regional rural banks and local area banks** were
  not found among the RBI directions read. Check yours.
- **DPDP rule 7** takes effect in May 2027. It also requires telling the Board
  and each affected person *without delay*, for which there is no fixed clock.
- **Insurers:** IRDAI replaced its guidelines in April 2026 and the new text has
  not been read, so there is no IRDAI clock. Use CERT-In's, and check with IRDAI.

This is not legal advice. Have your reporting officer confirm which apply.

:::

### European Union and United States

| Regime | Deadline | Clock starts | Source |
| --- | --- | --- | --- |
| NIS2 early warning | 24 hours | awareness of a significant incident | [Directive (EU) 2022/2555, Article 23](https://eur-lex.europa.eu/eli/dir/2022/2555/oj/eng) |
| NIS2 incident notification | 72 hours | awareness of a significant incident | [Directive (EU) 2022/2555, Article 23](https://eur-lex.europa.eu/eli/dir/2022/2555/oj/eng) |
| NIS2 final report | one month | awareness (Article 23 counts from the notification; awareness is never later) | [Directive (EU) 2022/2555, Article 23](https://eur-lex.europa.eu/eli/dir/2022/2555/oj/eng) |
| DORA initial notification | 4 hours | classification as major, and no later than 24 hours from awareness | [Regulation (EU) 2025/301, Article 5](https://eur-lex.europa.eu/eli/reg_del/2025/301/oj/eng) |
| DORA intermediate report | 72 hours | submission of the initial notification | the same |
| DORA final report | one month | submission of the intermediate report or its latest update | the same |
| GDPR Article 33 | 72 hours | awareness of the personal data breach | [Regulation (EU) 2016/679, Article 33](https://eur-lex.europa.eu/eli/reg/2016/679/oj/eng) |
| SEC Form 8-K Item 1.05 | 4 business days | the materiality determination | [PwC Viewpoint](https://viewpoint.pwc.com/dt/us/en/sec/cdis/cdis_US/exchange_act_form_8k__1_US/questions_and_answer__15_US/section104b.html) |

Times are stored in UTC. The console shows your own time with its zone and UTC
beside it, and a draft for an Indian authority gives IST and UTC. SEC business
days are counted Monday to Friday and US federal holidays are not subtracted, so
the computed deadline can be a day earlier than the legal one and is never
later. Wherever a regime is ambiguous, Prahari takes the reading that gives the
earlier deadline.

## Keeping logs long enough

Under **Settings → Retention**, one button raises every window to at least 180
days, which the CERT-In directions ask for, and another to one year, for the
DPDP rules. SEBI's framework asks for two years, six months of it online.

Three limits to know. Raw events are kept only where the event lake runs, in the
`full` profile. The lake holds at most 400 days, so longer periods need the
archive tier. And the CERT-In logs must be kept within Indian jurisdiction,
which depends on where you run Prahari, not on a setting.

## The draft

`GET /api/v1/cases/{id}/regulatory-clocks/{regime}/draft` builds a draft from
the case and its linked alerts: the case reference, summary, description,
severity and status, when the clock started, first and last related activity,
the affected systems and ATT&CK techniques recorded on the linked alerts, and
the alert count.

Everything the case does not hold (the reporting entity's details, the
services and people affected, cross-border impact, containment taken, the
suspected cause) is written as `[to be completed by the reporting officer]`.
None of it is estimated. Where an authority asks for more, such as the area a
telecom incident affected, the draft adds a blank for it.

## API

| Method | Path | Permission |
| --- | --- | --- |
| `GET` | `/api/v1/regulatory-regimes` | `cases:read` |
| `GET` | `/api/v1/cases/{id}/regulatory-clocks` | `cases:read` |
| `POST` | `/api/v1/cases/{id}/regulatory-clocks` | `cases:write` |
| `POST` | `/api/v1/cases/{id}/regulatory-clocks/{clock_id}/close` | `cases:write` |
| `GET` | `/api/v1/cases/{id}/regulatory-clocks/{regime}/draft` | `cases:read` |

Starting a clock that is already running on the case keeps the original
start time. A start time must carry a timezone and cannot be in the future.
Closing a clock as not required needs a reason. The console shows all of
this as the **Regulatory reporting** panel on the case page.
