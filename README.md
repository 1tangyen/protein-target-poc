# TargetLens v2.0 — Local-First AI Protein Target Discovery

> **Zero Cloud Cost. Full Privacy. Any Human Protein.**

TargetLens is a local-first protein target screening tool for CAR-T therapy research. Search any human protein via UniProt, view real AlphaFold/RCSB 3D structures with pLDDT confidence heatmaps, get AI-powered 4D scoring with reasoning, and explore protein family relationships — all running on your Mac with zero cloud API costs.

---

## Architecture

```
[ Browser:5173 (Lens) ] <---> [ REST:3001 (Core) ] <---> [ SQLite (State) ]
          |                        |
          |                        v
          +-----------------> [ REST:8001 (Forge) ] <---> [ AlphaFold DB / RCSB PDB / UniProt ]
                                   |                            (public APIs, zero cost)
                                   v
                         [ MLX LLM (local) ]  +  [ data/cache/ (PDB cache) ]
```

| Service | Port | Stack | Role |
|---------|------|-------|------|
| **Lens** | 5173 (dev) / 3000 (Docker) | React + Vite + Mol* WebGL | UI: search, 3D viewer, radar chart, AI reasoning |
| **Core** | 3001 | TypeScript MCP Server + SQLite | Orchestrator, precomputed scoring matrix |
| **Forge** | 8001 | Python FastAPI + MLX | Structure fetch, UniProt search, AI scoring |

## Key Features

| Feature | Source | Cost |
|---------|--------|------|
| Search any human protein | UniProt REST API | Free, no auth |
| Real 3D structures | AlphaFold DB / RCSB PDB | Free, cached locally |
| pLDDT confidence heatmap | AlphaFold B-factor column | Free |
| AI research dossier | MLX + Llama 3.1 8B (local) | Free, runs on Apple Silicon |
| Protein family browsing | UniProt protein families | Free |
| **4-Dimension receptor screen** | HPA + CELLxGENE + UniProt + Ensembl | Free, real data |

### 4-Dimension Receptor Screening (v3.0)

The `/screening/*` endpoints implement a scientist-designed CAR-T receptor selection framework. Every score is deterministic — no LLM involved except in 2 explicitly labeled places.

| Dimension | Data Source | What it measures |
|-----------|-------------|-----------------|
| **Expression & Specificity** | Human Protein Atlas + CZ CELLxGENE WMG | Tissue specificity category + cell-type expression gradient |
| **Internalization** | UniProt GO cross-references (keyword-matched) | Experimental GO:0006897/GO:0048277 evidence or equivalent |
| **Shedding Risk** | UniProt PTM comments + topology features | Ectodomain shedding annotation; ECD size > 100aa flagged |
| **Homology** | Ensembl Compara REST | % sequence identity: Mouse, Rat, Cynomolgus, Rhesus |

Score direction: all 0–1, higher = better. Shedding is inverted: 0 = confirmed shedding (drug sink, bad), 1 = no shedding.

**AI used in exactly 2 places, both labeled:**
1. Target Engagement Risk — LLM reads UniProt function annotation, writes 1-sentence judgment
2. Top-N batch narrative — LLM summarizes deterministic scores

Every value in the UI has a source link (↗) to the original database page.

---

## Prerequisites

- **macOS** with Apple Silicon (M1/M2/M3/M4) — required for MLX
- **Conda** (Anaconda or Miniconda)
- **Node.js 18+** and **pnpm**
- **~5GB disk** for MLX model (Llama 3.1 8B 4-bit, downloaded on first use)

## Setup

### 1. Clone

```bash
git clone <repo-url> ~/Projects/protein-target-poc
cd ~/Projects/protein-target-poc
```

### 2. Python Environment (Forge service)

> **CRITICAL**: Must create an ARM64 conda env. Default conda on macOS may install x86 Python via Rosetta, which breaks MLX (Apple Silicon native ML framework).

```bash
# Create ARM64 Python 3.11 environment
CONDA_SUBDIR=osx-arm64 conda create -n targetlens python=3.11 -y

# Activate and lock architecture
conda activate targetlens
conda config --env --set subdir osx-arm64

# Verify ARM64 (MUST print “arm64”, not “x86_64”)
python -c “import platform; print(platform.machine())”

# Install Python dependencies
pip install fastapi uvicorn pydantic httpx mlx-lm
```

**Troubleshooting**:
- If `python -c “import platform; print(platform.machine())”` prints `x86_64`, the env was created under Rosetta. Delete and recreate with `CONDA_SUBDIR=osx-arm64`.
- If `pip install mlx-lm` fails with “no matching distributions for mlx”, your Python is x86. See above.
- The MLX model (~4.5GB) auto-downloads to `~/.cache/huggingface/` on first `/score` API call. Subsequent calls load from cache.

### 3. Node Environment (Core + Lens)

```bash
pnpm install
```

### 4. Structure Cache (Optional, recommended)

Pre-download AlphaFold structures for the 5 default CAR-T targets:

```bash
conda activate targetlens
cd ~/Projects/protein-target-poc
# Start the server first, then:
curl -X POST http://localhost:8001/cache/warm
```

---

## Running (Local Dev — recommended)

Open 3 terminals:

