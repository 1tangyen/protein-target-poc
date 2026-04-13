"""Gene registry — mutable dict of known proteins with UniProt/PDB mappings."""

GENE_REGISTRY = {
    "CD19": {
        "uniprot": "P15391",
        "pdb_id": "6AL5",       # Crystal structure of CD19 ECD
        "description": "B-lymphocyte antigen CD19",
        "organism": "Homo sapiens",
    },
    "CD22": {
        "uniprot": "P20273",
        "pdb_id": "5VKJ",       # Siglec-2 / CD22 Ig-like domains
        "description": "Sialic acid-binding Ig-like lectin 2 (Siglec-2)",
        "organism": "Homo sapiens",
    },
    "BCMA": {
        "uniprot": "Q02223",
        "pdb_id": "4ZFO",       # TNFRSF17 / BCMA CRD with APRIL
        "description": "TNF receptor superfamily member 17 (BCMA)",
        "organism": "Homo sapiens",
    },
    "CD38": {
        "uniprot": "P28907",
        "pdb_id": "1YH3",       # CD38 ectodomain
        "description": "ADP-ribosyl cyclase/cyclic ADP-ribose hydrolase 1",
        "organism": "Homo sapiens",
    },
    "CD138": {
        "uniprot": "P18827",
        "pdb_id": None,          # No high-res crystal structure available
        "description": "Syndecan-1 (CD138)",
        "organism": "Homo sapiens",
    },
}
