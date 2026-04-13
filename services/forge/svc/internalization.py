"""Internalization Check — Phase 1.2

Data source: UniProt REST API — GO cross-references section
    https://rest.uniprot.org/uniprotkb/{accession}.json
    Parse: uniProtKBCrossReferences[database=GO] → filter for endocytosis keywords.
    Response reused with Phase 1.3 (shedding) to avoid duplicate API calls.

Why UniProt over QuickGO:
    QuickGO paginates at 200 results/page and the goId+geneProductId filter
    combination returns 500 errors. UniProt's GO cross-references are complete
    in one response and already fetched for the shedding check.

GO evidence code scoring (deterministic, no AI):
    Extracted from UniProt format "IDA:UniProtKB" → take code before ":"

    IDA  Inferred from Direct Assay          confirmed   1.0
    IMP  Inferred from Mutant Phenotype       confirmed   1.0
    IPI  Inferred from Physical Interaction   confirmed   0.9
    IGI  Inferred from Genetic Interaction    confirmed   0.8
    TAS  Traceable Author Statement           confirmed   0.8
    IC   Inferred by Curator                  confirmed   0.7
    IEA  Inferred from Electronic Annotation  uncertain   0.5  ← amber warning
    ISS  Inferred from Sequence Similarity    uncertain   0.4
    ISO  Inferred from Sequence Orthology     uncertain   0.4
    RCA  Reviewed Computational Analysis      uncertain   0.4

Endocytosis keyword matching (GO term name):
    "endocyt"       — endocytosis, endocytic, receptor-mediated endocytosis
    "internali"     — internalization
    "clathrin"      — clathrin-coated endocytic vesicle (confirmed internalization pathway)
    "multivesicular" — multivesicular body (endocytic pathway intermediate)
    "lysosom"       — lysosome/lysosomal (drug payload release site)

References:
    Casi G, Neri D. J Control Release 2012;161(2):422-8. PMID:22306430
    Ducry L, Stump B. Bioconjug Chem 2010;21(1):5-13. DOI:10.1021/bc9002019
"""

import logging

import httpx

from config import SKIP_SSL
from data.registry import GENE_REGISTRY

logger = logging.getLogger("forge")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

UNIPROT_ENTRY_URL = "https://rest.uniprot.org/uniprotkb/{accession}.json"
UNIPROT_SEARCH_URL = "https://rest.uniprot.org/uniprotkb/search"

# Keywords to match in GO term names (all lowercase)
_ENDO_KEYWORDS = [
    "endocyt",
    "internali",
    "clathrin",
    "multivesicular",
    "lysosom",
]

# Evidence code → (status, score). Code is extracted as prefix before ":"
_EVIDENCE_SCORES: dict[str, tuple[str, float]] = {
    "IDA": ("confirmed",  1.0),
    "IMP": ("confirmed",  1.0),
    "IPI": ("confirmed",  0.9),
    "IGI": ("confirmed",  0.8),
    "TAS": ("confirmed",  0.8),
    "IC":  ("confirmed",  0.7),
    "IEA": ("uncertain",  0.5),
    "ISS": ("uncertain",  0.4),
    "ISO": ("uncertain",  0.4),
    "RCA": ("uncertain",  0.4),
    "ISM": ("uncertain",  0.4),
    "ISA": ("uncertain",  0.4),
}


# ---------------------------------------------------------------------------
# UniProt accession resolution
# ---------------------------------------------------------------------------

async def resolve_uniprot(gene: str) -> str | None:
    """Resolve gene symbol to UniProt accession.

    Checks GENE_REGISTRY first (zero network cost), then falls back to
    UniProt search for any gene not yet in the registry.
    """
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


# ---------------------------------------------------------------------------
# UniProt GO annotation fetch
# ---------------------------------------------------------------------------

async def fetch_uniprot_entry(accession: str) -> dict:
    """Fetch full UniProt entry JSON for a given accession.

    Returns the parsed JSON dict, or empty dict on failure.
    Response typically 30-80KB — standard research tool access.
    """
    try:
        async with httpx.AsyncClient(timeout=15.0, verify=not SKIP_SSL) as client:
            resp = await client.get(
                UNIPROT_ENTRY_URL.format(accession=accession),
                headers={"Accept": "application/json"},
            )
        if resp.status_code == 200:
            return resp.json()
        logger.warning(f"UniProt entry fetch returned {resp.status_code} for {accession}")
    except Exception as exc:
        logger.error(f"UniProt entry fetch failed for {accession}: {exc}")
    return {}


def _extract_go_annotations(uniprot_data: dict) -> list[dict]:
    """Extract GO cross-references from UniProt entry JSON.

    Returns list of dicts with: go_id, go_term, evidence_raw, aspect.
    """
    cross_refs = uniprot_data.get("uniProtKBCrossReferences", [])
    return [
        {
            "go_id": r.get("id", ""),
            "go_term": next(
                (p["value"] for p in r.get("properties", []) if p["key"] == "GoTerm"), ""
            ),
            "evidence_raw": next(
                (p["value"] for p in r.get("properties", []) if p["key"] == "GoEvidenceType"), ""
            ),
            "aspect": next(
                (p["value"][0] for p in r.get("properties", []) if p["key"] == "GoTerm"), "?"
            ),
        }
        for r in cross_refs
        if r.get("database") == "GO"
    ]


