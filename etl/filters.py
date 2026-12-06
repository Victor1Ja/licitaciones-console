"""ICP-A exclusion rules — single source of truth (plan 025).

Ported verbatim from bidding/scripts/aggregate_icp_a.py; keep that script in
sync until it is retired. The numeric thresholds live both here (for the
loader/tests) and in schema.sql's materialized view.
"""
import re

WINDOW_DAYS = 744  # 24 * 31, matches aggregate_icp_a.py
MIN_AWARD = 15_000.0
MAX_SINGLE = 2_000_000.0
MAX_TOTAL = 5_000_000.0
MIN_AWARDS = 2

PUBLIC_RE = re.compile(
    r"\b(universidad|universitat|ayuntamiento|ajuntament|diputaci[oó]n?|"
    r"ministerio|consejer[ií]a|conselleria|generalitat|xunta|cabildo|"
    r"mancomunidad|consorcio|instituto p[uú]blico|entidad p[uú]blica)\b", re.I)

BIGCORP_RE = re.compile(
    r"telef[oó]nica|\bindra\b|minsait|accenture|\batos\b|t-?systems|"
    r"ntt\s*data|everis|capgemini|deloitte|kpmg|\bpwc\b|pricewaterhouse|"
    r"ernst\s*&\s*young|\bey\b|vodafone|\borange\b|fujitsu|\bdxc\b|inetum|"
    r"sopra\s*steria|viewnext|\bibm\b|microsoft|\boracle\b|\bsap\b|amazon|"
    r"\bgoogle\b|thales|eviden|\bgmv\b|ayesa|\baltia\b|izertis|\btragsa(tec)?\b|"
    r"\bseidor\b|\besri\b|el\s*corte\s*ingl[eé]s|aranzadi|iqvia|"
    r"thomson\s*reuters|wolters\s*kluwer|lefebvre|\bcgi\b", re.I)

ES_NIF_RE = re.compile(r"(ES)?([ABCDEFGHJNPQRSVW]\d{7}[0-9A-J]|\d{8}[A-Z]|[XYZ]\d{7}[A-Z])")
UTE_NAME_RE = re.compile(r"\bU\.?T\.?E\b", re.I)


def norm_nif(nif: str) -> str:
    return (nif or "").strip().upper().replace("-", "").replace(" ", "")


def norm_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (name or "").lower()).strip()


def masked_or_foreign(nif: str) -> bool:
    """Masked (***) or non-Spanish-looking IDs — weak dedupe keys."""
    return "*" in nif or not re.fullmatch(r"[A-Z]?\d{7,8}[A-Z0-9]?", nif)


def company_flags(nif: str, name: str) -> dict:
    nif = norm_nif(nif)
    return {
        "es_ute": nif.startswith("U") or bool(UTE_NAME_RE.search(name or "")),
        "es_publica": bool(PUBLIC_RE.search(name or "")),
        "es_bigcorp": bool(BIGCORP_RE.search(name or "")),
        "es_extranjera": bool(nif) and "*" not in nif
                         and not ES_NIF_RE.fullmatch(nif),
    }
