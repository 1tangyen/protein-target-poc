"""Target Dossier service — structured research brief via LLM.

Replaces the superficial 4D scoring with a prose-based research summary
that a scientist can actually read and judge.
"""

from config import MLX_MODEL_ID
from data.locations import PROTEIN_LOCATIONS
from data.registry import GENE_REGISTRY
from llm.engine import run_llm
from llm.parsers import parse_dossier_response
from llm.prompts import DOSSIER_SYSTEM_MSG, build_dossier_prompt


async def get_dossier(gene: str) -> dict:
    """Generate a structured research dossier for a protein target."""
    gene_key = gene.upper()
    gene_info = GENE_REGISTRY.get(gene_key, {})
    description = gene_info.get("description", f"Protein {gene}")
    family = gene_info.get("family", "")
    location = PROTEIN_LOCATIONS.get(gene_key, "unknown")

    user_prompt = build_dossier_prompt(gene_key, description, family, location)
    raw = await run_llm(DOSSIER_SYSTEM_MSG, user_prompt, f"dossier:{gene_key}")

    if raw:
        parsed = parse_dossier_response(raw)
        if parsed:
            return {
                "gene": gene_key,
                "dossier": parsed,
                "source": "mlx",
                "model": MLX_MODEL_ID,
            }

    # Fallback — minimal info from registry
    return {
        "gene": gene_key,
        "dossier": {
            "mechanism": description if gene_info else "No data available.",
            "therapeutic_relevance": "AI model unavailable — no dossier generated.",
            "key_unknowns": "AI model unavailable.",
            "research_gaps": "AI model unavailable.",
        },
        "source": "fallback",
        "model": None,
    }
