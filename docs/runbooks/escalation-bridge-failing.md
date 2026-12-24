# Runbook: `PrahariEscalationBridgeFailing`

> **Severity:** critical (pages)
> **Alert source:** [`prahari-pipeline-kpis` group](../../infra/docker/alerts/prahari.rules.yml)

## What the alert means

The escalation bridge (`services/escalations`, the opt-in `escalations`
profile) has failed every tick, or every webhook post, for the last hour.
It is the deployment's pager for unacknowledged CRITICAL cases, so while
this fires a critical case can sit unacknowledged with nobody told.

Before this alert existed the only signal was an `ERROR tick` log line
every fifteen minutes, which looks exactly like a quiet estate.

Two counters drive it:

- `prahari_escalations_ticks_total{result="error"}`: the tick raised. Usually
  Postgres is unreachable, or a webhook post raised and ended the tick.
- `prahari_escalations_sent_total{result="error"}`: a webhook post failed. A
  4xx here almost always means the Teams workflow URL was rotated or
  deleted.

## First five minutes

```bash
# 1. What the bridge itself says.
docker compose --profile escalations logs escalations --tail 50 | grep ERROR

# 2. Which half is failing: ticks, or sends.
docker compose --profile monitoring exec prometheus \
  wget -qO- 'http://localhost:9090/api/v1/query?query=increase(prahari_escalations_ticks_total[1h])'
docker compose --profile monitoring exec prometheus \
  wget -qO- 'http://localhost:9090/api/v1/query?query=increase(prahari_escalations_sent_total[1h])'
```

## Mitigation

- **Sends failing with a 4xx:** regenerate the Teams workflow URL, set
  `PRAHARI_ESCALATION_TEAMS_URL` in `.env`, and recreate the container. The
  next tick resends: nag state is only written after a successful post.
- **Ticks failing, no sends attempted:** the bridge cannot read cases.
  Check that Postgres is up and that `PRAHARI_APP_DB_PASSWORD` matches the
  `prahari_app` role.

## Verification

The alert resolves once `prahari_escalations_ticks_total{result="ok"}` rises
again. Confirm `prahari_escalations_last_success_timestamp_seconds` is within
one tick interval (`ESC_TICK_SECONDS`, 900 by default) of now.

## References

- Source rule: [`infra/docker/alerts/prahari.rules.yml`](../../infra/docker/alerts/prahari.rules.yml)
- Bridge: [`services/escalations/app/bridge.py`](../../services/escalations/app/bridge.py)
- Metrics: [`services/escalations/app/metrics.py`](../../services/escalations/app/metrics.py)
