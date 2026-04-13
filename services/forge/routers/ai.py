"""AI function endpoints — feasibility, summary, dossier, expression, risks (+ legacy score/compare/rank)."""

from fastapi import APIRouter, HTTPException, Query

from models import CompareRequest, RankRequest, ScoreRequest
from svc.compare import compare_targets
from svc.dossier import get_dossier
from svc.expression import get_expression
from svc.feasibility import assess_feasibility
from svc.ranking import explain_ranking
from svc.risks_static_legacy import assess_risks
from svc.scoring_llm_legacy import score_target
from svc.summary import get_summary

router = APIRouter()


@router.post("/score")
async def score_endpoint(req: ScoreRequest):
    """Score a protein target using local LLM (MLX) with reasoning.
    Falls back to fixture scores if model not available.
    Zero cloud cost — all inference runs on Apple Silicon.
    """
    return await score_target(req.gene, req.context, req.force_llm)


@router.post("/compare")
async def compare_endpoint(req: CompareRequest):
    """Head-to-head comparison of two protein targets using LLM reasoning."""
    return await compare_targets(req.gene_a, req.gene_b, req.context)


@router.get("/summary")
async def summary_endpoint(gene: str = Query(..., min_length=1, description="Gene name")):
    """Generate a literature summary for a protein target using LLM."""
    return await get_summary(gene)


@router.post("/rank-explain")
async def rank_explain_endpoint(req: RankRequest):
    """Explain why the top-ranked candidates are preferred, with per-target advantages."""
    if len(req.candidates) < 2:
        raise HTTPException(status_code=400, detail="Need at least 2 candidates to rank.")
    return await explain_ranking(req.candidates, req.context)


@router.get("/feasibility")
async def feasibility_endpoint(gene: str = Query(..., min_length=1, description="Gene name")):
    """Quick GO / CAUTION / NO-GO assessment of a protein as a CAR-T target."""
    return await assess_feasibility(gene)


@router.get("/dossier")
async def dossier_endpoint(gene: str = Query(..., min_length=1, description="Gene name")):
    """Generate a structured research dossier — mechanism, relevance, unknowns, gaps."""
    return await get_dossier(gene)


@router.get("/expression")
async def expression_endpoint(
    gene: str = Query(..., min_length=1, description="Gene name"),
    uniprot: str = Query(None, description="UniProt accession (optional, auto-resolved)"),
):
    """Fetch real tissue expression data from UniProt API. No LLM."""
    return await get_expression(gene, uniprot)


@router.get("/risks")
def risks_endpoint(gene: str = Query(..., min_length=1, description="Gene name")):
    """Rule-based risk flags — no LLM, instant response."""
    return assess_risks(gene)
