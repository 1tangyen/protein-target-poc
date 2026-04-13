"""Expression & Specificity — Phase 1.1

Data sources (both safe for corporate network — scoped JSON, no bulk downloads):
    Tissue-level:      HPA Search API, column-filtered categorical response (~3KB)
                       https://www.proteinatlas.org/api/search_download.php
    Ensembl ID:        MyGene.info REST (~1KB)
                       https://mygene.info/v3/query
    Single-cell:       CZ CELLxGENE WMG API POST (~20KB)
                       https://api.cellxgene.cziscience.com/wmg/v2/query
                       Requires Ensembl ID, not gene symbol.

No LLM. Every returned value includes a source_url.

Scientist workflow:
    1. Type gene name (e.g. "CD19")
    2. Type target cell type in free text (e.g. "B cell")
    3. System resolves Ensembl ID → fetches both APIs → fuzzy-matches cell type
    4. If cell type ambiguous → returns requires_confirmation: True + top 5 candidates
    5. Returns expression score (0-1) with source URLs on all data points

References:
    Uhlén M et al. Science 2015;347(6220):1260419. DOI:10.1126/science.1260419
    Karlsson M et al. Sci Adv 2021;7(31):eabh2169. DOI:10.1126/sciadv.abh2169
"""

import difflib
import logging

import httpx

from config import SKIP_SSL

logger = logging.getLogger("forge")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MYGENE_API = "https://mygene.info/v3/query"
HPA_SEARCH_API = "https://www.proteinatlas.org/api/search_download.php"
CELLXGENE_WMG_API = "https://api.cellxgene.cziscience.com/wmg/v2/query"
HUMAN_ORGANISM_ID = "NCBITaxon:9606"

# HPA "RNA tissue specific nTPM" column returns a dict of tissue → nTPM
# for tissues where the gene is specifically expressed (above background).
# Fewer tissues = more restricted = higher score.
def _hpa_tissue_count_to_score(n: int) -> float:
    if n == 0:   return 0.1   # broadly expressed or not detected
    if n <= 2:   return 0.95  # tissue enriched (1-2 tissues)
    if n <= 5:   return 0.75  # group enriched (3-5 tissues)
    if n <= 10:  return 0.45  # tissue enhanced (multiple)
    return 0.2                # low tissue specificity

# ---------------------------------------------------------------------------
# Step 1: Resolve gene symbol → Ensembl ID
# ---------------------------------------------------------------------------

async def resolve_ensembl_id(gene: str) -> str | None:
    """Resolve gene symbol to Ensembl gene ID via MyGene.info REST API.

    Args:
        gene: Gene symbol (e.g. "CD19")

    Returns:
        Ensembl gene ID (e.g. "ENSG00000177455") or None if not found.
    """
    try:
        async with httpx.AsyncClient(timeout=10.0, verify=not SKIP_SSL) as client:
            resp = await client.get(
                MYGENE_API,
                params={"q": gene, "species": "human", "fields": "ensembl.gene", "size": 1},
            )
            if resp.status_code != 200:
                logger.warning(f"MyGene.info returned {resp.status_code} for {gene}")
                return None

            hits = resp.json().get("hits", [])
            if not hits:
                return None

            ensembl = hits[0].get("ensembl", {})
            if not ensembl:
                return None

            gene_id = ensembl.get("gene") if isinstance(ensembl, dict) else None
            if isinstance(gene_id, list):
                gene_id = gene_id[0]  # multiple transcript entries — take first
            return gene_id

    except Exception as exc:
        logger.warning(f"MyGene.info lookup failed for {gene}: {exc}")
        return None


# ---------------------------------------------------------------------------
# Step 2a: HPA tissue-level expression (nTPM per specific tissue)
# ---------------------------------------------------------------------------

