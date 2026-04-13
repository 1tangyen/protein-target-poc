"""Protein Shedding Risk — Phase 1.3

Data source: UniProt REST API (same entry fetch as internalization module)
    https://rest.uniprot.org/uniprotkb/{accession}.json
    Parse: features (CHAIN/PEPTIDE/PROPEP/SIGNAL) + comments (PTM) + keywords

MEROPS is OFFLINE (HTTP 410 as of 2024). Do NOT attempt to query it.
UniProt PTM annotations are the current industry standard replacement.

Detection logic (deterministic, no AI):
    1. PTM comment text → check for shedding keywords: "shed", "ectodomain cleavage",
       "ADAM10", "ADAM17", "soluble form", "metalloprotease", "TACE"
    2. features → check for PROPEP (propeptide = proteolytic cleavage site)
    3. Topology → estimate ECD size from TOPO_DOM features + TRANSMEM
    4. Keyword entries → check for "Shed ectodomain"

Scoring (deterministic, no AI):
    PTM comment confirms shedding   → confirmed,  score = 0.0   (shedding = drug sink = BAD)
    Keyword "Shed ectodomain"       → confirmed,  score = 0.0
    PROPEP feature + ECD > 100 aa   → possible,   score = 0.3
    No annotation, ECD > 100 aa     → unknown,    score = 0.5   + UI warning
    No annotation, ECD ≤ 100 aa     → low_risk,   score = 0.9

References:
    Black RA et al. Nature 1997;385(6618):729-33. DOI:10.1038/385729a0
    Sterner RC, Sterner RM. Blood Cancer J 2021;11(4):69. DOI:10.1038/s41408-021-00459-7
"""

import logging

import httpx

from config import SKIP_SSL
from data.registry import GENE_REGISTRY

logger = logging.getLogger("forge")

UNIPROT_ENTRY_URL = "https://rest.uniprot.org/uniprotkb/{accession}.json"
UNIPROT_SEARCH_URL = "https://rest.uniprot.org/uniprotkb/search"

# Keywords for PTM comments (specific enzyme names are reliable here)
_PTM_KEYWORDS = [
    "shed", "ectodomain cleavage", "ectodomain shedding",
    "adam10", "adam17", "tace", "soluble form",
    "metalloprotease cleavage", "metalloprotease-mediated",
]

# Keywords for FUNCTION comments (stricter — avoid false positives from gene names)
_FUNCTION_KEYWORDS = [
    "ectodomain shedding",
    "ectodomain cleavage",
    "shed ectodomain",
    "soluble form",
    "proteolytic shedding",
]


# ---------------------------------------------------------------------------
# Helpers (shared pattern with internalization module)
# ---------------------------------------------------------------------------

async def _resolve_uniprot(gene: str) -> str | None:
    key = gene.upper()
    accession = GENE_REGISTRY.get(key, {}).get("uniprot")
    if accession:
        return accession
    try:
        async with httpx.AsyncClient(timeout=10.0, verify=not SKIP_SSL) as client:
            resp = await client.get(
                UNIPROT_SEARCH_URL,
                params={
                    "query": f"gene:{key} AND organism_id:9606 AND reviewed:true",
                    "fields": "accession",
                    "size": 1,
                    "format": "json",
                },
            )
        if resp.status_code == 200:
            results = resp.json().get("results", [])
            if results:
                return results[0].get("primaryAccession")
    except Exception as exc:
        logger.warning(f"UniProt search failed for {gene}: {exc}")
    return None


async def _fetch_uniprot_entry(accession: str) -> dict:
    try:
        async with httpx.AsyncClient(timeout=15.0, verify=not SKIP_SSL) as client:
            resp = await client.get(
                UNIPROT_ENTRY_URL.format(accession=accession),
                headers={"Accept": "application/json"},
            )
        if resp.status_code == 200:
            return resp.json()
    except Exception as exc:
        logger.error(f"UniProt entry fetch failed for {accession}: {exc}")
    return {}


# ---------------------------------------------------------------------------
# Shedding detection logic
# ---------------------------------------------------------------------------

def _check_comments(entry: dict) -> list[dict]:
    """Scan PTM and FUNCTION comments for shedding keywords.

    PTM comments: use full keyword list (enzyme names like ADAM17/TACE are reliable).
    FUNCTION comments: use stricter list only (enzyme names can appear as gene name substrings).
    """
    hits = []
    for comment in entry.get("comments", []):
        ctype = comment.get("commentType", "")
        if ctype == "PTM":
            keywords = _PTM_KEYWORDS
        elif ctype == "FUNCTION":
            keywords = _FUNCTION_KEYWORDS
        else:
            continue
        for text_block in comment.get("texts", []):
            text = text_block.get("value", "")
            text_lower = text.lower()
            for kw in keywords:
                if kw in text_lower:
                    hits.append({
                        "source": f"{ctype} comment",
                        "keyword_matched": kw,
                        "text_snippet": text[:250],
                    })
                    break
    return hits


def _check_keywords(entry: dict) -> bool:
    """Check if UniProt keyword 'Shed ectodomain' is annotated."""
    for kw in entry.get("keywords", []):
        if "shed" in kw.get("name", "").lower():
            return True
    return False


