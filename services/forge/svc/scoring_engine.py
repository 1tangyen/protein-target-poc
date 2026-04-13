"""Deterministic Weighted Scoring Engine — Phase 2.1

No LLM for scores. Pure math.

Default weights (scientist-adjustable via Scoring Settings panel):
    Expression & Specificity:  35%
    Internalization:           25%
    Shedding Risk:             20%
    Species Homology:          20%

Score direction (all 0-1, higher = better):
    expression_score:      high = tissue/cell-type specific
    internalization_score: high = confirmed internalization
    shedding_score:        high = NO shedding (0.0 = confirmed shedding = drug sink = bad)
    homology_score:        high = conserved across preclinical species

AI usage (2 places, both labeled in response):
    1. Target Engagement Risk: LLM reads UniProt function text, writes 1-sentence judgment.
       Input: UniProt comments[FUNCTION].text (fetched deterministically).
       Label: ai_generated=True, ai_input="UniProt function annotation"
    2. Top-N batch narrative: LLM reads all 4 dimension scores, writes ranking explanation.
       Input: scored breakdown dict (all deterministic values).
       Label: ai_generated=True, ai_input="deterministic dimension scores"
"""

import logging

from svc.expression_hpa import get_expression_hpa
from svc.internalization import get_internalization
from svc.shedding import get_shedding
from svc.homology import get_homology

logger = logging.getLogger("forge")

DEFAULT_WEIGHTS = {
    "expression":      0.35,
    "internalization": 0.25,
    "shedding":        0.20,
    "homology":        0.20,
}


def validate_weights(weights: dict) -> dict:
    """Validate and normalize weights dict. Returns validated weights.

    Raises ValueError if weights don't sum to ~1.0 or contain invalid values.
    """
    required = {"expression", "internalization", "shedding", "homology"}
    missing = required - set(weights.keys())
    if missing:
        raise ValueError(f"Missing weight keys: {missing}")

    for k, v in weights.items():
        if not isinstance(v, (int, float)) or v < 0:
            raise ValueError(f"Weight '{k}' must be a non-negative number, got {v!r}")

    total = sum(weights[k] for k in required)
    if abs(total - 1.0) > 0.01:
        raise ValueError(f"Weights must sum to 1.0, got {total:.3f}")

    return {k: weights[k] for k in required}


def compute_weighted_score(
    expression_score: float,
    internalization_score: float,
    shedding_score: float,
    homology_score: float,
    weights: dict | None = None,
) -> dict:
    """Compute weighted total from 4 dimension scores.

    Args:
        expression_score:      0-1, higher = more specific expression
        internalization_score: 0-1, higher = confirmed internalization
        shedding_score:        0-1, 0=confirmed shedding (bad), 1=no shedding
        homology_score:        0-1, higher = better cross-species conservation
        weights:               Optional override. Defaults to DEFAULT_WEIGHTS.

    Returns:
        Dict with total, per-dimension breakdown, weights_used, formula string.
    """
    w = validate_weights(weights or DEFAULT_WEIGHTS)

    contributions = {
        "expression":      round(expression_score      * w["expression"],      3),
        "internalization": round(internalization_score * w["internalization"], 3),
        "shedding":        round(shedding_score        * w["shedding"],        3),
        "homology":        round(homology_score        * w["homology"],        3),
    }
    total = round(sum(contributions.values()), 3)

    return {
        "total": total,
        "breakdown": {
            dim: {
                "raw_score": round(score, 3),
                "weight": w[dim],
                "contribution": contributions[dim],
            }
            for dim, score in [
                ("expression",      expression_score),
                ("internalization", internalization_score),
                ("shedding",        shedding_score),
                ("homology",        homology_score),
            ]
        },
        "weights_used": w,
        "formula": (
            f"E×{w['expression']} + I×{w['internalization']} "
            f"+ S×{w['shedding']} + H×{w['homology']}"
        ),
    }


async def score_gene(gene: str, cell_type: str, weights: dict | None = None) -> dict:
    """Run all 4 screening dimensions for one gene and compute weighted score.

    Runs expression, internalization, shedding, and homology queries in parallel.

    Args:
        gene:      Gene symbol (e.g. "CD19")
        cell_type: Target cell type free text (e.g. "B cell")
        weights:   Optional weight override dict

    Returns:
        Structured dict with all 4 dimension results and weighted score.
        If expression requires_confirmation=True, score is partial (3 dimensions).
    """
    import asyncio

    # Run all 4 dimensions in parallel
    expr_task = get_expression_hpa(gene, cell_type)
    intr_task = get_internalization(gene)
    shed_task = get_shedding(gene)
    homo_task = get_homology(gene)

    expr, intr, shed, homo = await asyncio.gather(
        expr_task, intr_task, shed_task, homo_task
    )

    # Extract scores (with graceful fallback for unresolved/api_error)
    expr_score = expr.get("expression_score") or 0.0
    requires_confirmation = expr.get("requires_confirmation", False)

    intr_score = intr.get("internalization", {}).get("score_0_1", 0.0)
    shed_score = shed.get("shedding", {}).get("score_0_1", 0.5)
    homo_score = homo.get("homology_score", 0.0)

    # Compute weighted score
    try:
        score_info = compute_weighted_score(
            expr_score, intr_score, shed_score, homo_score, weights
        )
    except ValueError as e:
        score_info = {"error": str(e), "total": None}

    return {
        "gene": gene.upper(),
        "cell_type": cell_type,
        "requires_confirmation": requires_confirmation,
        "cell_type_candidates": expr.get("cell_type_candidates", []),
        "dimensions": {
            "expression":      expr,
            "internalization": intr,
            "shedding":        shed,
            "homology":        homo,
        },
        "scores": {
            "expression":      expr_score,
            "internalization": intr_score,
            "shedding":        shed_score,
            "homology":        homo_score,
        },
        "weighted_score": score_info,
    }


