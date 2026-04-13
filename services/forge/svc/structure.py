"""PDB parsing, AlphaFold/RCSB structure fetching, and local cache."""

import logging
from typing import Optional

import httpx
from fastapi import HTTPException

from config import (
    ALPHAFOLD_API, ALPHAFOLD_URL, CACHE_DIR, HTTP_TIMEOUT, RCSB_URL, SKIP_SSL,
)
from data.registry import GENE_REGISTRY

logger = logging.getLogger("forge")


def parse_plddt_from_pdb(pdb_text: str) -> list[float]:
    """Extract per-residue pLDDT from B-factor column of PDB.
    For AlphaFold structures, B-factor IS the pLDDT score.
    Returns one value per residue (averaged over atoms in that residue).
    """
    residue_bfactors: dict[int, list[float]] = {}
    for line in pdb_text.splitlines():
        if not line.startswith("ATOM"):
            continue
        try:
            res_seq = int(line[22:26].strip())
            bfactor = float(line[60:66].strip())
            if res_seq not in residue_bfactors:
                residue_bfactors[res_seq] = []
            residue_bfactors[res_seq].append(bfactor)
        except (ValueError, IndexError):
            continue

    if not residue_bfactors:
        return []

    plddt = []
    for res_seq in sorted(residue_bfactors.keys()):
        vals = residue_bfactors[res_seq]
        plddt.append(round(sum(vals) / len(vals), 2))

    return plddt


def count_residues(pdb_text: str) -> int:
    """Count unique residues in PDB."""
    residues = set()
    for line in pdb_text.splitlines():
        if line.startswith("ATOM"):
            try:
                chain = line[21]
                res_seq = int(line[22:26].strip())
                residues.add((chain, res_seq))
            except (ValueError, IndexError):
                continue
    return len(residues)


async def fetch_alphafold(uniprot_id: str) -> Optional[str]:
    """Fetch structure from AlphaFold DB. Returns PDB text or None.
    Tries versioned URL first, falls back to API to discover latest version.
    """
    cache_file = CACHE_DIR / f"AF-{uniprot_id}.pdb"

    if cache_file.exists():
        logger.info(f"Cache hit: {cache_file}")
        return cache_file.read_text()

    url = ALPHAFOLD_URL.format(uniprot=uniprot_id)
    logger.info(f"Fetching AlphaFold: {url}")
    try:
        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT, verify=not SKIP_SSL) as client:
            resp = await client.get(url)
            if resp.status_code == 200 and "ATOM" in resp.text:
                cache_file.write_text(resp.text)
                logger.info(f"Cached AlphaFold structure: {cache_file} ({count_residues(resp.text)} residues)")
                return resp.text

            # If v6 failed, query API for latest version
            if resp.status_code == 404:
                logger.info(f"v6 not found, querying AlphaFold API for {uniprot_id}...")
                api_resp = await client.get(ALPHAFOLD_API.format(uniprot=uniprot_id))
                if api_resp.status_code == 200:
                    entries = api_resp.json()
                    if entries and isinstance(entries, list):
                        latest = entries[0].get("latestVersion", 4)
                        alt_url = f"https://alphafold.ebi.ac.uk/files/AF-{uniprot_id}-F1-model_v{latest}.pdb"
                        logger.info(f"Trying AlphaFold v{latest}: {alt_url}")
                        alt_resp = await client.get(alt_url)
                        if alt_resp.status_code == 200 and "ATOM" in alt_resp.text:
                            cache_file.write_text(alt_resp.text)
                            logger.info(f"Cached AlphaFold v{latest}: {cache_file}")
                            return alt_resp.text

            logger.warning(f"AlphaFold returned status {resp.status_code} for {uniprot_id}")
    except Exception as e:
        logger.warning(f"AlphaFold fetch failed for {uniprot_id}: {e}")

    return None


async def fetch_rcsb(pdb_id: str) -> Optional[str]:
    """Fetch structure from RCSB PDB. Returns PDB text or None."""
    cache_file = CACHE_DIR / f"RCSB-{pdb_id}.pdb"

    if cache_file.exists():
        logger.info(f"Cache hit: {cache_file}")
        return cache_file.read_text()

    url = RCSB_URL.format(pdb_id=pdb_id)
    logger.info(f"Fetching RCSB: {url}")
    try:
        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT, verify=not SKIP_SSL) as client:
            resp = await client.get(url)
            if resp.status_code == 200 and "ATOM" in resp.text:
                cache_file.write_text(resp.text)
                logger.info(f"Cached RCSB structure: {cache_file} ({count_residues(resp.text)} residues)")
                return resp.text
            logger.warning(f"RCSB returned status {resp.status_code} for {pdb_id}")
    except Exception as e:
        logger.warning(f"RCSB fetch failed for {pdb_id}: {e}")

    return None


async def resolve_structure(gene: str, source: str = "auto") -> tuple[str, str]:
    """Resolve gene name to real PDB structure.
    Returns (pdb_text, actual_source).
    Tries AlphaFold first (has pLDDT), then RCSB fallback.
    Supports both hardcoded and dynamically registered genes.
    """
    info = GENE_REGISTRY.get(gene.upper())
    if not info:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown gene '{gene}'. Search first via /search, then select to register."
        )

    uniprot = info["uniprot"]
    pdb_id = info.get("pdb_id")

    # AlphaFold first (unless explicitly requesting RCSB)
    if source in ("alphafold", "auto") and uniprot:
        pdb_text = await fetch_alphafold(uniprot)
        if pdb_text:
            return pdb_text, "alphafold"

    # RCSB fallback
    if source in ("rcsb", "auto") and pdb_id:
        pdb_text = await fetch_rcsb(pdb_id)
        if pdb_text:
            return pdb_text, "rcsb"

    raise HTTPException(
        status_code=503,
        detail=f"Could not fetch structure for {gene} from any source. Check network."
    )
