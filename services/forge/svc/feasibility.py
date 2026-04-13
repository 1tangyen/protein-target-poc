"""Feasibility assessment service — /feasibility endpoint logic + rule-based fallback."""

from config import MLX_MODEL_ID
from data.locations import PROTEIN_LOCATIONS
from data.registry import GENE_REGISTRY
from llm.engine import run_llm
from llm.parsers import parse_feasibility_response
from llm.prompts import FEASIBILITY_SYSTEM_MSG, build_feasibility_prompt


async def assess_feasibility(gene: str) -> dict:
    """Quick GO / CAUTION / NO-GO assessment of a protein as a CAR-T target."""
    gene_key = gene.upper()
    gene_info = GENE_REGISTRY.get(gene_key, {})
    description = gene_info.get("description", f"Protein {gene}")
    location = PROTEIN_LOCATIONS.get(gene_key, "unknown")

    user_prompt = build_feasibility_prompt(gene_key, description, location)
    raw = await run_llm(FEASIBILITY_SYSTEM_MSG, user_prompt, f"feasibility:{gene_key}")

    if raw:
        parsed = parse_feasibility_response(raw)
        if parsed:
            return {
                "gene": gene_key,
                "assessment": parsed,
                "source": "mlx",
                "model": MLX_MODEL_ID,
            }

    # Fallback: rule-based verdict from location data
    if "intracellular" in location.lower():
        verdict = "NO-GO"
        rec = f"{gene_key} is intracellular and cannot be targeted by CAR-T."
    elif any(kw in location.lower() for kw in ["all t cells", "all white blood cells", "stem cell"]):
        verdict = "NO-GO"
        rec = f"{gene_key} is expressed on essential immune/stem cells — unacceptable toxicity risk."
    elif any(kw in location.lower() for kw in ["broadly expressed", "cardiac", "epithelial", "peripheral nerves"]):
        verdict = "CAUTION"
        rec = f"{gene_key} has broad normal tissue expression — significant off-tumor toxicity risk."
    elif "cell surface" in location.lower():
        verdict = "CAUTION"
        rec = f"{gene_key} is surface-expressed but AI model unavailable for full assessment."
    else:
        verdict = "CAUTION"
        rec = f"Insufficient data on {gene_key} — manual review recommended."

    return {
        "gene": gene_key,
        "assessment": {
            "verdict": verdict,
            "confidence": 0.0,
            "surface_expression": {"present": "intracellular" not in location.lower(), "detail": location},
            "tumor_specificity": {"adequate": False, "detail": "AI model unavailable."},
            "known_toxicity": {"severe": False, "detail": "AI model unavailable."},
            "antigen_escape": {"risk": "unknown", "detail": "AI model unavailable."},
            "recommendation": rec,
        },
        "source": "fallback",
        "model": None,
    }
