"""Subcellular location lookup — fed into LLM prompts so the model doesn't guess."""

PROTEIN_LOCATIONS = {
    # FDA-approved CAR-T targets (surface)
    "CD19": "cell surface (B-lymphocyte membrane protein)",
    "BCMA": "cell surface (plasma cell membrane receptor)",
    "CD22": "cell surface (B-cell membrane glycoprotein)",
    "CD38": "cell surface (type II transmembrane glycoprotein, also on T cells and NK cells)",
    "GPRC5D": "cell surface (orphan G-protein coupled receptor)",
    # Clinical risky (surface, but broad expression)
    "HER2": "cell surface (transmembrane receptor tyrosine kinase, also on cardiac/lung/GI epithelium)",
    "EGFR": "cell surface (transmembrane receptor tyrosine kinase, broadly expressed on epithelial tissues)",
    "MSLN": "cell surface (GPI-anchored protein on mesothelial lining)",
    "GD2": "cell surface (ganglioside/glycolipid on neuroblastoma, also on peripheral nerves and brain)",
    "CEA": "cell surface (GPI-anchored glycoprotein, also on normal GI epithelium)",
    # Emerging (surface)
    "FCRH5": "cell surface (Fc receptor-like protein on B cells and plasma cells)",
    "CLDN18.2": "cell surface (tight junction protein, exposed on gastric/pancreatic tumors)",
    "DLL3": "cell surface (Notch ligand, aberrantly surface-expressed in SCLC; normally intracellular)",
    "ROR1": "cell surface (receptor tyrosine kinase-like orphan receptor)",
    "PSMA": "cell surface (type II transmembrane protein on prostate epithelium, kidney, small intestine)",
    # Intracellular — CANNOT be CAR-T targets
    "TP53": "intracellular (nuclear tumor suppressor protein)",
    "KRAS": "intracellular (membrane-anchored GTPase, signaling domain cytoplasmic)",
    "MYC": "intracellular (nuclear transcription factor)",
    "BRCA1": "intracellular (nuclear DNA repair protein)",
    "RB1": "intracellular (nuclear tumor suppressor)",
    # Non-specific surface (on essential immune/stem cells)
    "CD45": "cell surface (pan-leukocyte marker, on ALL white blood cells including T cells)",
    "CD3E": "cell surface (TCR complex component, on ALL T cells)",
    "CD4": "cell surface (co-receptor on helper T cells and monocytes)",
    "CD8A": "cell surface (co-receptor on cytotoxic T cells)",
    "CD34": "cell surface (hematopoietic stem cell marker, also on vascular endothelium)",
}
