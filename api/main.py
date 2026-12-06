"""Read-only API over the licitaciones db (plan 025, phase 2).

Single-user, localhost, no auth by design: the db holds public PLACSP data
only. Run: uvicorn api.main:app --port 8025 --reload
"""
import csv
import io
import os
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

DSN = os.getenv("LICITACIONES_DSN",
                "postgresql://licitaciones:licitaciones_local@127.0.0.1:5455/licitaciones")
pool = ConnectionPool(DSN, min_size=1, max_size=4, open=False)


@asynccontextmanager
async def lifespan(app: FastAPI):
    pool.open()
    yield
    pool.close()


app = FastAPI(title="Licitaciones console API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


def q(sql, params=()):
    with pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(sql, params).fetchall()


# Every sort ends in `nif` so the ordering is total: without a unique
# tiebreaker, rows sharing a date/amount can repeat or vanish across pages.
PROSPECT_SORTS = {
    "ultima_fecha": "ultima_fecha DESC NULLS LAST, nif",
    "importe_total": "importe_total_24m DESC, nif",
    "n_adjudicaciones": "n_adjudicaciones_24m DESC, nif",
    "nombre": "adjudicatario ASC, nif",
}


def prospect_filters(cpv, min_awards, min_importe, max_importe, search):
    where, params = ["1=1"], []
    if cpv:
        where.append("""EXISTS (SELECT 1 FROM adjudicaciones a
                        WHERE a.empresa_nif = p.nif AND EXISTS (
                          SELECT 1 FROM unnest(a.cpv) c WHERE c LIKE %s))""")
        params.append(f"{cpv}%")
    if min_awards:
        where.append("n_adjudicaciones_24m >= %s")
        params.append(min_awards)
    if min_importe is not None:
        where.append("importe_total_24m >= %s")
        params.append(min_importe)
    if max_importe is not None:
        where.append("importe_total_24m <= %s")
        params.append(max_importe)
    if search:
        where.append("(adjudicatario ILIKE %s OR ultimo_objeto ILIKE %s OR ultimo_organo ILIKE %s)")
        params += [f"%{search}%"] * 3
    return " AND ".join(where), params


@app.get("/api/health")
def health():
    return {"ok": True, "rows": q("SELECT count(*) AS n FROM prospectos_icp_a")[0]["n"]}


@app.get("/api/stats")
def stats():
    return {
        "adjudicaciones": q("SELECT count(*) AS n FROM adjudicaciones")[0]["n"],
        "empresas": q("SELECT count(*) AS n FROM empresas")[0]["n"],
        "prospectos": q("SELECT count(*) AS n FROM prospectos_icp_a")[0]["n"],
        "licitaciones_abiertas": q(
            "SELECT count(*) AS n FROM licitaciones_abiertas WHERE fecha_limite >= CURRENT_DATE")[0]["n"],
        "posibles_159_6": q(
            """SELECT count(*) AS n FROM licitaciones_abiertas
               WHERE fecha_limite >= CURRENT_DATE AND posible_159_6""")[0]["n"],
        "rango_datos": q("SELECT min(fecha) AS desde, max(fecha) AS hasta FROM adjudicaciones")[0],
        "ultima_carga": q(
            "SELECT fuente, finished, filas_in, ok FROM etl_runs ORDER BY id DESC LIMIT 1"),
    }


@app.get("/api/prospectos")
def prospectos(
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=500),
    sort: str = Query("ultima_fecha"),
    cpv: Optional[str] = None,
    min_awards: Optional[int] = None,
    min_importe: Optional[float] = None,
    max_importe: Optional[float] = None,
    search: Optional[str] = None,
):
    if sort not in PROSPECT_SORTS:
        raise HTTPException(400, f"sort must be one of {list(PROSPECT_SORTS)}")
    where, params = prospect_filters(cpv, min_awards, min_importe, max_importe, search)
    total = q(f"SELECT count(*) AS n FROM prospectos_icp_a p WHERE {where}", params)[0]["n"]
    rows = q(f"""SELECT * FROM prospectos_icp_a p WHERE {where}
                 ORDER BY {PROSPECT_SORTS[sort]} LIMIT %s OFFSET %s""",
             params + [size, (page - 1) * size])
    return {"total": total, "page": page, "size": size, "items": rows}


@app.get("/api/prospectos.csv")
def prospectos_csv(
    cpv: Optional[str] = None, min_awards: Optional[int] = None,
    min_importe: Optional[float] = None, max_importe: Optional[float] = None,
    search: Optional[str] = None,
):
    where, params = prospect_filters(cpv, min_awards, min_importe, max_importe, search)
    rows = q(f"SELECT * FROM prospectos_icp_a p WHERE {where} ORDER BY ultima_fecha DESC", params)
    buf = io.StringIO()
    if rows:
        w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return StreamingResponse(
        iter([buf.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="prospectos_icp_a.csv"'})


@app.get("/api/licitaciones")
def licitaciones(
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=500),
    solo_159_6: bool = False,
    incluir_cerradas: bool = False,
    search: Optional[str] = None,
):
    where, params = ["1=1"], []
    if not incluir_cerradas:
        where.append("fecha_limite >= CURRENT_DATE")
    if solo_159_6:
        where.append("posible_159_6")
    if search:
        where.append("(objeto ILIKE %s OR organo ILIKE %s OR expediente ILIKE %s)")
        params += [f"%{search}%"] * 3
    w = " AND ".join(where)
    total = q(f"SELECT count(*) AS n FROM licitaciones_abiertas WHERE {w}", params)[0]["n"]
    rows = q(f"""SELECT *, (fecha_limite - CURRENT_DATE) AS dias_restantes
                 FROM licitaciones_abiertas WHERE {w}
                 ORDER BY fecha_limite ASC, id LIMIT %s OFFSET %s""",
             params + [size, (page - 1) * size])
    return {"total": total, "page": page, "size": size, "items": rows}


@app.get("/api/empresas/{nif}")
def empresa(nif: str):
    emp = q("SELECT * FROM empresas WHERE nif = %s", (nif,))
    if not emp:
        raise HTTPException(404, "empresa not found")
    awards = q("""SELECT a.expediente, a.lote, a.objeto, a.importe, a.presupuesto,
                         a.n_licitadores, a.cpv, a.fecha, a.link, o.nombre AS organo
                  FROM adjudicaciones a LEFT JOIN organos o ON o.id = a.organo_id
                  WHERE a.empresa_nif = %s ORDER BY a.fecha DESC NULLS LAST""", (nif,))
    resumen = q("""SELECT count(*) AS n, sum(importe) AS total,
                          count(DISTINCT organo_id) AS organos
                   FROM adjudicaciones WHERE empresa_nif = %s""", (nif,))[0]
    return {"empresa": emp[0], "resumen": resumen, "adjudicaciones": awards}


@app.get("/api/etl/runs")
def etl_runs(limit: int = Query(20, ge=1, le=100)):
    return q("SELECT * FROM etl_runs ORDER BY id DESC LIMIT %s", (limit,))
