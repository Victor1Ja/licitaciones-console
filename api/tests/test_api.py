"""API smoke tests — run against the loaded dev db (read-only, no fixtures)."""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from api.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["ok"]


def test_stats_shape(client):
    s = client.get("/api/stats").json()
    for key in ("adjudicaciones", "empresas", "prospectos", "licitaciones_abiertas",
                "posibles_159_6", "rango_datos", "ultima_carga"):
        assert key in s
    assert s["adjudicaciones"] > 0


def test_prospectos_pagination_and_total(client):
    r = client.get("/api/prospectos", params={"size": 5}).json()
    assert len(r["items"]) == 5 and r["total"] >= 5
    page2 = client.get("/api/prospectos", params={"size": 5, "page": 2}).json()
    assert {i["nif"] for i in r["items"]} & {i["nif"] for i in page2["items"]} == set()


def test_prospectos_filters_narrow_results(client):
    base = client.get("/api/prospectos", params={"size": 1}).json()["total"]
    filtered = client.get("/api/prospectos", params={"size": 1, "min_awards": 5}).json()
    assert filtered["total"] <= base
    assert all(i["n_adjudicaciones_24m"] >= 5 for i in filtered["items"])


def test_prospectos_search(client):
    r = client.get("/api/prospectos", params={"search": "software", "size": 5}).json()
    for item in r["items"]:
        blob = " ".join(str(item.get(k) or "") for k in
                        ("adjudicatario", "ultimo_objeto", "ultimo_organo")).lower()
        assert "software" in blob


def test_prospectos_rejects_bad_sort(client):
    assert client.get("/api/prospectos", params={"sort": "; DROP TABLE"}).status_code == 400


def test_prospectos_csv_export(client):
    r = client.get("/api/prospectos.csv", params={"min_awards": 10})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert r.text.splitlines()[0].startswith("nif,adjudicatario")


def test_licitaciones_only_open_by_default(client):
    r = client.get("/api/licitaciones", params={"size": 100}).json()
    assert all(i["dias_restantes"] >= 0 for i in r["items"])


def test_licitaciones_159_6_filter(client):
    r = client.get("/api/licitaciones", params={"solo_159_6": True, "size": 100}).json()
    assert all(i["posible_159_6"] for i in r["items"])


def test_empresa_detail_and_404(client):
    nif = client.get("/api/prospectos", params={"size": 1}).json()["items"][0]["nif"]
    d = client.get(f"/api/empresas/{nif}").json()
    assert d["empresa"]["nif"] == nif and len(d["adjudicaciones"]) >= 2
    assert client.get("/api/empresas/NO-EXISTE").status_code == 404


def test_etl_runs(client):
    runs = client.get("/api/etl/runs").json()
    assert runs and runs[0]["fuente"] in ("adjudicaciones", "vigilancia")
