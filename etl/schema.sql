-- licitaciones-console schema v0 (plan 025). Idempotent: safe to re-run.

CREATE TABLE IF NOT EXISTS organos (
    id     serial PRIMARY KEY,
    nombre text NOT NULL UNIQUE
);

-- One row per canonical company. Exclusion flags are computed at load time
-- (etl/filters.py is the single source of truth for the regexes) so the view
-- can filter on columns and exclusions stay queryable.
CREATE TABLE IF NOT EXISTS empresas (
    nif             text PRIMARY KEY,
    nombre          text NOT NULL,
    nombre_norm     text NOT NULL,
    nifs_variantes  text[] NOT NULL DEFAULT '{}',
    es_ute          boolean NOT NULL DEFAULT false,
    es_publica      boolean NOT NULL DEFAULT false,
    es_bigcorp      boolean NOT NULL DEFAULT false,
    es_extranjera   boolean NOT NULL DEFAULT false
);
CREATE INDEX IF NOT EXISTS empresas_nombre_norm_idx ON empresas (nombre_norm);

CREATE TABLE IF NOT EXISTS adjudicaciones (
    id            bigserial PRIMARY KEY,
    natural_key   text NOT NULL UNIQUE,  -- coalesce(link,expediente) || nif || lote
    expediente    text,
    lote          text,
    organo_id     integer REFERENCES organos(id),
    empresa_nif   text NOT NULL REFERENCES empresas(nif),
    importe       numeric(14,2),
    presupuesto   numeric(14,2),
    n_licitadores integer,
    cpv           text[] NOT NULL DEFAULT '{}',
    objeto        text,
    estado        text,
    fecha         date,
    link          text,
    fuente        text,
    updated       timestamptz
);
CREATE INDEX IF NOT EXISTS adj_empresa_idx ON adjudicaciones (empresa_nif);
CREATE INDEX IF NOT EXISTS adj_fecha_idx   ON adjudicaciones (fecha);
CREATE INDEX IF NOT EXISTS adj_cpv_idx     ON adjudicaciones USING gin (cpv);

-- Vigilancia snapshots keep history: rows past deadline stay for stats.
CREATE TABLE IF NOT EXISTS licitaciones_abiertas (
    id             bigserial PRIMARY KEY,
    link           text NOT NULL UNIQUE,
    expediente     text,
    organo         text,
    objeto         text,
    presupuesto    numeric(14,2),
    valor_estimado numeric(14,2),
    cpv            text[] NOT NULL DEFAULT '{}',
    procedimiento  text,
    posible_159_6  boolean NOT NULL DEFAULT false,
    fecha_limite   date,
    snapshot_ts    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS lic_deadline_idx ON licitaciones_abiertas (fecha_limite);

CREATE TABLE IF NOT EXISTS etl_runs (
    id             bigserial PRIMARY KEY,
    fuente         text NOT NULL,
    rango          text,
    filas_in       integer NOT NULL DEFAULT 0,
    filas_upserted integer NOT NULL DEFAULT 0,
    started        timestamptz NOT NULL,
    finished       timestamptz,
    ok             boolean NOT NULL DEFAULT false
);

-- ICP-A prospect list = SQL version of plan 021's filter chain.
-- Thresholds mirror etl/filters.py: window 744 days (24*31, matches
-- aggregate_icp_a.py), award 15k-2M, company total <= 5M, >= 2 awards,
-- exclusion flags false. Latest award provides the outreach hook columns.
DROP MATERIALIZED VIEW IF EXISTS prospectos_icp_a;
CREATE MATERIALIZED VIEW prospectos_icp_a AS
WITH awards AS (
    SELECT a.*
    FROM adjudicaciones a
    JOIN empresas e ON e.nif = a.empresa_nif
    WHERE a.fecha >= (CURRENT_DATE - INTERVAL '744 days')
      AND a.importe >= 15000 AND a.importe <= 2000000
      AND EXISTS (SELECT 1 FROM unnest(a.cpv) c
                  WHERE c LIKE '72%' OR c LIKE '48%')
      AND NOT (e.es_ute OR e.es_publica OR e.es_bigcorp OR e.es_extranjera)
),
grouped AS (
    SELECT empresa_nif,
           count(*)                            AS n_adjudicaciones_24m,
           round(sum(importe), 2)              AS importe_total_24m,
           count(DISTINCT organo_id)           AS organos_distintos
    FROM awards
    GROUP BY empresa_nif
    HAVING count(*) >= 2 AND sum(importe) <= 5000000
)
SELECT e.nif,
       e.nombre                AS adjudicatario,
       g.n_adjudicaciones_24m,
       g.importe_total_24m,
       last.fecha              AS ultima_fecha,
       last.importe            AS ultimo_importe,
       o.nombre                AS ultimo_organo,
       last.expediente         AS ultimo_expediente,
       last.objeto             AS ultimo_objeto,
       last.link               AS ultimo_link,
       g.organos_distintos
FROM grouped g
JOIN empresas e ON e.nif = g.empresa_nif
JOIN LATERAL (
    SELECT * FROM awards a
    WHERE a.empresa_nif = g.empresa_nif
    ORDER BY a.updated DESC NULLS LAST, a.fecha DESC
    LIMIT 1
) last ON true
LEFT JOIN organos o ON o.id = last.organo_id;

CREATE UNIQUE INDEX prospectos_nif_idx ON prospectos_icp_a (nif);
