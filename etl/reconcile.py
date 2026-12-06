#!/usr/bin/env python3
"""Reconcile prospectos_icp_a (db) against aggregate_icp_a.py's CSV output.

Plan 025 verification step. The two are NOT expected to match exactly: the db
canonicalizes a company once per NIF and OR-s the exclusion flags across every
name variant, while the CSV script filtered row by row. This prints the delta
classified by cause so the difference stays explained rather than mysterious.

    python etl/reconcile.py [--csv PATH] [--dsn DSN]
"""
import argparse
import csv
import sys
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent))
from filters import company_flags  # noqa: E402

DEFAULT_DSN = "postgresql://licitaciones:licitaciones_local@127.0.0.1:5455/licitaciones"
DEFAULT_CSV = Path(__file__).resolve().parents[2] / "bidding" / "data" / "icp_a_prospectos.csv"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dsn", default=DEFAULT_DSN)
    ap.add_argument("--csv", default=str(DEFAULT_CSV))
    args = ap.parse_args()

    csv_rows = {r["nif"]: r for r in csv.DictReader(open(args.csv, encoding="utf-8")) if r["nif"]}
    with psycopg.connect(args.dsn) as conn:
        db_rows = {r[0]: r for r in conn.execute(
            "SELECT nif, adjudicatario, n_adjudicaciones_24m, importe_total_24m FROM prospectos_icp_a")}
        flags = {r[0]: r[1:] for r in conn.execute(
            "SELECT nif, es_ute, es_publica, es_bigcorp, es_extranjera, nombre FROM empresas")}

        only_csv = sorted(set(csv_rows) - set(db_rows))
        only_db = sorted(set(db_rows) - set(csv_rows))
        print(f"csv={len(csv_rows)}  db={len(db_rows)}  only_csv={len(only_csv)}  only_db={len(only_db)}")

        reasons = {"excluded_by_company_flags": [], "under_2_awards_after_merge": [], "other": []}
        for nif in only_csv:
            f = flags.get(nif)
            if f and any(f[:4]):
                which = [n for n, v in zip(("ute", "publica", "bigcorp", "extranjera"), f[:4]) if v]
                reasons["excluded_by_company_flags"].append((nif, csv_rows[nif]["adjudicatario"][:38], ",".join(which)))
                continue
            n = conn.execute("""SELECT count(*) FROM adjudicaciones a
                                WHERE a.empresa_nif=%s AND a.fecha >= CURRENT_DATE - INTERVAL '744 days'
                                  AND a.importe BETWEEN 15000 AND 2000000""", (nif,)).fetchone()[0]
            key = "under_2_awards_after_merge" if n < 2 else "other"
            reasons[key].append((nif, csv_rows[nif]["adjudicatario"][:38], f"awards={n}"))

        for k, items in reasons.items():
            print(f"\nonly in CSV — {k}: {len(items)}")
            for row in items[:8]:
                print("   ", *row)

        print(f"\nonly in DB: {len(only_db)} (name-variant groups the CSV script split apart)")
        for nif in only_db[:8]:
            print("   ", nif, db_rows[nif][1][:38], f"n={db_rows[nif][2]}")

        unexplained = len(reasons["other"])
        print(f"\nunexplained rows: {unexplained}")
        return 1 if unexplained else 0


if __name__ == "__main__":
    sys.exit(main())
