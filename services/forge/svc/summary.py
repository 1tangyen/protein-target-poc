"""Literature summary service — /summary endpoint logic."""

from config import MLX_MODEL_ID
from data.locations import PROTEIN_LOCATIONS
from data.registry import GENE_REGISTRY
from llm.engine import run_llm
from llm.parsers import parse_summary_response
from llm.prompts import SUMMARY_SYSTEM_MSG, build_summary_prompt


def build_reference_links(gene: str, uniprot_id: str) -> list[dict]:
    """Build verifiable reference links for a protein — real databases, not LLM-generated."""
    links = []
    if uniprot_id:
        links.append({
            "source": "UniProt",
            "url": f"https://www.uniprot.org/uniprot/{uniprot_id}",
            "description": f"Protein entry — expression, function, subcellular location",
        })
    links.append({
        "source": "ClinicalTrials.gov",
        "url": f"https://clinicaltrials.gov/search?term={gene}+CAR-T&intr=CAR-T",
        "description": f"Search: {gene} CAR-T clinical trials",
    })
    links.append({
        "source": "Human Protein Atlas",
        "url": f"https://www.proteinatlas.org/search/{gene}",
        "description": f"Tissue expression, single-cell RNA data",
    })
    links.append({
        "source": "PubMed",
        "url": f"https://pubmed.ncbi.nlm.nih.gov/?term={gene}+CAR-T+therapy",
        "description": f"Published literature: {gene} + CAR-T",
    })
    links.append({
        "source": "GTeX Portal",
        "url": f"https://gtexportal.org/home/gene/{gene}",
        "description": f"Normal tissue gene expression (RNA-seq)",
    })
    return links


async def get_summary(gene: str) -> dict:
    """Generate a literature summary for a protein target using LLM."""
    gene_key = gene.upper()
    gene_info = GENE_REGISTRY.get(gene_key, {})
    description = gene_info.get("description", f"Protein {gene}")
    family = gene_info.get("family", "")
    location = PROTEIN_LOCATIONS.get(gene_key, "unknown")

    uniprot_id = gene_info.get("uniprot", "")
    references = build_reference_links(gene_key, uniprot_id)

    user_prompt = build_summary_prompt(gene_key, description, family, location)
    raw = await run_llm(SUMMARY_SYSTEM_MSG, user_prompt, f"summary:{gene_key}")

    if raw:
        parsed = parse_summary_response(raw)
        if parsed:
            return {
                "gene": gene_key,
                "summary": parsed,
                "references": references,
                "source": "mlx",
                "model": MLX_MODEL_ID,
            }

    # Fallback: return description from registry
    return {
        "gene": gene_key,
        "summary": {
            "expression": description if gene_info else "No data available.",
            "clinical_status": "AI model unavailable — no summary generated.",
            "toxicity": "AI model unavailable — no summary generated.",
            "outlook": "AI model unavailable — no summary generated.",
            "key_trials": [],
        },
        "references": references,
        "source": "fallback",
        "model": None,
    }