def _filter_endocytosis(go_annotations: list[dict]) -> list[dict]:
    """Filter GO annotations for endocytosis-related terms by keyword matching."""
    results = []
    for ann in go_annotations:
        term_lower = ann["go_term"].lower().strip("pfc:")  # strip aspect prefix
        if any(kw in term_lower for kw in _ENDO_KEYWORDS):
            results.append(ann)
    return results


def _score_annotations(endo_annotations: list[dict]) -> dict:
    """Derive overall internalization status and score from endocytosis annotations.

    Returns dict with status, best_score, evidence_codes, best_go_id, cleaned list.
    """
    if not endo_annotations:
        return {
            "status": "not_found",
            "best_score": 0.0,
            "evidence_codes": [],
            "best_go_id": None,
            "annotations": [],
        }

    best_score = 0.0
    best_status = "not_found"
    best_go_id = None
    seen_codes: set[str] = set()
    cleaned: list[dict] = []

    for ann in endo_annotations:
        ev_raw = ann["evidence_raw"]  # e.g. "IDA:UniProtKB"
        code = ev_raw.split(":")[0] if ":" in ev_raw else ev_raw

        status, score = _EVIDENCE_SCORES.get(code, ("uncertain", 0.3))
        seen_codes.add(code)

        if score > best_score:
            best_score = score
            best_status = status
            best_go_id = ann["go_id"]

        cleaned.append({
            "go_id": ann["go_id"],
            "go_term": ann["go_term"].lstrip("PCF:").strip(),
            "evidence_code": code,
            "evidence_meaning": _evidence_meaning(code),
            "evidence_source": ev_raw.split(":")[1] if ":" in ev_raw else "",
            "score": score,
            "source_url": f"https://www.ebi.ac.uk/QuickGO/term/{ann['go_id']}",
        })

    # Sort by score descending
    cleaned.sort(key=lambda x: -x["score"])

    return {
        "status": best_status,
        "best_score": best_score,
        "evidence_codes": sorted(seen_codes),
        "best_go_id": best_go_id,
        "annotations": cleaned,
    }


def _evidence_meaning(code: str) -> str:
    meanings = {
        "IDA": "Inferred from Direct Assay — experimental evidence",
        "IMP": "Inferred from Mutant Phenotype — experimental evidence",
        "IPI": "Inferred from Physical Interaction — experimental evidence",
        "IGI": "Inferred from Genetic Interaction — experimental evidence",
        "TAS": "Traceable Author Statement — literature-supported",
        "IC":  "Inferred by Curator — expert judgment",
        "IEA": "Inferred from Electronic Annotation — computational only",
        "ISS": "Inferred from Sequence Similarity — computational",
        "ISO": "Inferred from Sequence Orthology — computational",
        "RCA": "Reviewed Computational Analysis — computational",
    }
    return meanings.get(code, f"Evidence code {code}")


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

async def get_internalization(gene: str) -> dict:
    """Check receptor internalization evidence from UniProt GO cross-references.

    Workflow:
        1. Resolve UniProt accession (registry → UniProt search)
        2. Fetch UniProt entry JSON
        3. Extract all GO cross-references
        4. Filter for endocytosis-related terms by keyword
        5. Score by evidence code quality
        6. Return with source_url per annotation and PubMed fallback

    Args:
        gene: Gene symbol (e.g. "CD19", "EGFR")

    Returns:
        Structured dict with internalization status, score_0_1, evidence list,
        source_url per GO term, and pubmed_fallback_url.
    """
    gene_key = gene.upper()
    pubmed_url = f"https://pubmed.ncbi.nlm.nih.gov/?term={gene_key}+internalization"

    # Step 1: Resolve accession
    accession = await resolve_uniprot(gene_key)
    if not accession:
        return {
            "gene": gene_key,
            "uniprot": None,
            "internalization": {
                "status": "unresolved",
                "score_0_1": 0.0,
                "evidence_codes": [],
                "annotations": [],
                "message": f"Could not resolve UniProt accession for '{gene_key}'",
                "pubmed_fallback_url": pubmed_url,
            },
        }

    # Step 2: Fetch UniProt entry
    entry = await fetch_uniprot_entry(accession)
    if not entry:
        return {
            "gene": gene_key,
            "uniprot": accession,
            "internalization": {
                "status": "api_error",
                "score_0_1": 0.0,
                "evidence_codes": [],
                "annotations": [],
                "message": "UniProt API unavailable",
                "pubmed_fallback_url": pubmed_url,
            },
        }

    # Step 3-4: Extract and filter GO annotations
    all_go = _extract_go_annotations(entry)
    endo_go = _filter_endocytosis(all_go)

    # Step 5: Score
    classification = _score_annotations(endo_go)

    # Step 6: Build response
    result = {
        "gene": gene_key,
        "uniprot": accession,
        "uniprot_url": f"https://www.uniprot.org/uniprotkb/{accession}",
        "total_go_annotations": len(all_go),
        "internalization": {
            **classification,
            "score_0_1": classification["best_score"],
            "pubmed_fallback_url": pubmed_url,
        },
    }

    # UI warnings
    status = classification["status"]
    codes = classification["evidence_codes"]
    computational_only = all(
        _EVIDENCE_SCORES.get(c, ("uncertain", 0))[0] == "uncertain" for c in codes
    )

    if status == "not_found":
        result["internalization"]["ui_warning"] = (
            "No endocytosis-related GO annotation found in UniProt. "
            "Manual PubMed check recommended."
        )
    elif computational_only:
        result["internalization"]["ui_warning"] = (
            "Only computational evidence found (IEA/ISS/ISO). "
            "No direct experimental assay in database. Verify against primary literature."
        )

    return result
