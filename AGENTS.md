---
title: licitaciones-console — AGENTS.md
last_reviewed: 2026-08-17
description: Single-user internal console for Abundant's PLACSP data — Postgres + FastAPI + Vite/React. Implements plan 025.
topics: [agents, console, etl, api]
---

# AGENTS.md — licitaciones-console

Internal single-user tool ([plan 025](../project-memory/plans/technical/025-licitaciones-db-console.md)).
**Not** the plan-023 product: no auth, no multi-tenant, no scoring, localhost
only. Public PLACSP data only — client corpora/drafts NEVER enter this repo
or its database.

## Stack & layout

| Path | What |
|------|------|
| `docker-compose.yml` | postgres:16 on port **5455** (non-default to avoid clashes), volume `pgdata` |
| `etl/` | `schema.sql` · `filters.py` (ICP-A exclusion rules — single source of truth) · `load_csv.py` (idempotent upsert from `../bidding/data/*.csv`) · `tests/` |
| `api/` | FastAPI read-only (`uvicorn main:app --port 8025`) · `tests/` |
| `web/` | Vite + React + TS console (`npm run dev`, port 5173; proxies `/api` → 8025) |

## Commands

```
docker compose up -d               # db
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python etl/load_csv.py   # load/refresh from bidding/data CSVs
.venv/bin/python -m pytest         # etl + api tests (db must be up)
.venv/bin/uvicorn api.main:app --port 8025 --reload
cd web && npm install && npm run dev
```

## Rules

- Testing policy (plan 025): ETL + prospectos view + API smoke = tested;
  web/ exempt in v0 (stated).
- ETL must stay idempotent: re-running a load is a no-op (natural-key upsert,
  newest `updated` wins) and always writes one `etl_runs` row.
- The ICP-A filter thresholds/regexes live ONLY in `etl/filters.py` and
  `etl/schema.sql` (view) — keep `bidding/scripts/aggregate_icp_a.py` in sync
  until it is retired.
- No commits by agents without Victor's review (workspace rule). Never commit
  `.env`, dumps, or CSV exports.
- Read the workspace [AGENTS.md](../AGENTS.md) and project-memory first.
