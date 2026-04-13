"""UniProt search, gene registration, and family browsing endpoints."""

from fastapi import APIRouter, Query

from svc.search import get_protein_family, register_gene, search_proteins

router = APIRouter()


@router.get("/search")
async def search_endpoint(
    q: str = Query(..., min_length=2, description="Gene name or protein keyword"),
    limit: int = Query(10, ge=1, le=25),
):
    """Search UniProt for human proteins. Returns gene names, families, UniProt IDs.
    Public API, no auth needed, zero cost.
    """
    return await search_proteins(q, limit)


@router.post("/register")
async def register_endpoint(
    gene: str = Query(...), uniprot: str = Query(...),
    name: str = Query(""), family: str = Query(""),
):
    """Register a searched protein into the gene registry so /fold can fetch its structure.
    Called automatically when user selects a search result.
    """
    return await register_gene(gene, uniprot, name, family)


@router.get("/family")
async def family_endpoint(
    uniprot: str = Query(..., description="UniProt accession ID"),
):
    """Get protein family members for a given UniProt entry.
    Queries UniProt for the entry's family, then searches for other members.
    """
    return await get_protein_family(uniprot)
