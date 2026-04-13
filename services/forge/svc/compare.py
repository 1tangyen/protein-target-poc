"""Target comparison service — /compare endpoint logic."""

from config import MLX_MODEL_ID
from llm.engine import run_llm
from llm.parsers import parse_compare_response
from llm.prompts import COMPARE_SYSTEM_MSG, build_compare_prompt

COMPARE_FALLBACK_MSG = "AI model unavailable — showing numeric comparison only."


async def compare_targets(gene_a: str, gene_b: str, context: str) -> dict:
    """Head-to-head comparison of two protein targets using LLM reasoning."""
    gene_a = gene_a.upper()
    gene_b = gene_b.upper()

    user_prompt = build_compare_prompt(gene_a, gene_b, context)
    raw = await run_llm(COMPARE_SYSTEM_MSG, user_prompt, f"compare:{gene_a}_vs_{gene_b}")

    if raw:
        parsed = parse_compare_response(raw, gene_a, gene_b)
        if parsed:
            return {
                "gene_a": gene_a,
                "gene_b": gene_b,
                "comparison": parsed,
                "source": "mlx",
                "model": MLX_MODEL_ID,
            }

    # Fallback: no LLM reasoning, just indicate unavailable
    return {
        "gene_a": gene_a,
        "gene_b": gene_b,
        "comparison": {
            dim: {"winner": "unknown", "reasoning": COMPARE_FALLBACK_MSG}
            for dim in ["safety", "efficacy", "stability", "logic_gate", "overall"]
        },
        "source": "fallback",
        "model": None,
    }
