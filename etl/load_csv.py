#!/usr/bin/env python3
"""Idempotent loader: bidding/data CSVs -> Postgres (plan 025, phase 1).

    python etl/load_csv.py [--adjudicaciones PATH] [--vigilancia PATH] [--dsn DSN]

Re-running is a no-op (natural-key upsert, newest `updated` wins) and always
writes one etl_runs row per source. Company canonicalization: NIF-variant
groups sharing a normalized name collapse into one empresa (existing
canonical wins over batch candidates for stability across loads; within a
batch, an unmasked Spanish NIF beats masked/foreign ones).
"""
import argparse
import csv
import datetime as dt
import sys
from collections import defaultdict
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

sys.path.insert(0, str(Path(__file__).resolve().parent))
from filters import company_flags, masked_or_foreign, norm_name, norm_nif  # noqa: E402

DEFAULT_DSN = "postgresql://licitaciones:licitaciones_local@127.0.0.1:5455/licitaciones"
DATA_DIR = Path(__file__).resolve().parents[2] / "bidding" / "data"


def to_float(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def to_int(s):
    try:
        return int(float(s))
    except (TypeError, ValueError):
        return None


def to_date(s):
    s = (s or "")[:10]
    try:
        return dt.date.fromisoformat(s)
    except ValueError:
        return None


def canonical_key(nif, name):
    nif = norm_nif(nif)
    return nif or f"name:{norm_name(name)}"


def resolve_empresas(conn, rows):
    """Map every (nif, name) in the batch to a canonical empresa NIF.

    Returns {raw_key: canonical_nif} and upserts empresas rows.

    Exclusion flags are OR-ed across every name variant a company appears
    under: PLACSP publishes one NIF as both 'IECISA' and 'Informática El
    Corte Inglés', and only the second matches the bigcorp rule. Evaluating a
    single arbitrary variant would let big corporates into the prospect list.
    """
    batch = {}  # nombre_norm -> {key: name}
    for r in rows:
        key = canonical_key(r["nif"], r["adjudicatario"])
        batch.setdefault(norm_name(r["adjudicatario"]), {})[key] = r["adjudicatario"].strip()

    mapping = {}
    canon_names = defaultdict(set)   # canonical nif -> {names seen}
    canon_norm = {}                  # canonical nif -> nombre_norm to store
    canon_variants = defaultdict(set)
    with conn.cursor(row_factory=dict_row) as cur:
        for nname, candidates in batch.items():
            cur.execute("SELECT nif, nifs_variantes FROM empresas WHERE nombre_norm = %s", (nname,))
            existing = cur.fetchone()
            # stability: an already-stored canonical always wins
            if existing:
                canon = existing["nif"]
            else:
                # within the batch, best key first: real Spanish NIF > masked/foreign > name-pseudo
                canon = sorted(candidates,
                               key=lambda k: (k.startswith("name:") or masked_or_foreign(k), k))[0]
            canon_names[canon].update(candidates.values())
            canon_variants[canon].update(k for k in candidates if k != canon)
            canon_variants[canon].update(existing["nifs_variantes"] if existing else [])
            canon_norm.setdefault(canon, nname)
            for k in candidates:
                mapping[k] = canon

        for canon, names in canon_names.items():
            nif_for_flags = "" if canon.startswith("name:") else canon
            flags = {"es_ute": False, "es_publica": False,
                     "es_bigcorp": False, "es_extranjera": False}
            for nm in names:
                for k, v in company_flags(nif_for_flags, nm).items():
                    flags[k] = flags[k] or v
            cur.execute(
                """INSERT INTO empresas (nif, nombre, nombre_norm, nifs_variantes,
                                         es_ute, es_publica, es_bigcorp, es_extranjera)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (nif) DO UPDATE SET
                     nifs_variantes = EXCLUDED.nifs_variantes,
                     es_ute        = empresas.es_ute        OR EXCLUDED.es_ute,
                     es_publica    = empresas.es_publica    OR EXCLUDED.es_publica,
                     es_bigcorp    = empresas.es_bigcorp    OR EXCLUDED.es_bigcorp,
                     es_extranjera = empresas.es_extranjera OR EXCLUDED.es_extranjera""",
                (canon, sorted(names)[0], canon_norm[canon], sorted(canon_variants[canon]),
                 flags["es_ute"], flags["es_publica"], flags["es_bigcorp"],
                 flags["es_extranjera"]))
    return mapping


def organo_id(conn, cache, nombre):
    if not nombre:
        return None
    if nombre in cache:
        return cache[nombre]
    with conn.cursor() as cur:
        cur.execute(
            """INSERT INTO organos (nombre) VALUES (%s)
               ON CONFLICT (nombre) DO UPDATE SET nombre = EXCLUDED.nombre
               RETURNING id""", (nombre,))
        cache[nombre] = cur.fetchone()[0]
    return cache[nombre]


def load_adjudicaciones(conn, path):
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    mapping = resolve_empresas(conn, rows)
    cache = {}
    upserted = 0
    with conn.cursor() as cur:
        for r in rows:
            canon = mapping[canonical_key(r["nif"], r["adjudicatario"])]
            nk = f"{r['link'] or r['expediente']}|{norm_nif(r['nif'])}|{r['lote']}"
            cur.execute(
                """INSERT INTO adjudicaciones
                     (natural_key, expediente, lote, organo_id, empresa_nif, importe,
                      presupuesto, n_licitadores, cpv, objeto, estado, fecha, link,
                      fuente, updated)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (natural_key) DO UPDATE SET
                     importe = EXCLUDED.importe, presupuesto = EXCLUDED.presupuesto,
                     n_licitadores = EXCLUDED.n_licitadores, cpv = EXCLUDED.cpv,
                     objeto = EXCLUDED.objeto, estado = EXCLUDED.estado,
                     fecha = EXCLUDED.fecha, updated = EXCLUDED.updated,
                     empresa_nif = EXCLUDED.empresa_nif
                   WHERE EXCLUDED.updated > adjudicaciones.updated""",
                (nk, r["expediente"], r["lote"], organo_id(conn, cache, r["organo"]),
                 canon, to_float(r["importe_adjudicacion"]), to_float(r["presupuesto_base"]),
                 to_int(r["n_licitadores"]), (r["cpv"] or "").split(), r["objeto"],
                 r["estado"], to_date(r["updated"]), r["link"], "monthly_zip",
                 r["updated"] or None))
            upserted += cur.rowcount
    return len(rows), upserted


def load_vigilancia(conn, path):
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    upserted = 0
    with conn.cursor() as cur:
        for r in rows:
            cur.execute(
                """INSERT INTO licitaciones_abiertas
                     (link, expediente, organo, objeto, presupuesto, valor_estimado,
                      cpv, procedimiento, posible_159_6, fecha_limite, snapshot_ts)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s, now())
                   ON CONFLICT (link) DO UPDATE SET
                     objeto = EXCLUDED.objeto, presupuesto = EXCLUDED.presupuesto,
                     valor_estimado = EXCLUDED.valor_estimado, cpv = EXCLUDED.cpv,
                     procedimiento = EXCLUDED.procedimiento,
                     posible_159_6 = EXCLUDED.posible_159_6,
                     fecha_limite = EXCLUDED.fecha_limite, snapshot_ts = now()""",
                (r["link"], r["expediente"], r["organo"], r["objeto"],
                 to_float(r["presupuesto_sin_iva"]), to_float(r["valor_estimado"]),
                 (r["cpv"] or "").split(), r["procedimiento"],
                 r["posible_159_6"] == "SI", to_date(r["fecha_limite"])))
            upserted += cur.rowcount
    return len(rows), upserted


def run(conn, fuente, path, fn):
    if not path.exists():
        print(f"skip {fuente}: {path} not found")
        return
    with conn.cursor() as cur:
        cur.execute("INSERT INTO etl_runs (fuente, rango, started) VALUES (%s,%s,now()) RETURNING id",
                    (fuente, path.name))
        run_id = cur.fetchone()[0]
    try:
        n_in, n_up = fn(conn, path)
        with conn.cursor() as cur:
            cur.execute("UPDATE etl_runs SET filas_in=%s, filas_upserted=%s, finished=now(), ok=true WHERE id=%s",
                        (n_in, n_up, run_id))
        conn.commit()
        print(f"{fuente}: {n_in} in, {n_up} upserted")
    except Exception:
        conn.rollback()
        with conn.cursor() as cur:
            cur.execute("UPDATE etl_runs SET finished=now(), ok=false WHERE id=%s", (run_id,))
        conn.commit()
        raise


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dsn", default=DEFAULT_DSN)
    ap.add_argument("--adjudicaciones", default=str(DATA_DIR / "adjudicaciones_tic.csv"))
    ap.add_argument("--vigilancia", default=str(DATA_DIR / "vigilancia_shortlist.csv"))
    ap.add_argument("--schema", action="store_true", help="(re)apply etl/schema.sql first")
    args = ap.parse_args()

    with psycopg.connect(args.dsn) as conn:
        if args.schema:
            conn.execute((Path(__file__).parent / "schema.sql").read_text())
            conn.commit()
            print("schema applied")
        run(conn, "adjudicaciones", Path(args.adjudicaciones), load_adjudicaciones)
        run(conn, "vigilancia", Path(args.vigilancia), load_vigilancia)
        conn.execute("REFRESH MATERIALIZED VIEW prospectos_icp_a")
        conn.commit()
        n = conn.execute("SELECT count(*) FROM prospectos_icp_a").fetchone()[0]
        print(f"prospectos_icp_a: {n} rows")


if __name__ == "__main__":
    main()
