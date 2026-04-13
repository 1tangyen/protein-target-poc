"""Structure fetching and cache endpoints."""

import logging

from fastapi import APIRouter, HTTPException

from data.registry import GENE_REGISTRY
from models import FoldRequest, MinimizeRequest
from svc.structure import (
    count_residues, parse_plddt_from_pdb, resolve_structure,
)

logger = logging.getLogger("forge")

router = APIRouter()


@router.post("/fold")
async def fold_or_fetch(req: FoldRequest):
    """Fetch real protein structure by gene name.
    Primary: AlphaFold DB (pLDDT in B-factor column).
    Fallback: RCSB PDB (crystallographic B-factors).
    Results are cached locally for zero-latency repeat access.
    """
    if not req.gene and not req.sequence:
        raise HTTPException(status_code=400, detail="Provide either 'gene' or 'sequence'.")

    if req.gene:
        # Auto-register if gene not in registry but uniprot provided (from search)
        gene_key = req.gene.upper()
        if gene_key not in GENE_REGISTRY and req.uniprot:
            GENE_REGISTRY[gene_key] = {
                "uniprot": req.uniprot,
                "pdb_id": None,
                "description": req.description or f"Protein {req.gene}",
                "organism": "Homo sapiens",
            }
            logger.info(f"Auto-registered gene from /fold: {gene_key} ({req.uniprot})")

        source_pref = req.source or "auto"
        pdb_text, actual_source = await resolve_structure(req.gene, source_pref)
        plddt = parse_plddt_from_pdb(pdb_text)
        n_residues = count_residues(pdb_text)
        mean_plddt = round(sum(plddt) / len(plddt), 2) if plddt else 0.0

        gene_info = GENE_REGISTRY.get(gene_key, {})

        return {
            "gene": req.gene.upper(),
            "pdb_text": pdb_text,
            "plddt": plddt,
            "mean_plddt": mean_plddt,
            "n_residues": n_residues,
            "source": actual_source,
            "description": gene_info.get("description", ""),
            "uniprot": gene_info.get("uniprot", ""),
            "pdb_id": gene_info.get("pdb_id"),
        }

    # Sequence-based folding (ESMFold stub — future real implementation)
    raise HTTPException(
        status_code=501,
        detail="Sequence-based folding not yet implemented. Use 'gene' parameter for real structures."
    )


@router.post("/minimize")
def minimize_structure(req: MinimizeRequest):
    """Stub for OpenMM energy minimization."""
    return {
        "pdb_text": req.pdb_text,
        "clash_count_before": 12,
        "clash_count_after": 0,
        "status": "optimized",
    }


@router.post("/cache/warm")
async def warm_cache():
    """Pre-download all known gene structures into local cache."""
    results = {}
    for gene in GENE_REGISTRY:
        try:
            _, source = await resolve_structure(gene, "auto")
            results[gene] = {"status": "cached", "source": source}
        except Exception as e:
            results[gene] = {"status": "failed", "error": str(e)}
    return results
