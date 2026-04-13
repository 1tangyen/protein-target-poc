"""
TargetLens Forge Service — Real Structure Provider + Live Search + AI Scoring
Fetches real protein structures from AlphaFold DB (primary) and RCSB PDB (fallback).
B-factor column from AlphaFold = pLDDT confidence scores.
UniProt live search enables any human protein discovery.
Local cache prevents repeat downloads. Zero cloud cost.
"""
import sys
from pathlib import Path

# Ensure local packages are importable regardless of working directory
sys.path.insert(0, str(Path(__file__).resolve().parent))

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routers import ai, health, screening, search, structure

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="TargetLens Forge", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount all routers
app.include_router(health.router)
app.include_router(structure.router)
app.include_router(ai.router)
app.include_router(search.router)
app.include_router(screening.router)
