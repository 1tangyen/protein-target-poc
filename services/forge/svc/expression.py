"""Expression profile service — fetches real tissue expression from UniProt API.

No LLM involved. Returns structured data for the frontend to render as a
tissue expression chart. Falls back to PROTEIN_LOCATIONS if UniProt is unreachable.
"""

import logging

import httpx

from config import SKIP_SSL
from data.locations import PROTEIN_LOCATIONS
from data.registry import GENE_REGISTRY

logger = logging.getLogger("forge")

UNIPROT_API = "https://rest.uniprot.org/uniprotkb"


async def get_expression(gene: str, uniprot: str | None = None) -> dict:
    """Fetch tissue expression and subcellular location from UniProt."""
    gene_key = gene.upper()

    # Resolve UniProt accession
    accession = uniprot
    if not accession:
        gene_info = GENE_REGISTRY.get(gene_key, {})
        accession = gene_info.get("uniprot")

    result = {
        "gene": gene_key,
        "uniprot": accession or "",
        "subcellular_locations": [],
        "tissue_specificity": "",
        "function_summary": "",
        "mass_kda": None,
        "length": None,
        "source": "fallback",
    }

    if not accession:
        # No UniProt ID — use location dict as fallback
        loc = PROTEIN_LOCATIONS.get(gene_key, "")
        if loc:
            result["subcellular_locations"] = [loc]
        return result

    try:
        async with httpx.AsyncClient(timeout=15.0, verify=not SKIP_SSL) as client:
            resp = await client.get(
                f"{UNIPROT_API}/{accession}.json",
                headers={"Accept": "application/json"},
            )
            if resp.status_code != 200:
                logger.warning(f"UniProt API returned {resp.status_code} for {accession}")
                loc = PROTEIN_LOCATIONS.get(gene_key, "")
                if loc:
                    result["subcellular_locations"] = [loc]
                return result

            data = resp.json()

            # Extract subcellular locations
            for comment in data.get("comments", []):
                if comment.get("commentType") == "SUBCELLULAR LOCATION":
                    for sub_loc in comment.get("subcellularLocations", []):
                        loc_val = sub_loc.get("location", {}).get("value", "")
                        if loc_val:
                            result["subcellular_locations"].append(loc_val)

            # Extract tissue specificity
            for comment in data.get("comments", []):
                if comment.get("commentType") == "TISSUE SPECIFICITY":
                    texts = comment.get("texts", [])
                    if texts:
                        result["tissue_specificity"] = texts[0].get("value", "")

            # Extract function
            for comment in data.get("comments", []):
                if comment.get("commentType") == "FUNCTION":
                    texts = comment.get("texts", [])
                    if texts:
                        result["function_summary"] = texts[0].get("value", "")

            # Extract sequence info
            seq_info = data.get("sequence", {})
            if seq_info:
                result["length"] = seq_info.get("length")
                mass = seq_info.get("molWeight")
                if mass:
                    result["mass_kda"] = round(mass / 1000, 1)

            result["source"] = "uniprot"

    except Exception as e:
        logger.error(f"UniProt fetch failed for {accession}: {e}")
        loc = PROTEIN_LOCATIONS.get(gene_key, "")
        if loc:
            result["subcellular_locations"] = [loc]

    return result