async def score_batch(
    genes: list[str],
    cell_type: str,
    weights: dict | None = None,
) -> dict:
    """Run screening for multiple genes and return ranked list.

    Genes are scored in parallel (up to 5 concurrent to avoid rate limiting).
    Returns list sorted by weighted total descending.

    The top-N narrative is generated by LLM — labeled as ai_generated=True.

    Args:
        genes:     List of gene symbols
        cell_type: Target cell type free text
        weights:   Optional weight override

    Returns:
        Dict with ranked list and optional AI narrative.
    """
    import asyncio

    # Chunk into groups of 5 to avoid overloading APIs
    CHUNK = 5
    all_results = []
    for i in range(0, len(genes), CHUNK):
        chunk = genes[i : i + CHUNK]
        tasks = [score_gene(g, cell_type, weights) for g in chunk]
        chunk_results = await asyncio.gather(*tasks)
        all_results.extend(chunk_results)

    # Sort by weighted total (None scores go to bottom)
    def _sort_key(r: dict) -> float:
        total = r.get("weighted_score", {}).get("total")
        return total if total is not None else -1.0

    ranked = sorted(all_results, key=_sort_key, reverse=True)

    # Add rank numbers
    for i, r in enumerate(ranked):
        r["rank"] = i + 1

    # AI narrative for top-3 (labeled)
    top3 = [r for r in ranked[:3] if r.get("weighted_score", {}).get("total") is not None]
    narrative = await _generate_ranking_narrative(top3, cell_type)

    return {
        "cell_type": cell_type,
        "weights_used": validate_weights(weights or DEFAULT_WEIGHTS),
        "ranked": ranked,
        "top_3_narrative": narrative,
    }


async def _generate_ranking_narrative(
    top3: list[dict],
    cell_type: str,
) -> dict:
    """Generate AI narrative explaining why top-3 candidates rank first.

    Input to LLM: only deterministic scores and dimension statuses.
    No biological facts invented by AI — only synthesizing numbers.

    Returns dict with narrative text and ai metadata.
    """
    if not top3:
        return {"ai_generated": False, "text": "No ranked candidates to summarize."}

    # Build a compact summary of scores for the LLM
    summary_lines = []
    for r in top3:
        s = r.get("scores", {})
        summary_lines.append(
            f"{r['gene']}: expression={s.get('expression',0):.2f}, "
            f"internalization={s.get('internalization',0):.2f}, "
            f"shedding={s.get('shedding',0):.2f}, "
            f"homology={s.get('homology',0):.2f}, "
            f"total={r.get('weighted_score',{}).get('total','?')}"
        )

    try:
        from llm.engine import run_llm
        from llm.prompts import RANK_SYSTEM_MSG

        user_prompt = (
            f"Target cell type for CAR-T: {cell_type}\n\n"
            f"Top-ranked candidate scores (all values are 0-1, higher is better; "
            f"shedding_score: 0=confirmed shedding/bad, 1=no shedding/good):\n"
            + "\n".join(summary_lines)
            + "\n\nIn 2-3 sentences, explain why the top-ranked candidate leads. "
            "Focus only on the score differences — do not invent biological facts."
            ' Reply in this format: {"narrative": "..."}'
        )

        raw = await run_llm(RANK_SYSTEM_MSG, user_prompt, "batch_narrative")
        if raw:
            import json, re
            m = re.search(r'\{.*"narrative".*\}', raw, re.DOTALL)
            if m:
                parsed = json.loads(m.group())
                return {
                    "ai_generated": True,
                    "ai_input": "deterministic dimension scores only",
                    "text": parsed.get("narrative", ""),
                    "amber_callout": True,
                }
    except Exception as exc:
        logger.warning(f"LLM narrative generation failed: {exc}")

    # Fallback: simple deterministic summary
    top = top3[0]
    dims = top.get("scores", {})
    best_dim = max(dims, key=lambda k: dims[k])
    return {
        "ai_generated": False,
        "text": (
            f"{top['gene']} ranks first with total score "
            f"{top.get('weighted_score', {}).get('total', '?')}. "
            f"Strongest dimension: {best_dim} ({dims.get(best_dim, 0):.2f})."
        ),
    }