```bash
# Terminal 1: Forge (Python — structure fetch + AI scoring)
conda activate targetlens
cd ~/Projects/protein-target-poc
CACHE_DIR=./data/cache SKIP_SSL_VERIFY=true python -m uvicorn services.forge.main:app --port 8001 --reload --app-dir .

# Terminal 2: Core (TypeScript MCP Server)
cd ~/Projects/protein-target-poc
pnpm run dev:server

# Terminal 3: Lens (React UI)
cd ~/Projects/protein-target-poc
pnpm run dev:web
# → Open http://localhost:5173
```

## Running (Docker — demo only)

```bash
docker compose up -d --build
# Lens: http://localhost:3000
# Core: http://localhost:3001
# Forge: http://localhost:8001
```

> Note: Docker mode does NOT include MLX (requires host GPU access). AI scoring falls back to fixture scores in Docker.

---

## API Endpoints (Forge — port 8001)

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/health` | Service health + cache stats |
| `GET` | `/genes` | List all registered genes |
| `GET` | `/search?q={query}&limit=10` | Search UniProt for human proteins |
| `GET` | `/family?uniprot={id}` | Get protein family members |
| `POST` | `/fold` | Fetch real 3D structure (AlphaFold/RCSB) |
| `POST` | `/score` | AI scoring with reasoning (MLX or fixture fallback) |
| `POST` | `/register` | Register a new gene in the dynamic registry |
| `POST` | `/cache/warm` | Pre-download all known structures |

**4-Dimension Screening (v3.0):**

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/screening/expression?gene=&cell_type=` | HPA tissue + CZ CELLxGENE single-cell expression |
| `GET` | `/screening/internalization?gene=` | UniProt GO annotation for endocytosis |
| `GET` | `/screening/shedding?gene=` | UniProt PTM ectodomain shedding check |
| `GET` | `/screening/homology?gene=` | Ensembl Compara % identity for 4 preclinical species |
| `POST` | `/screening/score` | All 4 dimensions + weighted score (single gene) |
| `POST` | `/screening/batch` | All 4 dimensions for multiple genes, ranked output |

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `CACHE_DIR` | `/app/data/cache` | PDB cache directory |
| `SKIP_SSL_VERIFY` | `true` | Skip SSL verification (needed behind Zscaler proxy) |
| `MLX_MODEL` | `mlx-community/Meta-Llama-3.1-8B-Instruct-4bit` | MLX model ID from HuggingFace |
| `FIXTURE_SCORES` | `data/fixtures/sample_scores.json` | Path to fallback scores |

---

## Documentation

- [Implementation Plan (v3.0)](./docs/plan.md)
- [Progress Tracker](./docs/progress.md)
- [Findings & Issues Log](./docs/finding.md)
- [Task Breakdown (v2.0 TODO)](./docs/TODO.md)
- [Detailed Setup Guide](./docs/ROOT_README.md)
- [API Contracts](./docs/API_CONTRACTS.md)
- [Receptor Screening Design Review (EN)](./docs/receptor-screening-ai-analysis.html)
- [Receptor Screening Design Review (中文)](./docs/receptor-screening-ai-analysis.zh.html)

---

## Scientific Framework — References

The 4-dimension screening framework (expression specificity, receptor internalization, ectodomain shedding risk, and cross-species sequence homology) is derived from published criteria in CAR-T and ADC target selection literature.

1. Uhlén M et al. "Tissue-based map of the human proteome." *Science* 2015;347(6220):1260419. DOI: [10.1126/science.1260419](https://doi.org/10.1126/science.1260419)
2. Karlsson M et al. "A single–cell type transcriptomics map of human tissues." *Sci Adv.* 2021;7(31):eabh2169. DOI: [10.1126/sciadv.abh2169](https://doi.org/10.1126/sciadv.abh2169)
3. June CH, Sadelain M. "Chimeric Antigen Receptor Therapy." *N Engl J Med.* 2018;379(1):64-73. DOI: [10.1056/NEJMra1706169](https://doi.org/10.1056/NEJMra1706169)
4. Ducry L, Stump B. "Antibody-drug conjugates: linking cytotoxic payloads to monoclonal antibodies." *Bioconjug Chem.* 2010;21(1):5-13. DOI: [10.1021/bc9002019](https://doi.org/10.1021/bc9002019)
5. Casi G, Neri D. "Antibody-drug conjugates: basic concepts, examples and future perspectives." *J Control Release.* 2012;161(2):422-8. PMID: [22306430](https://pubmed.ncbi.nlm.nih.gov/22306430/)
6. Black RA et al. "A metalloproteinase disintegrin that releases tumour-necrosis factor-alpha from cells." *Nature.* 1997;385(6618):729-33. DOI: [10.1038/385729a0](https://doi.org/10.1038/385729a0)
7. Sterner RC, Sterner RM. "CAR-T cell therapy: current limitations and potential strategies." *Blood Cancer J.* 2021;11(4):69. DOI: [10.1038/s41408-021-00459-7](https://doi.org/10.1038/s41408-021-00459-7)
8. ICH S6(R1). "Preclinical Safety Evaluation of Biotechnology-Derived Pharmaceuticals." EMA/CPMP/ICH/302/95, 2011. [EMA link](https://www.ema.europa.eu/en/ich-s6-r1-preclinical-safety-evaluation-biotechnology-derived-pharmaceuticals)

---
*Created by Ying Tang (Visual Architect) // 2026*