async def get_hpa_tissue(gene: str) -> dict:
    """Fetch tissue-specific nTPM expression from HPA Search API.

    Column rnatsm returns field "RNA tissue specific nTPM": a dict of
    {tissue_name: nTPM_string} for tissues where the gene is specifically
    expressed (above background). Broadly expressed genes have empty dict.
    Response ~3KB — safe for corporate network.

    Score is derived from number of specific tissues:
        1-2 tissues → 0.95 (tissue enriched)
        3-5 tissues → 0.75 (group enriched)
        6-10 tissues → 0.45 (tissue enhanced)
        >10 or empty → 0.2 / 0.1 (low specificity / not detected)

    Returns dict with keys: available, tissues (name→nTPM), score_0_1, source_url.
    """
    try:
        async with httpx.AsyncClient(timeout=15.0, verify=not SKIP_SSL) as client:
            resp = await client.get(
                HPA_SEARCH_API,
                params={
                    "search": gene,
                    "format": "json",
                    "columns": "g,eg,up,rnatsm",
                    "compress": "no",
                },
            )

        if resp.status_code != 200:
            return {
                "available": False,
                "error": f"HPA API returned {resp.status_code}",
                "search_link": f"https://www.proteinatlas.org/search/{gene}",
            }

        data = resp.json()
        if not data:
            return {
                "available": False,
                "message": f"Gene '{gene}' not found in Human Protein Atlas",
                "search_link": f"https://www.proteinatlas.org/search/{gene}",
            }

        entry = data[0]
        # Field name confirmed from API response: "RNA tissue specific nTPM"
        tissue_ntpm_raw = entry.get("RNA tissue specific nTPM") or {}

        # Parse values to float, keep only valid entries
        tissues = {}
        for tissue, val in tissue_ntpm_raw.items():
            try:
                tissues[tissue] = float(val)
            except (ValueError, TypeError):
                pass

        n_specific = len(tissues)
        score = _hpa_tissue_count_to_score(n_specific)

        # Derive a human-readable category
        if n_specific == 0:
            category = "not detected / broadly expressed"
        elif n_specific <= 2:
            category = "tissue enriched"
        elif n_specific <= 5:
            category = "group enriched"
        elif n_specific <= 10:
            category = "tissue enhanced"
        else:
            category = "low tissue specificity"

        uniprot_raw = entry.get("Uniprot", "")
        uniprot = uniprot_raw[0] if isinstance(uniprot_raw, list) else uniprot_raw

        return {
            "available": True,
            "gene": entry.get("Gene", gene),
            "uniprot": uniprot,
            "ensembl": entry.get("Ensembl", ""),
            "tissues": tissues,            # dict of tissue → nTPM (real values)
            "n_specific_tissues": n_specific,
            "tissue_specificity_category": category,
            "score_0_1": score,
            "source_url": f"https://www.proteinatlas.org/{gene}/tissue",
        }

    except Exception as exc:
        logger.error(f"HPA tissue lookup failed for {gene}: {exc}")
        return {"available": False, "error": str(exc)}


# ---------------------------------------------------------------------------
# Step 2b: CZ CELLxGENE single-cell expression
# ---------------------------------------------------------------------------

async def get_cellxgene_expression(ensembl_id: str) -> dict:
    """Fetch per-cell-type mean expression from CZ CELLxGENE WMG API.

    POST /wmg/v2/query with Ensembl gene ID. Returns mean expression (me) and
    % cells expressing (pc) per cell type across all datasets.

    Returns dict with keys: available, cell_types (sorted by expression desc),
    source_url. Each cell_type entry: cell_type_id, cell_type_name, mean_expression.
    """
    try:
        payload = {
            "filter": {
                "gene_ontology_term_ids": [ensembl_id],
                "organism_ontology_term_id": HUMAN_ORGANISM_ID,
                "disease_ontology_term_ids": [],
                "sex_ontology_term_ids": [],
                "development_stage_ontology_term_ids": [],
                "self_reported_ethnicity_ontology_term_ids": [],
                "publication_citations": [],
            },
            "is_rollup": True,
        }

        async with httpx.AsyncClient(timeout=30.0, verify=not SKIP_SSL) as client:
            resp = await client.post(
                CELLXGENE_WMG_API,
                json=payload,
                headers={"Content-Type": "application/json"},
            )

        if resp.status_code != 200:
            return {
                "available": False,
                "error": f"CZ CELLxGENE API returned {resp.status_code}",
            }

        data = resp.json()
        expression_summary = data.get("expression_summary", {})
        term_labels = data.get("term_id_labels", {})

        # term_id_labels.cell_types is a nested dict:
        # {tissue_id: {cell_type_id: {aggregated: {name, order, total_count}}}}
        # Build flat cell_type_id → name lookup by iterating all tissues
        ct_label_map: dict[str, str] = {}
        for tissue_ct_map in term_labels.get("cell_types", {}).values():
            for ct_id, ct_info in tissue_ct_map.items():
                if ct_id not in ct_label_map:
                    name = ct_info.get("aggregated", {}).get("name", ct_id)
                    ct_label_map[ct_id] = name

        # expression_summary[gene_id][tissue_id][cell_type_id] = {me, pc, tpc, n}
        gene_data = expression_summary.get(ensembl_id, {})

        # Aggregate mean expression (me) across tissues for each cell type.
        # Structure: {ct_id: {"aggregated": {me, n, pc, tpc}}}
        ct_accumulator: dict[str, list[float]] = {}
        for tissue_data in gene_data.values():
            for ct_id, expr in tissue_data.items():
                me = expr.get("aggregated", {}).get("me", 0.0) or 0.0
                ct_accumulator.setdefault(ct_id, []).append(me)

        # Average across tissues
        ct_avg = {
            ct_id: sum(vals) / len(vals)
            for ct_id, vals in ct_accumulator.items()
            if vals
        }

        # Build sorted list (descending expression)
        cell_types = sorted(
            [
                {
                    "cell_type_id": ct_id,
                    "cell_type_name": ct_label_map.get(ct_id, ct_id),
                    "mean_expression": round(val, 4),
                }
                for ct_id, val in ct_avg.items()
            ],
            key=lambda x: -x["mean_expression"],
        )

        return {
            "available": True,
            "ensembl_id": ensembl_id,
            "cell_types": cell_types,
            "source_url": "https://cellxgene.cziscience.com/gene-expression",
        }

    except Exception as exc:
        logger.error(f"CZ CELLxGENE lookup failed for {ensembl_id}: {exc}")
        return {"available": False, "error": str(exc)}


