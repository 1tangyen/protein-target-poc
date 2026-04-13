# MD Trajectory Sieve: FGFR2 vs FGFR1 (P-loop Dynamics)

## [METADATA]
- **Target**: FGFR2 (Wild Type) vs FGFR1 (Wild Type)
- **Engine**: Anton 2 (Microsecond Ensemble)
- **Clustering**: PCA-driven (Principal Component Analysis)

## [DOMAIN: KINASE]
### Subdomain: P-loop (Glycine-rich loop)
| Cluster ID | Frame Range | Characteristic | Residues | Dynamics Signal |
| :--- | :--- | :--- | :--- | :--- |
| **CL_01** | 0-450ns | **Extended Rigid** | C491 (FGFR2) | Tunnel formation stable. High drug residence time. |
| **CL_02** | 450-900ns | **Flexible Flap** | C488 (FGFR1) | High RMSF (>4.5Å). Energy barrier for covalent docking. |

### Subdomain: Gatekeeper (V564)
| Cluster ID | Frame Range | Characteristic | Residues | Dynamics Signal |
| :--- | :--- | :--- | :--- | :--- |
| **CL_GK_01**| 0-1000ns | **Closed Gate** | V564 | Steric hindrance for bulky inhibitors. |

## [SURGICAL FINDINGS: SELECTIVITY HUB]
- **Observation**: RLY-4008 selectivity is tied to the **Cys491** position in FGFR2.
- **Topological Logic**: 
  1. FGFR2 P-loop exhibits "Persistent Concavity" (Grep tag: #PersistentConcavity).
  2. FGFR1 P-loop exhibits "Entropy-driven Disorder" (Grep tag: #EntropyDisorder).
- **Strategy**: Target the **Rigid Concavity** via the covalent warhead.
