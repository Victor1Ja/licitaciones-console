"""ETL + materialized-view tests against a throwaway schema in the dev db.

Each test runs inside its own Postgres schema (search_path) so the real data
loaded in `public` is never touched.
"""
import csv
import subprocess
import sys
import uuid
from pathlib import Path

import psycopg
import pytest

ETL = Path(__file__).resolve().parents[1]
DSN = "postgresql://licitaciones:licitaciones_local@127.0.0.1:5455/licitaciones"

HEADER = ["adjudicatario", "nif", "importe_adjudicacion", "n_licitadores", "lote",
          "expediente", "estado", "objeto", "organo", "presupuesto_base", "cpv",
          "updated", "link"]


def award(nombre, nif, importe, exp, cpv="72262000", updated="2026-07-01T10:00:00Z", link=None):
    return {"adjudicatario": nombre, "nif": nif, "importe_adjudicacion": str(importe),
            "n_licitadores": "3", "lote": "", "expediente": exp, "estado": "RES",
            "objeto": "Servicio", "organo": "Organo Demo", "presupuesto_base": str(importe),
            "cpv": cpv, "updated": updated, "link": link or f"https://x/{exp}"}


def write_csv(tmp_path, rows, name="adjudicaciones_tic.csv"):
    p = tmp_path / name
    with p.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=HEADER)
        w.writeheader()
        w.writerows(rows)
    return p


@pytest.fixture()
def schema():
    name = "t_" + uuid.uuid4().hex[:10]
    with psycopg.connect(DSN, autocommit=True) as c:
        c.execute(f"CREATE SCHEMA {name}")
    yield name
    with psycopg.connect(DSN, autocommit=True) as c:
        c.execute(f"DROP SCHEMA {name} CASCADE")


def load(schema, csv_path, vig_path=None):
    dsn = f"{DSN}?options=-csearch_path%3D{schema}"
    cmd = [sys.executable, str(ETL / "load_csv.py"), "--dsn", dsn, "--schema",
           "--adjudicaciones", str(csv_path),
           "--vigilancia", str(vig_path or csv_path.parent / "none.csv")]
    out = subprocess.run(cmd, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    return out.stdout


def query(schema, sql):
    with psycopg.connect(f"{DSN}?options=-csearch_path%3D{schema}") as c:
        return c.execute(sql).fetchall()


def test_load_is_idempotent(tmp_path, schema):
    csv_path = write_csv(tmp_path, [award("Acme Dev SL", "B12345678", 50000, "E1"),
                                    award("Acme Dev SL", "B12345678", 60000, "E2")])
    load(schema, csv_path)
    first = query(schema, "SELECT count(*) FROM adjudicaciones")[0][0]
    load(schema, csv_path)  # same input again
    second = query(schema, "SELECT count(*) FROM adjudicaciones")[0][0]
    assert first == second == 2
    runs = query(schema, "SELECT count(*), bool_and(ok) FROM etl_runs WHERE fuente='adjudicaciones'")[0]
    assert runs == (2, True)  # one row per invocation, both successful


def test_newest_update_wins(tmp_path, schema):
    old = award("Acme Dev SL", "B12345678", 50000, "E1", updated="2026-01-01T10:00:00Z")
    load(schema, write_csv(tmp_path, [old, award("Acme Dev SL", "B12345678", 60000, "E2")]))
    new = dict(old, importe_adjudicacion="55000", updated="2026-06-01T10:00:00Z")
    load(schema, write_csv(tmp_path, [new, award("Acme Dev SL", "B12345678", 60000, "E2")], "v2.csv"))
    importe = query(schema, "SELECT importe FROM adjudicaciones WHERE expediente='E1'")[0][0]
    assert float(importe) == 55000.0


def test_view_requires_two_awards(tmp_path, schema):
    load(schema, write_csv(tmp_path, [award("Solo Uno SL", "B11111111", 50000, "E1"),
                                      award("Dos Veces SL", "B22222222", 50000, "E2"),
                                      award("Dos Veces SL", "B22222222", 40000, "E3")]))
    nifs = [r[0] for r in query(schema, "SELECT nif FROM prospectos_icp_a")]
    assert nifs == ["B22222222"]


def test_view_excludes_flagged_companies(tmp_path, schema):
    rows = []
    for nombre, nif in [("Telefónica Soluciones SA", "A78053147"),   # bigcorp
                        ("UTE Cosas", "U99999999"),                  # ute
                        ("Universidad de Demo", "Q1111111A"),        # publica
                        ("Foreign Ltd", "GB92584012"),               # extranjera
                        ("Buena Pyme SL", "B33333333")]:             # keeper
        rows += [award(nombre, nif, 50000, f"E{nif}a"), award(nombre, nif, 40000, f"E{nif}b")]
    load(schema, write_csv(tmp_path, rows))
    assert [r[0] for r in query(schema, "SELECT nif FROM prospectos_icp_a")] == ["B33333333"]


def test_bigcorp_flag_survives_name_variants(tmp_path, schema):
    """Regression: PLACSP publishes one NIF under several names ('IECISA' vs
    'Informática El Corte Inglés'). Flags are per-company, so a benign-looking
    variant must not smuggle a bigcorp into the prospect list."""
    load(schema, write_csv(tmp_path, [
        award("IECISA", "A28855260", 50000, "E1"),
        award("INFORMÁTICA EL CORTE INGLÉS, S.A.", "A28855260", 60000, "E2")]))
    assert query(schema, "SELECT count(*) FROM prospectos_icp_a")[0][0] == 0
    assert query(schema, "SELECT es_bigcorp FROM empresas WHERE nif='A28855260'")[0][0]


def test_view_amount_thresholds(tmp_path, schema):
    load(schema, write_csv(tmp_path, [
        award("Grande SL", "B44444444", 2_500_000, "E1"),   # > 2M single -> ignored
        award("Grande SL", "B44444444", 50000, "E2"),        # leaves only 1 award
        award("Pequena SL", "B55555555", 14000, "E3"),       # < 15k -> ignored
        award("Pequena SL", "B55555555", 20000, "E4"),
        award("Pequena SL", "B55555555", 30000, "E5")]))
    rows = {r[0]: r[1] for r in query(schema, "SELECT nif, n_adjudicaciones_24m FROM prospectos_icp_a")}
    assert rows == {"B55555555": 2}


def test_view_ignores_non_tic_cpv(tmp_path, schema):
    load(schema, write_csv(tmp_path, [award("Obras SL", "B66666666", 50000, "E1", cpv="45000000"),
                                      award("Obras SL", "B66666666", 60000, "E2", cpv="45000000")]))
    assert query(schema, "SELECT count(*) FROM prospectos_icp_a")[0][0] == 0
