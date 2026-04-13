"""Pydantic request models for all endpoints."""

from pydantic import BaseModel
from typing import Optional


class FoldRequest(BaseModel):
    gene: Optional[str] = None          # e.g. "CD19" — fetches real structure
    sequence: Optional[str] = None      # amino acid sequence (for future ESMFold)
    source: Optional[str] = "alphafold" # "alphafold" | "rcsb" | "auto"
    uniprot: Optional[str] = None       # UniProt accession — auto-registers if gene not in registry
    description: Optional[str] = None   # protein name for auto-registration


class ScoreRequest(BaseModel):
    gene: str                                    # e.g. "CD19", "ERBB2"
    context: str = "CAR-T cell therapy"          # therapeutic context
    force_llm: bool = False                      # skip fixture even if available


class CompareRequest(BaseModel):
    gene_a: str                                  # e.g. "CD19"
    gene_b: str                                  # e.g. "CD22"
    context: str = "CAR-T cell therapy"


class RankRequest(BaseModel):
    candidates: list[dict]                       # [{"gene": "CD19", "scores": {...}}, ...]
    context: str = "CAR-T cell therapy"


class MinimizeRequest(BaseModel):
    pdb_text: str
