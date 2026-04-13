"""Configuration constants and environment variables."""

import os
from pathlib import Path

# Cache directory — persists via Docker bind mount (./data mapped to /app/data)
CACHE_DIR = Path(os.getenv("CACHE_DIR", "/app/data/cache"))
try:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
except OSError:
    # Outside Docker (local dev) — fall back to local data/cache
    CACHE_DIR = Path("data/cache")
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

# AlphaFold DB URL pattern (v6 models as of 2026-04, pLDDT in B-factor column)
ALPHAFOLD_URL = "https://alphafold.ebi.ac.uk/files/AF-{uniprot}-F1-model_v6.pdb"
ALPHAFOLD_API = "https://alphafold.ebi.ac.uk/api/prediction/{uniprot}"
# RCSB PDB URL pattern
RCSB_URL = "https://files.rcsb.org/download/{pdb_id}.pdb"

HTTP_TIMEOUT = 30.0  # seconds

# Zscaler corporate proxy intercepts TLS — must skip SSL verification on work Mac.
# Inside Docker this is typically not needed, but we keep it configurable.
SKIP_SSL = os.getenv("SKIP_SSL_VERIFY", "true").lower() == "true"

# UniProt REST API (public, free, no auth)
UNIPROT_SEARCH_URL = "https://rest.uniprot.org/uniprotkb/search"
UNIPROT_ENTRY_URL = "https://rest.uniprot.org/uniprotkb/{accession}"

# MLX Local LLM settings
MLX_MODEL_ID = os.getenv("MLX_MODEL", "mlx-community/Meta-Llama-3.1-8B-Instruct-4bit")
MLX_MAX_TOKENS = 1024
MLX_SCORE_TIMEOUT = 60  # seconds

FIXTURE_SCORES_PATH = Path(os.getenv("FIXTURE_SCORES", "data/fixtures/sample_scores.json"))