# ---------------------------------------------------------------------------
# Step 3: Fuzzy match scientist's cell type input → CZ cell type
# ---------------------------------------------------------------------------

def fuzzy_match_cell_type(user_input: str, cell_types: list) -> dict:
    """Match free-text cell type to CZ CELLxGENE cell type names.

    Args:
        user_input: Scientist's free text (e.g. "B cell", "b-lymphocyte")
        cell_types: List of {cell_type_id, cell_type_name, mean_expression} dicts

    Returns dict:
        matched: bool
        matched_name: str | None
        matched_id: str | None
        confidence: float
        requires_confirmation: bool
        candidates: list (top 5 if requires_confirmation)
    """
    if not cell_types:
        return {"matched": False, "requires_confirmation": False, "candidates": []}

    user_lower = user_input.lower().strip()

    # Exact match first (case-insensitive)
    for ct in cell_types:
        if ct["cell_type_name"].lower() == user_lower:
            return {
                "matched": True,
                "matched_name": ct["cell_type_name"],
                "matched_id": ct["cell_type_id"],
                "confidence": 1.0,
                "requires_confirmation": False,
                "candidates": [],
            }

    names_lower = [ct["cell_type_name"].lower() for ct in cell_types]
    close = difflib.get_close_matches(user_lower, names_lower, n=5, cutoff=0.4)

    if not close:
        return {
            "matched": False,
            "requires_confirmation": True,
            "candidates": cell_types[:5],  # show top 5 by expression
        }

    # Map fuzzy matches back to original dicts
    candidates = []
    for match_lower in close:
        for ct in cell_types:
            if ct["cell_type_name"].lower() == match_lower:
                candidates.append(ct)
                break

    if not candidates:
        return {"matched": False, "requires_confirmation": True, "candidates": cell_types[:5]}

    top = candidates[0]
    ratio = difflib.SequenceMatcher(None, user_lower, top["cell_type_name"].lower()).ratio()

    if ratio >= 0.65:
        return {
            "matched": True,
            "matched_name": top["cell_type_name"],
            "matched_id": top["cell_type_id"],
            "confidence": round(ratio, 2),
            "requires_confirmation": False,
            "candidates": [],
        }

    return {
        "matched": False,
        "requires_confirmation": True,
        "candidates": candidates,
    }


# ---------------------------------------------------------------------------
# Step 4: Compute expression score
# ---------------------------------------------------------------------------

def compute_expression_score(
    tissue_score: float,
    target_me: float,
    other_mes: list,
    settings: dict | None = None,
) -> dict:
    """Compute final expression score (0-1) from tissue + single-cell data.

    Args:
        tissue_score:  HPA categorical score (0-1)
        target_me:     CZ CELLxGENE mean expression for target cell type
        other_mes:     CZ mean expression values for all other cell types
        settings:      Optional weights {"tissue": 0.4, "single_cell": 0.6}
                       and critical_tissue_multiplier

    Returns dict with score, formula, and component breakdown.
    """
    w = (settings or {}).get("expression_weights", {"tissue": 0.4, "single_cell": 0.6})
    w_tissue = w.get("tissue", 0.4)
    w_sc = w.get("single_cell", 0.6)

    # Single-cell gradient: target / mean(others), capped at ratio 20 → 1.0
    if other_mes:
        mean_other = sum(other_mes) / len(other_mes)
        if mean_other > 0:
            ratio = target_me / mean_other
            sc_score = min(ratio / 20.0, 1.0)
        else:
            sc_score = 1.0 if target_me > 0 else 0.0
    else:
        sc_score = 0.8 if target_me > 0 else 0.0  # no other cells to compare

    total = round(tissue_score * w_tissue + sc_score * w_sc, 3)

    return {
        "score_0_1": total,
        "tissue_component": round(tissue_score * w_tissue, 3),
        "single_cell_component": round(sc_score * w_sc, 3),
        "specificity_ratio": round(target_me / (sum(other_mes) / max(len(other_mes), 1) + 1e-9), 2) if other_mes else None,
        "formula": f"score = tissue×{w_tissue} + single_cell×{w_sc}",
    }


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

