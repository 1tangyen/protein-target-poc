"""Cross-Species Homology — Phase 1.4

Data source: Ensembl Compara REST API
    GET https://rest.ensembl.org/homology/symbol/human/{gene}
        ?target_species={ensembl_species}&type=orthologues&format=full
        &content-type=application/json
    Returns: list of homologs with `identity` field (% sequence identity).
    Response: ~10KB per species query.

Note: OrthoDB REST API was evaluated and does NOT return % identity.
      Ensembl Compara is the correct source for sequence % identity.

Target species (fixed 4 — per ICH S6(R1) preclinical species chain):
    Mouse       mus_musculus
    Rat         rattus_norvegicus
    Cynomolgus  macaca_fascicularis
    Rhesus      macaca_mulatta

Binding pocket conservation — Data Gap (explicit, never hidden):
    Pocket conservation requires structural data (PDB) not uniformly available.
    ECD % identity is used as proxy. Always shown on UI.

Homology score:
    homology_score = mean(identity/100 for found species)
    Species with no ortholog: excluded from mean, UI shows "Not found"
    All species not found: score = 0.0

References:
    June CH, Sadelain M. N Engl J Med 2018;379(1):64-73. DOI:10.1056/NEJMra1706169
    ICH S6(R1). EMA/CPMP/ICH/302/95, 2011.
"""

import asyncio
import logging

import httpx

from config import SKIP_SSL

logger = logging.getLogger("forge")

ENSEMBL_HOMOLOGY_URL = "https://rest.ensembl.org/homology/symbol/human/{gene}"

TARGET_SPECIES = [
    {"name": "Mouse",       "ensembl_name": "mus_musculus",       "taxon": 10090},
    {"name": "Rat",         "ensembl_name": "rattus_norvegicus",  "taxon": 10116},
    {"name": "Cynomolgus",  "ensembl_name": "macaca_fascicularis","taxon": 9541},
    {"name": "Rhesus",      "ensembl_name": "macaca_mulatta",     "taxon": 9544},
]

DATA_GAP_NOTE = (
    "Binding pocket conservation requires structural data (PDB) that is not "
    "uniformly available across all candidate receptors. "
    "ECD % identity is used as proxy."
)


# ---------------------------------------------------------------------------
# Per-species homology query
# ---------------------------------------------------------------------------

async def _fetch_species_homology(gene: str, species: dict, client: httpx.AsyncClient) -> dict:
    """Fetch ortholog % identity for one target species."""
    try:
        resp = await client.get(
            ENSEMBL_HOMOLOGY_URL.format(gene=gene),
            params={
                "target_species": species["ensembl_name"],
                "type": "orthologues",
                "format": "full",
                "content-type": "application/json",
            },
            headers={"Content-Type": "application/json"},
        )

        if resp.status_code == 404:
            return {
                "species_name": species["name"],
                "ensembl_name": species["ensembl_name"],
                "taxon": species["taxon"],
                "found": False,
                "identity_pct": None,
                "source_url": None,
                "blast_link": (
                    f"https://blast.ncbi.nlm.nih.gov/blast/Blast.cgi"
                    f"?PROGRAM=blastp&PAGE_TYPE=BlastSearch&QUERY={gene}"
                    f"&DATABASE=nr&HITLIST_SIZE=10"
                ),
            }

        if resp.status_code != 200:
            logger.warning(
                f"Ensembl Compara returned {resp.status_code} for {gene}/{species['ensembl_name']}"
            )
            return {
                "species_name": species["name"],
                "ensembl_name": species["ensembl_name"],
                "taxon": species["taxon"],
                "found": False,
                "identity_pct": None,
                "error": f"HTTP {resp.status_code}",
                "blast_link": (
                    f"https://blast.ncbi.nlm.nih.gov/blast/Blast.cgi"
                    f"?PROGRAM=blastp&PAGE_TYPE=BlastSearch&QUERY={gene}"
                ),
            }

        data = resp.json()
        homologies = data.get("data", [{}])[0].get("homologies", [])

        if not homologies:
            return {
                "species_name": species["name"],
                "ensembl_name": species["ensembl_name"],
                "taxon": species["taxon"],
                "found": False,
                "identity_pct": None,
                "source_url": None,
                "blast_link": (
                    f"https://blast.ncbi.nlm.nih.gov/blast/Blast.cgi"
                    f"?PROGRAM=blastp&PAGE_TYPE=BlastSearch&QUERY={gene}"
                    f"&DATABASE=nr&HITLIST_SIZE=10"
                ),
            }

        # Pick the best ortholog: prefer 1:1 over 1:many, highest identity
        def _priority(h: dict) -> tuple:
            otype = h.get("type", "")
            identity = h.get("target", {}).get("perc_id", 0) or 0
            is_one_to_one = 1 if "one2one" in otype else 0
            return (is_one_to_one, identity)

        best = max(homologies, key=_priority)
        target_info = best.get("target", {})
        identity = target_info.get("perc_id")
        target_gene_id = target_info.get("id", "")
        otype = best.get("type", "")

        source_url = (
            f"https://www.ensembl.org/Human/Gene/Compara_Ortholog"
            f"?g={target_gene_id}" if target_gene_id else
            f"https://rest.ensembl.org/homology/symbol/human/{gene}"
            f"?target_species={species['ensembl_name']}"
        )

        return {
            "species_name": species["name"],
            "ensembl_name": species["ensembl_name"],
            "taxon": species["taxon"],
            "found": True,
            "identity_pct": round(float(identity), 1) if identity is not None else None,
            "ortholog_type": otype,
            "target_gene_id": target_gene_id,
            "source_url": source_url,
        }

    except Exception as exc:
        logger.error(f"Ensembl Compara lookup failed for {gene}/{species['ensembl_name']}: {exc}")
        return {
            "species_name": species["name"],
            "ensembl_name": species["ensembl_name"],
            "taxon": species["taxon"],
            "found": False,
            "identity_pct": None,
            "error": str(exc),
        }


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

async def get_homology(gene: str) -> dict:
    """Cross-species sequence homology via Ensembl Compara REST API.

    Queries Mouse, Rat, Cynomolgus, and Rhesus macaque in parallel.
    Returns % identity per species with source URLs.
    Always includes a Data Gap note about binding pocket conservation.

    Args:
        gene: Gene symbol (e.g. "CD19")

    Returns:
        Structured dict with per-species results, homology_score (0-1),
        source URLs, and data_gap_note.
    """
    gene_upper = gene.upper()

    # Query all 4 species in parallel
    async with httpx.AsyncClient(timeout=20.0, verify=not SKIP_SSL) as client:
        tasks = [
            _fetch_species_homology(gene_upper, sp, client)
            for sp in TARGET_SPECIES
        ]
        species_results = await asyncio.gather(*tasks)

    # Compute homology score from found species
    found_identities = [
        r["identity_pct"]
        for r in species_results
        if r["found"] and r["identity_pct"] is not None
    ]

    if found_identities:
        homology_score = round(sum(found_identities) / len(found_identities) / 100.0, 3)
    else:
        homology_score = 0.0

    return {
        "gene": gene_upper,
        "species": list(species_results),
        "homology_score": homology_score,
        "n_species_found": len(found_identities),
        "mean_identity_pct": round(sum(found_identities) / len(found_identities), 1) if found_identities else None,
        "data_gap_note": DATA_GAP_NOTE,
        "rcsb_link": f"https://www.rcsb.org/search?q={gene_upper}",
    }
