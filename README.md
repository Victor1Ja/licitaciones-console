# licitaciones-console

ETL + read-only API + web console over Spanish public-procurement data from
[PLACSP](https://contrataciondelestado.es) (Plataforma de Contratación del Sector Público).

It loads awarded contracts and open tenders into PostgreSQL, canonicalizes the
awarded companies, and exposes a **prospect list**: small and mid-sized IT companies
(CPV 72/48) with a recent, repeated track record of winning public contracts,
excluding big corporates, public entities, joint ventures (UTEs) and foreign bidders.

Public data only. Single-user, localhost tool: no auth by design.

## Stack

| Layer | Tech |
|-------|------|
| ETL | Python 3.12+, psycopg 3, idempotent upserts, `etl_runs` audit table |
| Database | PostgreSQL 16 (Docker), materialized view for the prospect list, GIN index on CPV arrays |
| API | FastAPI + psycopg_pool, paginated/filterable endpoints, CSV export |
| Web | Vite + React 19 + TypeScript + TanStack Query |
| Tests | pytest: unit tests for the filter rules, ETL/view tests in throwaway Postgres schemas, API smoke tests |

## Design notes

- **Idempotent ETL.** Natural-key upserts (`link|nif|lote`) where the newest
  `updated` timestamp wins; re-running a load is a no-op and always writes one
  `etl_runs` row, successful or not.
- **Company canonicalization.** PLACSP publishes the same company under several
  NIF formats and names. Variants sharing a normalized name collapse into one
  canonical row (an already-stored canonical wins, for stability across loads;
  within a batch a real Spanish NIF beats masked or foreign IDs).
- **Exclusion flags are OR-ed across every name variant.** One NIF can appear as
  "IECISA" and as "Informática El Corte Inglés"; checking a single arbitrary
  variant would let a big corporate into the prospect list. There is a regression
  test for exactly this.
- **Filter rules in one place.** Thresholds and regexes live in `etl/filters.py`
  and are mirrored in the materialized view in `etl/schema.sql`; `etl/reconcile.py`
  explains any delta against a previous CSV-based pipeline by cause.
- **Tests never touch real data.** ETL tests create a random Postgres schema,
  point `search_path` at it and drop it afterwards.
- **Stable pagination.** Every sort order ends in the primary key, so rows never
  repeat or vanish across pages.

## Run it

```bash
docker compose up -d                                   # Postgres on 127.0.0.1:5455
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python etl/load_csv.py --schema \
  --adjudicaciones path/to/adjudicaciones_tic.csv \
  --vigilancia path/to/vigilancia_shortlist.csv
.venv/bin/uvicorn api.main:app --port 8025 --reload    # API docs at /docs
cd web && npm install && npm run dev                   # http://localhost:5173
```

Run the tests (the database must be up):

```bash
.venv/bin/python -m pytest
```

### Input CSVs

The loader expects two CSV extracts from PLACSP's open-data feeds (not included):

- **adjudicaciones**: `adjudicatario, nif, importe_adjudicacion, n_licitadores, lote,
  expediente, estado, objeto, organo, presupuesto_base, cpv, updated, link`
- **vigilancia** (open tenders): `link, expediente, organo, objeto, presupuesto_sin_iva,
  valor_estimado, cpv, procedimiento, posible_159_6, fecha_limite`

## API

| Endpoint | What |
|----------|------|
| `GET /api/health` | Liveness + prospect count |
| `GET /api/stats` | Totals, data date range, last ETL run |
| `GET /api/prospectos` | Prospect list: `page`, `size`, `sort`, `cpv`, `min_awards`, `min_importe`, `max_importe`, `search` |
| `GET /api/prospectos.csv` | Same filters, CSV download |
| `GET /api/licitaciones` | Open tenders by deadline: `solo_159_6`, `incluir_cerradas`, `search` |
| `GET /api/empresas/{nif}` | Company detail with its award history |
| `GET /api/etl/runs` | ETL audit log |
