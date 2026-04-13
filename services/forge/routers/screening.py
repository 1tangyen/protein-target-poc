"""Screening router — 4-dimension receptor screening endpoints.

All endpoints use real public databases. No LLM except where explicitly noted
(Target Engagement Risk, Top-N narrative). AI usage is always labeled in responses.

Endpoints:
    GET  /screening/health
    GET  /screening/expression?gene=&cell_type=
    GET  /screening/internalization?gene=
    GET  /screening/shedding?gene=
    GET  /screening/homology?gene=
    POST /screening/score       — single gene full profile + weighted total
    POST /screening/batch       — multiple genes, returns sorted ranked list
"""

from fastapi import APIRouter, Query
from pydantic import BaseModel

router = APIRouter(prefix="/screening", tags=["screening"])


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

@router.get("/health")
def screening_health():
    """Confirm screening router is registered and reachable."""
    return {"status": "ok", "module": "screening", "phase": "0-stub"}


# ---------------------------------------------------------------------------
# Request models (used by score + batch)
# ---------------------------------------------------------------------------

class ScoreRequest(BaseModel):
    gene: str
    cell_type: str
    weights: dict | None = None  # {expression, internalization, shedding, homology} summing to 1.0


class BatchRequest(BaseModel):
    genes: list[str]
    cell_type: str
    weights: dict | None = None


# ---------------------------------------------------------------------------
# Phase 1 stubs — to be implemented one module at a time
# ---------------------------------------------------------------------------

@router.get("/expression")
async def expression_endpoint(
    gene: str = Query(..., min_length=1),
    cell_type: str = Query(..., min_length=1, description="Target cell type (free text, e.g. 'B cell')"),
):
    """Fetch expression & specificity from HPA (tissue) + CZ CELLxGENE (single-cell).
    No LLM. Returns score_0_1 with source_url for every data point.
    Cell type is fuzzy-matched — if ambiguous, returns requires_confirmation=True + candidates.
    """
    from svc.expression_hpa import get_expression_hpa
    return await get_expression_hpa(gene, cell_type)


@router.get("/internalization")
async def internalization_endpoint(
    gene: str = Query(..., min_length=1),
):
    """Check GO internalization annotation via QuickGO (GO:0006897, GO:0048277).
    No LLM. Evidence codes: IDA/IMP = confirmed, IEA = uncertain, none = not_found.
    Every GO term annotation includes source_url. PubMed fallback link always present.
    """
    from svc.internalization import get_internalization
    return await get_internalization(gene)


@router.get("/shedding")
async def shedding_endpoint(
    gene: str = Query(..., min_length=1),
):
    """Check ectodomain shedding risk via UniProt PTM/Processing section.
    No LLM. Confirmed shedding = score 0.0 (bad). No annotation = score up to 0.9.
    Note: MEROPS is offline (HTTP 410). UniProt PTM is the current standard.
    Source URL on every evidence item. PubMed fallback always present.
    """
    from svc.shedding import get_shedding
    return await get_shedding(gene)


@router.get("/homology")
async def homology_endpoint(
    gene: str = Query(..., min_length=1),
):
    """Cross-species sequence homology via Ensembl Compara REST API.
    Species: Mouse, Rat, Cynomolgus, Rhesus (ICH S6(R1) preclinical chain).
    Returns % identity per species with source URLs. Parallel queries.
    Always includes data_gap_note about binding pocket conservation limit.
    """
    from svc.homology import get_homology
    return await get_homology(gene)


# ---------------------------------------------------------------------------
# Phase 2 stubs — scoring engine
# ---------------------------------------------------------------------------

@router.post("/score")
async def score_endpoint(req: ScoreRequest):
    """Run all 4 dimensions in parallel for one gene. Compute weighted total.
    Default weights: Expression 35%, Internalization 25%, Shedding 20%, Homology 20%.
    If cell type is ambiguous: returns requires_confirmation=True + candidates list.
    """
    from svc.scoring_engine import score_gene
    return await score_gene(req.gene, req.cell_type, req.weights)


@router.post("/batch")
async def batch_endpoint(req: BatchRequest):
    """Run screening for multiple genes, return list sorted by weighted total.
    Top-3 narrative is AI-generated (labeled amber_callout=True in response).
    Genes processed in parallel batches of 5.
    """
    from svc.scoring_engine import score_batch
    return await score_batch(req.genes, req.cell_type, req.weights)
