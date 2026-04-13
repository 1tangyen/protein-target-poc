"""Risk flag service — rule-based binary risk assessment.

No LLM. Uses PROTEIN_LOCATIONS and known patterns to generate concrete,
actionable risk flags. Each flag has a severity (positive / info / warning / danger)
and a short explanation.
"""

from data.locations import PROTEIN_LOCATIONS
from data.registry import GENE_REGISTRY


# Keywords that trigger specific risk flags
_INTRACELLULAR_KEYWORDS = ["intracellular", "nuclear", "cytoplasmic", "cytosolic"]
_CARDIAC_KEYWORDS = ["cardiac", "heart"]
_BROAD_EXPRESSION_KEYWORDS = ["broadly expressed", "all white blood cells", "all t cells",
                              "all leukocytes", "stem cell", "epithelial tissues"]
_RESTRICTED_KEYWORDS = ["b-cell", "b-lymphocyte", "plasma cell", "b cell"]
_GPI_KEYWORDS = ["gpi-anchored"]

# Known FDA-approved CAR-T targets
_FDA_APPROVED = {"CD19", "BCMA"}

# Known targets with clinical trials
_CLINICAL_TRIALS = {"CD19", "BCMA", "CD22", "CD38", "GPRC5D", "HER2", "EGFR",
                    "MSLN", "GD2", "CLDN18.2", "DLL3", "ROR1", "PSMA", "FCRH5"}


def assess_risks(gene: str) -> dict:
    """Generate rule-based risk flags for a protein target."""
    gene_key = gene.upper()
    location = PROTEIN_LOCATIONS.get(gene_key, "").lower()
    gene_info = GENE_REGISTRY.get(gene_key, {})
    flags: list[dict] = []

    # 1. Surface expression check
    if any(kw in location for kw in _INTRACELLULAR_KEYWORDS):
        flags.append({
            "id": "intracellular",
            "label": "Intracellular protein",
            "severity": "danger",
            "detail": "Not accessible to CAR-T cells on the cell surface. Standard CAR-T cannot target this protein.",
        })
    elif "cell surface" in location:
        flags.append({
            "id": "surface_expressed",
            "label": "Surface expressed",
            "severity": "positive",
            "detail": "Protein is on the cell surface and accessible to CAR-T binding.",
        })
    elif location:
        flags.append({
            "id": "location_check",
            "label": "Verify surface expression",
            "severity": "warning",
            "detail": f"Location: {PROTEIN_LOCATIONS.get(gene_key, 'unknown')}. Confirm surface accessibility.",
        })
    else:
        flags.append({
            "id": "location_unknown",
            "label": "Location unknown",
            "severity": "info",
            "detail": "Subcellular location not in database. Check UniProt for surface expression data.",
        })

    # 2. Expression breadth
    if any(kw in location for kw in _BROAD_EXPRESSION_KEYWORDS):
        flags.append({
            "id": "broad_expression",
            "label": "Broadly expressed on normal tissue",
            "severity": "danger",
            "detail": "Expressed on essential cell types. High risk of severe on-target/off-tumor toxicity.",
        })
    elif any(kw in location for kw in _RESTRICTED_KEYWORDS):
        flags.append({
            "id": "lineage_restricted",
            "label": "Restricted to dispensable lineage",
            "severity": "positive",
            "detail": "Expression limited to B cells or plasma cells. B-cell aplasia is manageable with IgG replacement.",
        })

    # 3. Cardiac risk
    if any(kw in location for kw in _CARDIAC_KEYWORDS):
        flags.append({
            "id": "cardiac_expression",
            "label": "Expressed on cardiac tissue",
            "severity": "danger",
            "detail": "On-target cardiac toxicity reported. Dose-limiting and potentially fatal.",
        })

    # 4. GPI-anchored (shedding risk)
    if any(kw in location for kw in _GPI_KEYWORDS):
        flags.append({
            "id": "gpi_anchored",
            "label": "GPI-anchored (shedding risk)",
            "severity": "warning",
            "detail": "GPI-anchored proteins can shed from the surface, reducing CAR-T engagement and creating soluble decoys.",
        })

    # 5. Clinical validation
    if gene_key in _FDA_APPROVED:
        flags.append({
            "id": "fda_approved",
            "label": "FDA-approved CAR-T exists",
            "severity": "positive",
            "detail": "At least one FDA-approved CAR-T product targets this protein.",
        })
    elif gene_key in _CLINICAL_TRIALS:
        flags.append({
            "id": "clinical_trials",
            "label": "Active clinical trials",
            "severity": "info",
            "detail": "CAR-T clinical trials targeting this protein are registered or ongoing.",
        })
    else:
        flags.append({
            "id": "no_trials",
            "label": "No known CAR-T trials",
            "severity": "warning",
            "detail": "No registered CAR-T clinical trials found for this target. Preclinical or novel.",
        })

    return {
        "gene": gene_key,
        "flags": flags,
    }