async def get_expression_hpa(gene: str, cell_type: str, settings=None) -> dict:
    """Fetch expression & specificity for a gene against a target cell type.

    Orchestrates:
        1. Resolve Ensembl ID (MyGene.info)
        2. HPA tissue specificity (categorical)
        3. CZ CELLxGENE single-cell expression
        4. Fuzzy match cell type
        5. Compute expression score

    Args:
        gene:      Gene symbol (e.g. "CD19")
        cell_type: Scientist's free-text target cell type (e.g. "B cell")
        settings:  Optional scoring settings dict

    Returns:
        Structured dict. All data points include source_url.
        If cell type unresolved: requires_confirmation=True + candidates list.
    """
    result: dict = {
        "gene": gene.upper(),
        "target_cell_type_input": cell_type,
        "expression_score": None,
        "requires_confirmation": False,
        "cell_type_candidates": [],
        "tissue": {},
        "single_cell": {},
        "score_breakdown": {},
    }

    # Step 1: Ensembl ID
    ensembl_id = await resolve_ensembl_id(gene)
    if not ensembl_id:
        result["error"] = f"Could not resolve Ensembl ID for '{gene}' via MyGene.info"
        result["manual_link"] = f"https://www.ensembl.org/Human/Search/Results?q={gene}"
        return result
    result["ensembl_id"] = ensembl_id

    # Step 2a: HPA tissue (run in parallel with step 2b below would be ideal,
    # but httpx async already handles concurrency well enough per-request)
    tissue_data = await get_hpa_tissue(gene)
    result["tissue"] = tissue_data
    tissue_score = tissue_data.get("score_0_1", 0.1) if tissue_data.get("available") else 0.1

    # Step 2b: CZ CELLxGENE single-cell
    sc_data = await get_cellxgene_expression(ensembl_id)
    result["single_cell"] = sc_data

    if not sc_data.get("available"):
        # Can still compute a partial score from tissue data alone
        result["expression_score"] = tissue_score
        result["score_breakdown"] = {
            "score_0_1": tissue_score,
            "note": "Single-cell data unavailable — tissue score only",
            "formula": "score = tissue_score (fallback)",
        }
        result["warning"] = "CZ CELLxGENE unavailable. Expression score based on HPA tissue data only."
        return result

    cell_types = sc_data.get("cell_types", [])

    # Step 3: Fuzzy match cell type
    match = fuzzy_match_cell_type(cell_type, cell_types)

    if match.get("requires_confirmation"):
        result["requires_confirmation"] = True
        result["cell_type_candidates"] = match.get("candidates", [])
        result["message"] = (
            f"Cell type '{cell_type}' not uniquely matched. "
            "Please confirm from the candidates list."
        )
        return result

    matched_id = match["matched_id"]
    matched_name = match["matched_name"]
    result["target_cell_type_resolved"] = {
        "name": matched_name,
        "id": matched_id,
        "match_confidence": match["confidence"],
    }

    # Step 4: Extract target + other expressions for gradient calculation
    target_me = next(
        (ct["mean_expression"] for ct in cell_types if ct["cell_type_id"] == matched_id), 0.0
    )
    other_mes = [
        ct["mean_expression"]
        for ct in cell_types
        if ct["cell_type_id"] != matched_id
    ]

    # Step 5: Score
    score_info = compute_expression_score(tissue_score, target_me, other_mes, settings)
    result["expression_score"] = score_info["score_0_1"]
    result["score_breakdown"] = score_info

    # Top expressed cell types for UI display (target + top 9 others)
    top_for_display = [ct for ct in cell_types if ct["cell_type_id"] == matched_id]
    top_for_display += [ct for ct in cell_types if ct["cell_type_id"] != matched_id][:9]
    result["top_cell_types"] = top_for_display

    return result