def _check_propep_feature(entry: dict) -> bool:
    """Check for PROPEP (propeptide) features indicating cleavage sites."""
    for feat in entry.get("features", []):
        if feat.get("type") in ("PROPEP", "PEPTIDE"):
            return True
    return False


def _estimate_ecd_size(entry: dict) -> int | None:
    """Estimate extracellular domain (ECD) size in amino acids.

    Uses Topological domain features (UniProt may use either "TOPO_DOM" or
    "Topological domain" as the type string) with description containing
    "Extracellular" or "Lumenal".

    Returns number of ECD residues, or None if topology not annotated.
    """
    features = entry.get("features", [])
    ecd_residues = 0

    for feat in features:
        feat_type = feat.get("type", "").lower()
        # Handle both "TOPO_DOM" and "Topological domain" type strings
        if "topolog" not in feat_type and feat_type != "topo_dom":
            continue
        desc = feat.get("description", "").lower()
        if "extracellular" in desc or "lumenal" in desc:
            loc = feat.get("location", {})
            start = loc.get("start", {}).get("value", 0) or 0
            end = loc.get("end", {}).get("value", 0) or 0
            if end > start:
                ecd_residues += end - start

    return ecd_residues if ecd_residues > 0 else None


def _classify_shedding(
    ptm_hits: list[dict],
    keyword_hit: bool,
    has_propep: bool,
    ecd_size: int | None,
) -> tuple[str, float]:
    """Return (status, score) based on combined evidence."""
    if ptm_hits or keyword_hit:
        return "confirmed", 0.0
    if has_propep and ecd_size and ecd_size > 100:
        return "possible", 0.3
    if ecd_size and ecd_size > 100:
        return "unknown", 0.5
    return "low_risk", 0.9


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

async def get_shedding(gene: str) -> dict:
    """Check ectodomain shedding risk from UniProt PTM annotations.

    Note: MEROPS is offline (HTTP 410). UniProt PTM is the current replacement.

    Args:
        gene: Gene symbol (e.g. "HER2", "CD19")

    Returns:
        Structured dict with shedding status, evidence, ECD size estimate,
        score_0_1 (0=confirmed shedding/bad, 1=no shedding/good),
        source_url (UniProt PTM section), and PubMed fallback link.
    """
    gene_key = gene.upper()
    pubmed_url = f"https://pubmed.ncbi.nlm.nih.gov/?term={gene_key}+ADAM17+shedding"

    accession = await _resolve_uniprot(gene_key)
    if not accession:
        return {
            "gene": gene_key,
            "uniprot": None,
            "shedding": {
                "status": "unresolved",
                "score_0_1": 0.5,
                "evidence": [],
                "message": f"Could not resolve UniProt accession for '{gene_key}'",
                "pubmed_fallback_url": pubmed_url,
            },
        }

    entry = await _fetch_uniprot_entry(accession)
    if not entry:
        return {
            "gene": gene_key,
            "uniprot": accession,
            "shedding": {
                "status": "api_error",
                "score_0_1": 0.5,
                "evidence": [],
                "message": "UniProt API unavailable",
                "pubmed_fallback_url": pubmed_url,
            },
        }

    ptm_hits = _check_comments(entry)
    keyword_hit = _check_keywords(entry)
    has_propep = _check_propep_feature(entry)
    ecd_size = _estimate_ecd_size(entry)

    status, score = _classify_shedding(ptm_hits, keyword_hit, has_propep, ecd_size)

    # Build evidence list for UI
    evidence = []
    for hit in ptm_hits:
        evidence.append({
            "type": "PTM comment",
            "detail": hit["text_snippet"],
            "keyword": hit["keyword_matched"],
            "source_url": f"https://www.uniprot.org/uniprotkb/{accession}#ptm_processing",
        })
    if keyword_hit:
        evidence.append({
            "type": "UniProt keyword",
            "detail": "Keyword 'Shed ectodomain' annotated",
            "source_url": f"https://www.uniprot.org/uniprotkb/{accession}#subcellular_location",
        })
    if has_propep:
        evidence.append({
            "type": "Feature: PROPEP",
            "detail": "Propeptide cleavage site annotated in sequence features",
            "source_url": f"https://www.uniprot.org/uniprotkb/{accession}#ptm_processing",
        })

    result = {
        "gene": gene_key,
        "uniprot": accession,
        "uniprot_url": f"https://www.uniprot.org/uniprotkb/{accession}",
        "shedding": {
            "status": status,
            "score_0_1": score,
            "evidence": evidence,
            "ecd_size_aa": ecd_size,
            "source_url": f"https://www.uniprot.org/uniprotkb/{accession}#ptm_processing",
            "pubmed_fallback_url": pubmed_url,
            "merops_note": "MEROPS database is offline (HTTP 410). UniProt PTM is the current standard.",
        },
    }

    # ECD warning
    if ecd_size and ecd_size > 100 and status not in ("confirmed",):
        result["shedding"]["ecd_warning"] = (
            f"Large extracellular domain ({ecd_size} aa). "
            "If shedding occurs, it would generate a functional soluble decoy (drug sink)."
        )

    # Not-found advisory
    if status in ("low_risk", "unknown") and not evidence:
        result["shedding"]["ui_note"] = (
            "No shedding annotation found in UniProt PTM. "
            "This may mean shedding hasn't been studied, not that it doesn't occur."
        )

    return result
