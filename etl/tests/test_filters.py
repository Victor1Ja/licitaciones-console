"""Unit tests for the ICP-A exclusion rules (no db needed)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from filters import company_flags, masked_or_foreign, norm_name, norm_nif  # noqa: E402


def test_ute_detected_by_nif_and_name():
    assert company_flags("U12345678", "Algo SL")["es_ute"]
    assert company_flags("B12345678", "UTE Obras y Servicios")["es_ute"]
    assert not company_flags("B12345678", "Butere SL")["es_ute"]  # 'ute' inside a word


def test_public_entities():
    assert company_flags("Q2818001A", "Universidad de Salamanca")["es_publica"]
    assert company_flags("P0800100A", "Ayuntamiento de Gavà")["es_publica"]
    assert not company_flags("B12345678", "Consultora Universal SL")["es_publica"]


def test_bigcorp_variants():
    for name in ("TELEFÓNICA SOLUCIONES", "Informática El Corte Inglés, S.A.",
                 "INETUM ESPAÑA SA", "NTT Data Spain", "Minsait"):
        assert company_flags("A28000000", name)["es_bigcorp"], name
    assert not company_flags("B12345678", "Telefonia Local SL")["es_bigcorp"]


def test_foreign_ids():
    assert company_flags("GB92584012", "RDC Aviation Ltd")["es_extranjera"]
    assert not company_flags("B12345678", "Acme SL")["es_extranjera"]
    assert not company_flags("12345678Z", "Persona Física")["es_extranjera"]
    # masked NIFs are Spanish but hidden — must not count as foreign
    assert not company_flags("***8656**", "Empresa Enmascarada")["es_extranjera"]


def test_norm_helpers():
    assert norm_nif(" b-1234 5678 ") == "B12345678"
    assert norm_name("Acme Dev, S.L.") == "acme dev s l"
    assert masked_or_foreign("***8656**")
    assert masked_or_foreign("FR11822276986")
    assert not masked_or_foreign("B12345678")
