"""UniProt live search, gene parsing helpers, and family browsing."""

import logging

import httpx
from fastapi import HTTPException

from config import HTTP_TIMEOUT, SKIP_SSL, UNIPROT_ENTRY_URL, UNIPROT_SEARCH_URL
from data.registry import GENE_REGISTRY

logger = logging.getLogger("forge")


def _parse_gene_names(gene_names_field: dict) -> tuple[str, list[str]]:
    """Extract primary gene name and aliases from UniProt geneName field."""
    primary = ""
    aliases = []
    for entry in gene_names_field:
        gene_name_values = entry.get("geneName", {})
        synonyms = entry.get("synonyms", [])
        if gene_name_values:
            name = gene_name_values.get("value", "")
            if not primary:
                primary = name
            else:
                aliases.append(name)
        for syn in synonyms:
            aliases.append(syn.get("value", ""))
    return primary, aliases


def _parse_protein_name(protein_desc: dict) -> str:
    """Extract recommended protein name from UniProt proteinDescription."""
    rec = protein_desc.get("recommendedName", {})
    full = rec.get("fullName", {})
    return full.get("value", "Unknown protein")


def _parse_families(comments: list[dict]) -> str:
    """Extract protein family string from UniProt comments (SIMILARITY type)."""
    for comment in comments:
        if comment.get("commentType") == "SIMILARITY":
            texts = comment.get("texts", [])
            if texts:
                raw = texts[0].get("value", "")
                return raw.replace("Belongs to the ", "").rstrip(".")
    return ""


async def search_proteins(q: str, limit: int) -> dict:
    """Search UniProt for human proteins."""
    params = {
        "query": f"({q}) AND (organism_id:9606)",
        "fields": "accession,gene_names,protein_name,organism_name,protein_families",
        "size": limit,
        "format": "json",
    }

    try:
        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT, verify=not SKIP_SSL) as client:
            resp = await client.get(UNIPROT_SEARCH_URL, params=params)
            if resp.status_code != 200:
                logger.warning(f"UniProt search failed: {resp.status_code}")
                raise HTTPException(status_code=502, detail=f"UniProt API returned {resp.status_code}")

            data = resp.json()
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="UniProt search timed out")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"UniProt search error: {e}")
        raise HTTPException(status_code=502, detail="Failed to reach UniProt API")

    results = []
    for entry in data.get("results", []):
        gene_names_field = entry.get("genes", [])
        primary_gene, aliases = _parse_gene_names(gene_names_field)

        protein_desc = entry.get("proteinDescription", {})
        protein_name = _parse_protein_name(protein_desc)

        comments = entry.get("comments", [])
        family = _parse_families(comments)

        accession = entry.get("primaryAccession", "")

        results.append({
            "gene": primary_gene or accession,
            "aliases": aliases,
            "uniprot": accession,
            "name": protein_name,
            "family": family,
            "organism": "Homo sapiens",
            "registered": primary_gene.upper() in GENE_REGISTRY if primary_gene else False,
        })

    return {
        "results": results,
        "total": len(results),
        "query": q,
    }


async def register_gene(gene: str, uniprot: str, name: str, family: str) -> dict:
    """Register a searched protein into the gene registry."""
    key = gene.upper()
    if key in GENE_REGISTRY:
        return {"status": "already_registered", "gene": key}

    GENE_REGISTRY[key] = {
        "uniprot": uniprot,
        "pdb_id": None,
        "description": name or f"Protein {gene}",
        "organism": "Homo sapiens",
        "family": family,
    }
    logger.info(f"Registered new gene: {key} ({uniprot})")
    return {"status": "registered", "gene": key, "uniprot": uniprot}


async def get_protein_family(uniprot: str) -> dict:
    """Get protein family members for a given UniProt entry."""
    entry_url = UNIPROT_ENTRY_URL.format(accession=uniprot)
    params = {"fields": "accession,gene_names,protein_name,protein_families", "format": "json"}

    try:
        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT, verify=not SKIP_SSL) as client:
            resp = await client.get(entry_url, params=params)
            if resp.status_code != 200:
                raise HTTPException(status_code=404, detail=f"UniProt entry {uniprot} not found")

            entry = resp.json()
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"UniProt entry fetch error: {e}")
        raise HTTPException(status_code=502, detail="Failed to reach UniProt API")

    comments = entry.get("comments", [])
    family_str = _parse_families(comments)

    if not family_str:
        return {
            "family": "Unknown",
            "source_gene": uniprot,
            "members": [],
        }

    family_parts = [p.strip() for p in family_str.split(".") if p.strip()]
    search_family = family_parts[-1] if family_parts else family_str
    display_family = " > ".join(family_parts) if len(family_parts) > 1 else family_str

    search_params = {
        "query": f'(family:"{search_family}") AND (organism_id:9606)',
        "fields": "accession,gene_names,protein_name",
        "size": 10,
        "format": "json",
    }

    members = []
    seen_genes: set[str] = set()
    try:
        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT, verify=not SKIP_SSL) as client:
            resp = await client.get(UNIPROT_SEARCH_URL, params=search_params)
            if resp.status_code == 200:
                data = resp.json()
                for m in data.get("results", []):
                    acc = m.get("primaryAccession", "")
                    gene_names = m.get("genes", [])
                    primary, _ = _parse_gene_names(gene_names)
                    prot_desc = m.get("proteinDescription", {})
                    prot_name = _parse_protein_name(prot_desc)

                    if acc == uniprot:
                        continue
                    gene_key = (primary or acc).upper()
                    if gene_key in seen_genes:
                        continue
                    seen_genes.add(gene_key)

                    members.append({
                        "gene": primary or acc,
                        "uniprot": acc,
                        "name": prot_name,
                    })
    except Exception as e:
        logger.warning(f"Family search failed: {e}")

    return {
        "family": display_family,
        "source_uniprot": uniprot,
        "members": members,
    }
