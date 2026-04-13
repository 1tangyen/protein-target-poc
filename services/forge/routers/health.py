"""Health check and gene listing endpoints."""

import os

from fastapi import APIRouter

from config import CACHE_DIR, MLX_MODEL_ID
from data.registry import GENE_REGISTRY
from llm.engine import get_mlx_available

router = APIRouter()


@router.get("/health")
def health_check():
    cached_files = list(CACHE_DIR.glob("*.pdb"))
    cache_size_mb = sum(f.stat().st_size for f in cached_files) / (1024 * 1024)
    mlx_available = get_mlx_available()
    return {
        "status": "ok",
        "cache_dir": str(CACHE_DIR),
        "cached_structures": len(cached_files),
        "cache_size_mb": round(cache_size_mb, 1),
        "known_genes": list(GENE_REGISTRY.keys()),
        "mlx_model": MLX_MODEL_ID,
        "mlx_available": mlx_available if mlx_available is not None else "not_checked",
        "esm_loaded": os.getenv("USE_REAL_ESM", "false").lower() == "true",
    }


@router.get("/genes")
def list_genes():
    """List all known genes and their structure sources."""
    return {
        gene: {
            "uniprot": info["uniprot"],
            "pdb_id": info.get("pdb_id"),
            "description": info["description"],
            "cached": (CACHE_DIR / f"AF-{info['uniprot']}.pdb").exists()
                       or (info.get("pdb_id") and (CACHE_DIR / f"RCSB-{info['pdb_id']}.pdb").exists()),
        }
        for gene, info in GENE_REGISTRY.items()
    }
