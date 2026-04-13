"""Rank explanation service — /rank-explain endpoint logic.
Contains the single canonical weighted_score() helper used across the codebase.
"""

from config import MLX_MODEL_ID
from llm.engine import run_llm
from llm.parsers import parse_rank_response
from llm.prompts import RANK_SYSTEM_MSG, build_rank_prompt


def weighted_score(candidate: dict) -> float:
    """Compute weighted average score (equal weights) for a candidate.
    Single definition — used by both prompt builder and endpoint.
    """
    s = candidate.get("scores", {})
    vals = [s.get(d, 0) for d in ["safety", "efficacy", "stability", "logic_gate"]]
    return sum(vals) / len(vals) if vals else 0


async def explain_ranking(candidates: list[dict], context: str) -> dict:
    """Explain why the top-ranked candidates are preferred, with per-target advantages."""
    ranked = sorted(candidates, key=weighted_score, reverse=True)
    top_n = min(3, len(ranked))

    user_prompt = build_rank_prompt(candidates, context)
    raw = await run_llm(RANK_SYSTEM_MSG, user_prompt, f"rank:{len(candidates)}_candidates")

    if raw:
        parsed = parse_rank_response(raw)
        if parsed:
            return {
                "ranking": [
                    {"gene": c["gene"], "rank": i + 1, "weighted_score": round(weighted_score(c), 3)}
                    for i, c in enumerate(ranked)
                ],
                "explanation": parsed,
                "source": "mlx",
                "model": MLX_MODEL_ID,
            }

    # Fallback: numeric ranking only
    return {
        "ranking": [
            {"gene": c["gene"], "rank": i + 1, "weighted_score": round(weighted_score(c), 3)}
            for i, c in enumerate(ranked)
        ],
        "explanation": {
            "summary": "Ranked by weighted average of safety, efficacy, stability, and logic_gate scores.",
            "top_3": [
                {"gene": ranked[i]["gene"], "rank": i + 1, "advantage": "Ranked by weighted score (AI unavailable)."}
                for i in range(top_n)
            ],
        },
        "source": "fallback",
        "model": None,
    }
