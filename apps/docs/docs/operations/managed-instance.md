---
sidebar_position: 12
title: Hosting Prahari for other organisations
description: How to run one Prahari deployment for several customers, how a customer is onboarded, and how their cost is counted.
---

# Hosting Prahari for other organisations

**There is no hosted Prahari service to sign up for.** You run it yourself. This
page is for an operator, such as a managed security provider, who wants to run
one deployment for several customers.

Each customer is a tenant. Isolation is enforced in the application, where every
query is scoped by `tenant_id`, and again in the database by row-level security.

The repository includes configuration for hosting on Fly.io behind Cloudflare
([`infra/terraform/environments/managed/`](https://github.com/dramitsinghindia/Prahari/tree/main/infra/terraform/environments/managed),
[`infra/fly/`](https://github.com/dramitsinghindia/Prahari/tree/main/infra/fly)).
It uses `prahari.example.com` throughout. Replace that with a domain you own.
Nothing in it has been deployed for Prahari, so treat it as a starting point and
try it on a test domain first.

## How a customer is onboarded

1. **A request arrives** at `POST /v1/waitlist/signup`, from a form on a page
   you publish; the console ships none. It is rate-limited per IP and lands in
   `prahari_waitlist_entries` with status `new`.
2. **Slack is told**, if `PRAHARI_WAITLIST_SLACK_WEBHOOK` is set, with a link to
   `/admin/waitlist`.
3. **An operator reviews it** at `/admin/waitlist`, moving it from `new` to
   `contacted`, then to `onboarded` or `declined`.
4. **Promote to tenant.** The operator clicks "Promote to tenant" on
   the entry, which calls `POST /v1/admin/tenants/provision`. The
   provisioner (`services/api/app/services/tenant_provision/`):
   - Allocates a unique tenant slug derived from the company name.
   - Generates a fresh Fernet `prahari_credential_key` for that tenant
     and stores the **fingerprint** in `tenants.settings`. The
     plaintext key is never persisted; the operator copies it into
     `fly secrets set` as part of the bootstrap.
   - Seeds the default RBAC roles, starter detections, and seed
     playbooks from
     `services/api/app/services/tenant_provision/templates.py`.
   - Seeds the demo investigations from `app/scripts/seed_demo.py`
     so the first login lands on a populated dashboard.
   - Creates an admin user record for the customer's primary contact
     and returns a magic-link invite URL.
5. **Customer signs in** via the invite link and is dropped on a
   pre-populated dashboard. From there they configure connectors,
   invite teammates, and start running real investigations.

The waitlist entry stays linked to the tenant (`tenants.provisioned_from_waitlist_id`)
so support can always trace a live tenant back to the original
conversation.

## Counting cost

The **Costs** page tracks every model call with its token counts, provider and
cost, scoped per tenant.

### Storage, and why its number is shaped differently

LLM spend and storage spend are both on that page and they are **not the
same kind of number**, so the console keeps them apart and never adds them
together.

LLM cost is measured: the gateway reports what a call cost, and where it
cannot, the figure is re-priced from a published list price and labelled an
estimate.

Storage cost is **projected**. There is no per-tenant storage invoice to
read, so the console measures the one thing it can — the uncompressed bytes
your events occupied in the event lake over the window — and runs the
committed storage cost model over it
([ADR-0005](https://github.com/dramitsinghindia/Prahari/blob/main/docs/decisions/0005-storage-consolidation.md),
worked example in `docs/decisions/storage-cost-model.json`,
drift-gated by `.github/workflows/perf.yml`). At the model's reference
scenario of 1 TB/day that comes out at about **$902/month**, or **$30 per
raw TB ingested**, across a hot/warm/cold ladder at reference list prices.

Three things follow, and the panel states each of them:

- It is a model, not your provider's bill. Verify against your own region
  and negotiated rates before planning against it.
- The model's retention shape (30 days hot / 60 warm / 275 cold) is the
  sizing scenario, not necessarily what your deployment runs — the shipped
  ClickHouse tiering SQL is two tiers over 90 days, and per-tenant retention
  policies override both.
- The event lake runs in the `full` profile. On a CORE deployment there is
  no ingest volume to measure, so the panel reads **"Not measured"** with the
  reason. It does not read `$0.00`, because a confident zero for a tenant
  nobody measured is indistinguishable from free storage.

## Runbooks

- **New infrastructure**:
  [`infra/terraform/environments/managed/README.md`](https://github.com/dramitsinghindia/Prahari/blob/main/infra/terraform/environments/managed/README.md).
- **Rotating the credential vault key**: [credentials](/docs/operations/credentials).
  Always do this before an operator who had the key leaves.
- **Running without internet access**: [air-gapped](/docs/operations/air-gapped).
- **Audit export**: `POST /v1/audit/export` produces a signed CSV and HTML bundle.
