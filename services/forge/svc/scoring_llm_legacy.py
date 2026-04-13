"""AI scoring service — /score endpoint logic."""

import logging

from config import MLX_MODEL_ID
from data.fixtures import FALLBACK_SCORES, load_fixture_scores
from data.registry import GENE_REGISTRY
from llm.engine import run_llm
from llm.parsers import parse_score_response
from llm.prompts import SCORE_SYSTEM_MSG, build_score_prompt

logger = logging.getLogger("forge")


async def score_target(gene: str, context: str, force_llm: bool) -> dict:
    """Score a protein target using local LLM (MLX) with reasoning.
    Falls back to fixture scores if model not available.
    """
    gene_key = gene.upper()
    gene_info = GENE_REGISTRY.get(gene_key, {})
    description = gene_info.get("description", f"Protein {gene}")
    family = gene_info.get("family", "")

    # Check fixture first (instant response for known proteins)
    if not force_llm:
        fixtures = load_fixture_scores()
        matrix = fixtures.get("matrix", fixtures)  # support both flat and nested format
        if gene_key in matrix:
            fixture = matrix[gene_key]
            return {
                "gene": gene_key,
                "scores": {
                    dim: {"score": fixture.get(dim, 0.7), "reasoning": "Pre-computed score from curated dataset."}
                    for dim in ["safety", "efficacy", "stability", "logic_gate"]
                },
                "source": "fixture",
                "model": None,
            }

    # Try MLX scoring
    user_prompt = build_score_prompt(gene_key, description, family, context)
    raw_output = await run_llm(SCORE_SYSTEM_MSG, user_prompt, f"score:{gene_key}")

    if raw_output is None:
        return {
            "gene": gene_key,
            "scores": FALLBACK_SCORES,
            "source": "fallback",
            "model": None,
        }

    parsed = parse_score_response(raw_output)
    if parsed:
        return {
            "gene": gene_key,
            "scores": parsed,
            "source": "mlx",
            "model": MLX_MODEL_ID,
        }
    else:
        logger.warning(f"Failed to parse MLX output for {gene_key}. Using fallback.")
        return {
            "gene": gene_key,
            "scores": FALLBACK_SCORES,
            "source": "fallback_parse_error",
            "model": MLX_MODEL_ID,
            "raw_output": raw_output[:500],
        }
