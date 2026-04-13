import React from "react";
import { Shield, Activity, ChevronRight, Dna, Box, Search, X, Users, Brain, FileText, Zap, AlertTriangle, CheckCircle, Info, BarChart2, Microscope, ExternalLink, Settings, Scan, FlaskConical } from "lucide-react";
import "./index.css";
import Protein3DViewer from "./Protein3DViewer";
import Tooltip from "./Tooltip";
import { useTargetLens } from "./hooks/useTargetLens";

const EXAMPLE_SEARCHES = ["CD19", "HER2", "BCMA", "TP53", "EGFR"];

const SEVERITY_ICON: Record<string, React.ReactNode> = {
  positive: <CheckCircle size={12} />,
  info: <Info size={12} />,
  warning: <AlertTriangle size={12} />,
  danger: <X size={12} />,
};

// ── Screening helpers ──────────────────────────────────────────────────────
const SCORE_TIER = (s: number): "high" | "mid" | "low" =>
  s >= 0.7 ? "high" : s >= 0.4 ? "mid" : "low";

const STATUS_HUMAN: Record<string, string> = {
  confirmed:  "Confirmed by experimental assay",
  not_found:  "No annotation found — verify in PubMed",
  unknown:    "Insufficient data",
  low_risk:   "Low risk",
  possible:   "Possible — evidence incomplete",
  uncertain:  "Computational evidence only — not experimentally verified",
  unresolved: "Gene could not be resolved",
  api_error:  "Database unavailable",
};

const SHEDDING_HUMAN: Record<string, string> = {
  confirmed: "Shedding confirmed — drug sink risk",
  possible:  "Possible — large extracellular domain present",
  unknown:   "Unknown — large ECD, shedding not ruled out",
  low_risk:  "Low risk — small or no extracellular domain",
};

const TISSUE_CAT_HUMAN: Record<string, string> = {
  "tissue enriched":         "Enriched in 1–2 tissues (highly specific)",
  "group enriched":          "Elevated in a small group of tissues",
  "tissue enhanced":         "Enhanced in several tissues",
  "low tissue specificity":  "Broadly expressed — low specificity",
  "not detected / broadly expressed": "Not detected or broadly expressed",
};

const ScoreMeter = ({ score, inverted = false }: { score: number; inverted?: boolean }) => {
  // For shedding: high score = good (no shedding), so color logic is normal.
  // inverted flag reserved for future dims where high score = bad.
  const tier = SCORE_TIER(score);
  return (
    <div className="smeter">
      <span className={`smeter-num smeter-num--${tier}`}>{score.toFixed(2)}</span>
      <div className="smeter-track">
        <div className={`smeter-fill smeter-fill--${tier}`} style={{ width: `${score * 100}%` }} />
      </div>
    </div>
  );
};

const App = () => {
  const {
    stage, selectedTarget, localPdbUrl, plddt, foldMeta,
    searchQuery, searchResults, isSearching, showSearchResults, searchMode,
    searchCandidates, searchContainerRef, familyData, loadingFamily,
    feasibilityCache, summaryData, loadingSummary, dossierData, loadingDossier,
    expressionData, loadingExpression, riskCache, verificationTab, foldCache,
    progressWidth,
    screeningData, loadingScreening, cellTypeInput, setCellTypeInput,
    screeningWeights, setScreeningWeights, showSettingsPanel, setShowSettingsPanel,
    showScreeningPanel, setShowScreeningPanel,
    setShowSearchResults, setVerificationTab,
    handleSearchInput, handleSearchSelect, handleSearchAdd,
    handleClearSearch, handleTargetSelect, loadStructure,
    fetchDossier, fetchExpression, fetchSummary, handleFamilyMemberClick,
    runScreening,
  } = useTargetLens();

  const isWelcome = !searchMode && searchCandidates.length === 0;
  const [rightTab, setRightTab] = React.useState<"structure" | "dossier" | "expression" | "screen">("structure");

  // Reset tab when protein changes
  const selectAndReset = React.useCallback((gene: string, uniprot?: string, name?: string) => {
    handleTargetSelect(gene, uniprot, name);
    setRightTab("structure");
  }, [handleTargetSelect]);

  return (
    <div className="targetlens-app">
      {/* Progress Rail */}
      <div className="progress-rail">
        <div className="progress-fill" style={{ width: progressWidth }} />
      </div>

      {/* Header */}
      <header className="app-header">
        <div
          className={!isWelcome ? "brand-clickable" : undefined}
          onClick={() => !isWelcome && handleClearSearch()}
          title={!isWelcome ? "Back to homepage" : undefined}
        >
          <h1 className="brand-title"><Activity size={18} /> TargetLens</h1>
          <p className="brand-subtitle">CAR-T Target Intelligence</p>
        </div>
        {!isWelcome && (
          <div className="stepper">
            <span className={`stepper-step ${stage === "PLANNING" ? "active" : "done"}`}>
              <span className="stepper-dot" />01 Triage
            </span>
            <ChevronRight size={10} className="stepper-sep" />
            <span className={`stepper-step ${stage === "FOLDING" ? "active" : stage === "COMPLETED" ? "done" : ""}`}>
              <span className="stepper-dot" />02 Structure
            </span>
            <ChevronRight size={10} className="stepper-sep" />
            <span className={`stepper-step ${stage === "COMPLETED" ? "active" : ""}`}>
              <span className="stepper-dot" />03 Investigate
            </span>
          </div>
        )}
      </header>

      {/* Welcome State */}
      {isWelcome ? (
        <div className="welcome-hero">
          <div className="welcome-content">
            <Dna size={48} className="welcome-icon" />
            <h2 className="welcome-heading">Evaluate any human protein as a CAR-T target</h2>
            <p className="welcome-subtext">
              Search by gene name to get feasibility triage, risk flags, 3D structures, research dossiers, and literature summaries.
            </p>

            <div className="welcome-search" ref={searchContainerRef}>
              <div className="search-input-group search-input-group--hero">
                <Search size={16} />
                <input
                  className="search-input"
                  type="text"
                  placeholder="Search any human protein... (e.g., CD19, HER2, EGFR)"
                  value={searchQuery}
                  onChange={(e) => handleSearchInput(e.target.value)}
                  onFocus={() => { if (searchResults.length > 0) setShowSearchResults(true); }}
                  autoFocus
                />
                {searchQuery && (
                  <button className="search-clear" onClick={handleClearSearch}>
                    <X size={14} />
                  </button>
                )}
              </div>

              {showSearchResults && (
                <div className="search-results">
                  {isSearching ? (
                    <div className="search-loading">Searching UniProt...</div>
                  ) : searchResults.length === 0 ? (
                    <div className="search-empty">No human proteins found for &ldquo;{searchQuery}&rdquo;</div>
                  ) : (
                    searchResults.map((r) => {
                      const feas = feasibilityCache[r.gene.toUpperCase()];
                      const alreadyAdded = searchCandidates.some(c => c.uniprot === r.uniprot);
                      return (
                        <div key={r.uniprot} className="search-result-item">
                          <div className="search-result-top">
                            <div className="search-result-info" onClick={() => handleSearchSelect(r)}>
                              <span className="search-result-gene">{r.gene}</span>
                              {r.aliases.length > 0 && (
                                <span className="search-result-aliases">({r.aliases.slice(0, 3).join(", ")})</span>
                              )}
                            </div>
                            <div className="search-result-actions">
                              {feas && (
                                <Tooltip content={feas.assessment.surface_expression.detail || feas.assessment.recommendation}>
                                  <span className={`feasibility-badge verdict-${feas.assessment.verdict.toLowerCase().replace("-", "")}`}>
                                    {feas.assessment.verdict}
                                  </span>
                                </Tooltip>
                              )}
                              {alreadyAdded ? (
                                <span className="search-added-tag">Added</span>
                              ) : (
                                <button
                                  className="search-add-btn"
                                  onClick={(e) => { e.stopPropagation(); handleSearchAdd(r); }}
                                  title="Add to candidate list"
                                >
                                  + Add
                                </button>
                              )}
                            </div>
                          </div>
                          <div className="search-result-name" onClick={() => handleSearchSelect(r)}>{r.name}</div>
                          {r.family && <div className="search-result-family" onClick={() => handleSearchSelect(r)}>{r.family}</div>}
                        </div>
                      );
                    })
                  )}
                </div>
              )}
            </div>

            <div className="welcome-examples">
              <span className="welcome-examples-label">Try:</span>
              {EXAMPLE_SEARCHES.map((gene) => (
                <button key={gene} className="welcome-chip" onClick={() => handleSearchInput(gene)}>
                  {gene}
                </button>
              ))}
            </div>
          </div>
        </div>
      ) : (
        /* Workspace — two-column layout */
        <div className="main-layout">
          {/* Left: Candidate Panel */}
          <div className="scoring-panel">
            {/* Search Bar (compact) */}
            <div className="search-container" ref={searchContainerRef}>
              <div className="search-input-group">
                <Search size={14} />
                <input
                  className="search-input"
                  type="text"
                  placeholder="Search proteins..."
                  value={searchQuery}
                  onChange={(e) => handleSearchInput(e.target.value)}
                  onFocus={() => { if (searchResults.length > 0) setShowSearchResults(true); }}
                />
                {searchQuery && (
                  <button className="search-clear" onClick={handleClearSearch}>
                    <X size={14} />
                  </button>
                )}
              </div>

              {showSearchResults && (
                <div className="search-results">
                  {isSearching ? (
                    <div className="search-loading">Searching UniProt...</div>
                  ) : searchResults.length === 0 ? (
                    <div className="search-empty">No human proteins found for &ldquo;{searchQuery}&rdquo;</div>
                  ) : (
                    searchResults.map((r) => {
                      const feas = feasibilityCache[r.gene.toUpperCase()];
                      const alreadyAdded = searchCandidates.some(c => c.uniprot === r.uniprot);
                      return (
                        <div key={r.uniprot} className="search-result-item">
                          <div className="search-result-top">
                            <div className="search-result-info" onClick={() => handleSearchSelect(r)}>
                              <span className="search-result-gene">{r.gene}</span>
                              {r.aliases.length > 0 && (
                                <span className="search-result-aliases">({r.aliases.slice(0, 3).join(", ")})</span>
                              )}
                            </div>
                            <div className="search-result-actions">
                              {feas && (
                                <Tooltip content={feas.assessment.surface_expression.detail || feas.assessment.recommendation}>
                                  <span className={`feasibility-badge verdict-${feas.assessment.verdict.toLowerCase().replace("-", "")}`}>
                                    {feas.assessment.verdict}
                                  </span>
                                </Tooltip>
                              )}
                              {alreadyAdded ? (
                                <span className="search-added-tag">Added</span>
                              ) : (
                                <button
                                  className="search-add-btn"
                                  onClick={(e) => { e.stopPropagation(); handleSearchAdd(r); }}
                                  title="Add to candidate list"
                                >
                                  + Add
                                </button>
                              )}
                            </div>
                          </div>
                          <div className="search-result-name" onClick={() => handleSearchSelect(r)}>{r.name}</div>
                          {r.family && <div className="search-result-family" onClick={() => handleSearchSelect(r)}>{r.family}</div>}
                        </div>
                      );
                    })
                  )}
                </div>
              )}
            </div>

            {/* Candidate List */}
            <div className="candidate-list">
              <div className="candidate-list-header">
                Candidates ({searchCandidates.length})
              </div>

              {searchCandidates.map((c) => {
                const geneKey = c.gene.toUpperCase();
                const feas = feasibilityCache[geneKey];
                const risks = riskCache[geneKey];
                return (
                  <div
                    key={c.uniprot}
                    className={`candidate-card ${selectedTarget === c.gene ? "selected" : ""} ${selectedTarget === c.gene && stage === "FOLDING" ? "loading" : ""}`}
                    onClick={() => selectAndReset(c.gene, c.uniprot, c.name)}
                  >
                    <div className="candidate-top">
                      <span className="candidate-name">{c.gene}</span>
                      <span className="candidate-badges">
                        {feas && (
                          <Tooltip content={feas.assessment.surface_expression.detail || feas.assessment.recommendation}>
                            <span className={`feasibility-badge-sm verdict-${feas.assessment.verdict.toLowerCase().replace("-", "")}`}>
                              {feas.assessment.verdict}
                            </span>
                          </Tooltip>
                        )}
                        <span className="candidate-badge">{c.uniprot}</span>
                      </span>
                    </div>
                    <div className="candidate-desc">
                      <span style={{ fontSize: "11px", color: "var(--text-secondary)" }}>{c.name}</span>
                    </div>
                    {/* Risk flag chips */}
                    {risks && risks.flags.length > 0 && (
                      <div className="candidate-risk-flags">
                        {risks.flags.slice(0, 3).map((f) => (
                          <Tooltip key={f.id} content={f.detail}>
                            <span className={`risk-chip severity-${f.severity}`}>
                              {SEVERITY_ICON[f.severity]} {f.label}
                            </span>
                          </Tooltip>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })}

              {searchCandidates.length === 1 && (
                <div className="ai-helper-text">
                  <Search size={11} /> Search and add more proteins to build your evaluation set
                </div>
              )}
            </div>

            {/* Action panel — moved from right panel */}
            {selectedTarget && (
              <div className="action-panel">
                <div className="action-panel-header">
                  <Dna size={12} />{selectedTarget}
                </div>
                <button className={`action-btn${rightTab === "screen" ? " action-btn--on" : ""}`} onClick={() => { setShowScreeningPanel(true); setRightTab("screen"); }}>
                  <FlaskConical size={14} />
                  <div className="action-btn-body">
                    <span className="action-btn-label">4D Receptor Screen</span>
                    <span className="action-btn-sub">Expr · Internaliz. · Shedding · Homology <span className="action-tag action-tag--db">Curated</span></span>
                  </div>
                  <ChevronRight size={12} className={rightTab === "screen" ? "action-chevron--open" : "action-chevron"} />
                </button>
                <button className="action-btn" onClick={() => { const c = searchCandidates.find(x => x.gene === selectedTarget); if (!expressionData) fetchExpression(selectedTarget, c?.uniprot); setRightTab("expression"); }} disabled={loadingExpression}>
                  <BarChart2 size={14} />
                  <div className="action-btn-body">
                    <span className="action-btn-label">{loadingExpression ? "Fetching..." : expressionData ? "Expression Loaded" : "Expression Profile"}</span>
                    <span className="action-btn-sub">UniProt tissue data <span className="action-tag action-tag--db">Curated</span></span>
                  </div>
                </button>
                <button className="action-btn" onClick={() => { if (stage !== "COMPLETED") loadStructure(); setRightTab("structure"); }} disabled={stage === "FOLDING"}>
                  <Scan size={14} />
                  <div className="action-btn-body">
                    <span className="action-btn-label">{stage === "FOLDING" ? "Loading..." : stage === "COMPLETED" ? "Structure Loaded" : "Load 3D Structure"}</span>
                    <span className="action-btn-sub">AlphaFold · RCSB PDB</span>
                  </div>
                </button>
                <button className="action-btn" onClick={() => { if (!dossierData) fetchDossier(selectedTarget); setRightTab("dossier"); }} disabled={loadingDossier}>
                  <Brain size={14} />
                  <div className="action-btn-body">
                    <span className="action-btn-label">{loadingDossier ? "Generating..." : dossierData ? "Dossier Ready" : "Generate Dossier"}</span>
                    <span className="action-btn-sub">Mechanism, research gaps <span className="action-tag action-tag--ai">AI-generated</span></span>
                  </div>
                </button>
              </div>
            )}

            {/* Related Targets — moved to left panel so it's always visible */}
            {selectedTarget && stage === "COMPLETED" && (familyData || loadingFamily) && (
              <div className="family-panel fade-in">
                <div className="family-header">
                  <Users size={13} /> Related Targets
                </div>
                {loadingFamily ? (
                  <div className="family-empty">Loading family data...</div>
                ) : familyData && familyData.members.length > 0 ? (
                  <>
                    <div className="family-name">{familyData.family}</div>
                    <div className="family-members">
                      {familyData.members.map((m) => (
                        <div key={m.uniprot} className="family-member" onClick={() => handleFamilyMemberClick(m)}>
                          <span className="family-member-gene">{m.gene}</span>
                          <span className="family-member-name">{m.name}</span>
                        </div>
                      ))}
                    </div>
                  </>
                ) : (
                  <div className="family-empty">No family members found</div>
                )}
              </div>
            )}
          </div>

          {/* Right: Viewer Panel — tab-based */}
          <div className="viewer-panel">

            {/* Tab bar */}
            <div className="right-tabs">
              <button className={`right-tab${rightTab === "structure" ? " active" : ""}`}
                onClick={() => setRightTab("structure")}>
                <Scan size={13} /> Structure
              </button>
              <button className={`right-tab${rightTab === "dossier" ? " active" : ""}`}
                onClick={() => { setRightTab("dossier"); if (!dossierData && !loadingDossier && selectedTarget) fetchDossier(selectedTarget); }}>
                <Brain size={13} /> Dossier
                {loadingDossier && <span className="tab-status-dot tab-status-dot--loading" />}
                {!loadingDossier && dossierData && <span className="tab-status-dot tab-status-dot--ready" />}
              </button>
              <button className={`right-tab${rightTab === "expression" ? " active" : ""}`}
                onClick={() => { setRightTab("expression"); if (!expressionData && !loadingExpression && selectedTarget) { const c = searchCandidates.find(x => x.gene === selectedTarget); fetchExpression(selectedTarget, c?.uniprot); } }}>
                <BarChart2 size={13} /> Expression
                {loadingExpression && <span className="tab-status-dot tab-status-dot--loading" />}
                {!loadingExpression && expressionData && <span className="tab-status-dot tab-status-dot--ready" />}
              </button>
              <button className={`right-tab${rightTab === "screen" ? " active" : ""}`}
                onClick={() => { setRightTab("screen"); setShowScreeningPanel(true); }}>
                <FlaskConical size={13} /> 4D Screen
                {screeningData && !screeningData.requires_confirmation && <span className="tab-status-dot tab-status-dot--ready" />}
              </button>
            </div>

            {/* ── Tab: Structure ── always in DOM to preserve Mol* plugin instance */}
            <div className="tab-content" style={{ display: rightTab === "structure" ? "" : "none" }}>
                <div className={`viewer-frame${stage === "PLANNING" ? " viewer-frame--idle" : ""}`}>
                  <div className="viewer-topbar">
                    <span className="viewer-topbar-left">
                      <Scan size={12} />{selectedTarget ?? "3D Structure"}
                    </span>
                    <span className="viewer-topbar-right">
                      {stage === "COMPLETED" && foldMeta
                        ? `${foldMeta.source === "alphafold" ? "AlphaFold" : "RCSB"} · ${foldMeta.n_residues} res`
                        : stage === "PLANNING" ? "Use actions on the left" : "Mol* WebGL"}
                    </span>
                  </div>
                  {stage === "FOLDING" && (
                    <div className="viewer-loading">
                      <div className="spinner" />
                      <span className="loading-text">Fetching {selectedTarget} structure...</span>
                    </div>
                  )}
                  {stage === "PLANNING" && (
                    <div className="viewer-empty">
                      <Scan size={32} className="viewer-empty-icon" />
                      <span className="viewer-empty-text">
                        {selectedTarget ? `Use the panel on the left to load ${selectedTarget}'s structure.` : "Select a protein to get started."}
                      </span>
                    </div>
                  )}
                  <Protein3DViewer localPdbUrl={localPdbUrl} plddt={plddt} primaryOpacity={0.85} />
                </div>

                {stage === "COMPLETED" && foldMeta && (
                  <div className="plddt-legend fade-in">
                    <span className="plddt-legend-title">pLDDT</span>
                    <div className="plddt-legend-body">
                      <div className="plddt-gradient-bar" />
                      <div className="plddt-labels">
                        <span>&lt;50 Low</span><span>70</span><span>&gt;90 High</span>
                      </div>
                    </div>
                    <div className="plddt-tags">
                      <span className="plddt-tag"><span className="plddt-dot high" /> Trusted</span>
                      <span className="plddt-tag"><span className="plddt-dot medium" /> Review</span>
                      <span className="plddt-tag"><span className="plddt-dot low" /> Disordered</span>
                    </div>
                  </div>
                )}

                {selectedTarget && stage === "COMPLETED" && foldMeta && (
                  <div className="verification-card fade-in">
                    <div className="verification-header">
                      <div className="verification-tabs">
                        <button className={`verification-tab ${verificationTab === "verify" ? "active" : ""}`} onClick={() => setVerificationTab("verify")}>
                          <Shield size={12} /> Verify
                        </button>
                        <button className={`verification-tab ${verificationTab === "literature" ? "active" : ""}`}
                          onClick={() => { setVerificationTab("literature"); if (!summaryData || summaryData.gene !== selectedTarget) fetchSummary(selectedTarget); }}>
                          <FileText size={12} /> Literature
                        </button>
                      </div>
                    </div>
                    {verificationTab === "verify" ? (
                      <div className="verification-body">
                        <div className="verification-desc"><strong>{selectedTarget}</strong> — {foldMeta.description}</div>
                        <div className="verification-grid">
                          <div className="verification-stat">
                            <span className="verification-stat-label">Source</span>
                            <span className="verification-stat-value">
                              {foldMeta.source === "alphafold"
                                ? <a href={`https://alphafold.ebi.ac.uk/entry/${foldMeta.uniprot}`} target="_blank" rel="noopener noreferrer" className="source-link">AlphaFold DB</a>
                                : <a href={`https://www.rcsb.org/structure/${foldMeta.pdb_id}`} target="_blank" rel="noopener noreferrer" className="source-link">RCSB PDB</a>}
                            </span>
                          </div>
                          <div className="verification-stat">
                            <span className="verification-stat-label">UniProt</span>
                            <span className="verification-stat-value">
                              <a href={`https://www.uniprot.org/uniprot/${foldMeta.uniprot}`} target="_blank" rel="noopener noreferrer" className="source-link">{foldMeta.uniprot}</a>
                            </span>
                          </div>
                          <div className="verification-stat">
                            <span className="verification-stat-label">Residues</span>
                            <span className="verification-stat-value">{foldMeta.n_residues}</span>
                          </div>
                          <div className="verification-stat">
                            <span className="verification-stat-label">Mean pLDDT</span>
                            <span className="verification-stat-value">{foldMeta.mean_plddt?.toFixed(1)}</span>
                          </div>
                        </div>
                        <div className="verification-note">
                          {foldMeta.source === "alphafold"
                            ? "B-factor = pLDDT confidence. Blue regions (>70) are high-confidence folds suitable for docking. Red regions (<50) are disordered loops."
                            : "B-factor = crystallographic temperature factor. Coloring reflects experimental resolution, not AI confidence."}
                        </div>
                        <div className="verify-actions">
                          {!dossierData && !loadingDossier && (
                            <button className="verify-action-btn" onClick={() => { fetchDossier(selectedTarget); setRightTab("dossier"); }}>
                              <Brain size={12} /> Generate Dossier
                            </button>
                          )}
                          {!expressionData && !loadingExpression && (
                            <button className="verify-action-btn" onClick={() => { const c = searchCandidates.find(x => x.gene === selectedTarget); fetchExpression(selectedTarget, c?.uniprot); setRightTab("expression"); }}>
                              <BarChart2 size={12} /> Load Expression
                            </button>
                          )}
                        </div>
                      </div>
                    ) : (
                      <div className="verification-body">
                        {loadingSummary ? (
                          <div className="ai-reasoning-loading"><div className="spinner" /><span>Generating literature summary...</span></div>
                        ) : summaryData ? (
                          <div className="summary-content">
                            <div className="summary-section"><span className="summary-label">Expression Profile</span><p className="summary-text">{summaryData.summary.expression}</p></div>
                            <div className="summary-section"><span className="summary-label">Clinical Status</span><p className="summary-text">{summaryData.summary.clinical_status}</p></div>
                            <div className="summary-section"><span className="summary-label">Known Toxicity</span><p className="summary-text">{summaryData.summary.toxicity}</p></div>
                            <div className="summary-section"><span className="summary-label">Outlook</span><p className="summary-text">{summaryData.summary.outlook}</p></div>
                            {summaryData.summary.key_trials.length > 0 && (
                              <div className="summary-section">
                                <span className="summary-label">Key Trials</span>
                                <div className="summary-trials">{summaryData.summary.key_trials.map((t, i) => <span key={i} className="summary-trial-tag">{t}</span>)}</div>
                              </div>
                            )}
                            {summaryData.references && summaryData.references.length > 0 && (
                              <div className="summary-section">
                                <span className="summary-label">Verify Against These Sources</span>
                                <div className="reference-links">
                                  {summaryData.references.map((ref, i) => (
                                    <a key={i} href={ref.url} target="_blank" rel="noopener noreferrer" className="reference-link">
                                      <span className="reference-source">{ref.source}</span>
                                      <span className="reference-desc">{ref.description}</span>
                                    </a>
                                  ))}
                                </div>
                              </div>
                            )}
                            <div className="summary-source"><Zap size={10} />{summaryData.source === "mlx" ? "AI-generated — verify all claims against the sources above" : "AI unavailable — use the reference links above for manual review"}</div>
                          </div>
                        ) : (
                          <div className="summary-empty">Click to load literature summary</div>
                        )}
                      </div>
                    )}
                  </div>
                )}
              </div>

            {/* ── Tab: Dossier ── */}
            {rightTab === "dossier" && (
              <div className="tab-content">
                <div className="dossier-card fade-in">
                  <div className="dossier-header">
                    <Brain size={13} /> Target Dossier
                    {dossierData && (
                      <span className="dossier-source-badge">
                        {dossierData.source === "mlx" ? `AI-generated · ${dossierData.model?.split("/").pop()}` : "Fallback"}
                      </span>
                    )}
                  </div>
                  {loadingDossier ? (
                    <div className="ai-reasoning-loading" style={{ padding: "20px" }}>
                      <div className="spinner" /><span>Generating research dossier...</span>
                    </div>
                  ) : dossierData ? (
                    <div className="dossier-body">
                      <div className="dossier-section"><span className="dossier-label">Mechanism</span><p className="dossier-text">{dossierData.dossier.mechanism}</p></div>
                      <div className="dossier-section"><span className="dossier-label">Therapeutic Relevance</span><p className="dossier-text">{dossierData.dossier.therapeutic_relevance}</p></div>
                      <div className="dossier-section"><span className="dossier-label">Key Unknowns</span><p className="dossier-text">{dossierData.dossier.key_unknowns}</p></div>
                      <div className="dossier-section"><span className="dossier-label">Research Gaps</span><p className="dossier-text">{dossierData.dossier.research_gaps}</p></div>
                      <div className="dossier-disclaimer">
                        <div className="dossier-disclaimer-top">
                          <Zap size={10} /> AI-generated — verify all claims against these sources:
                        </div>
                        <div className="dossier-verify-links">
                          {foldMeta?.uniprot && (
                            <a href={`https://www.uniprot.org/uniprot/${foldMeta.uniprot}`} target="_blank" rel="noopener noreferrer" className="dossier-verify-link">UniProt <ExternalLink size={9}/></a>
                          )}
                          <a href={`https://pubmed.ncbi.nlm.nih.gov/?term=${selectedTarget}+CAR-T+therapy`} target="_blank" rel="noopener noreferrer" className="dossier-verify-link">PubMed <ExternalLink size={9}/></a>
                          <a href={`https://clinicaltrials.gov/search?term=${selectedTarget}+CAR-T`} target="_blank" rel="noopener noreferrer" className="dossier-verify-link">ClinicalTrials.gov <ExternalLink size={9}/></a>
                          <a href={`https://www.ncbi.nlm.nih.gov/gene/?term=${selectedTarget}[Gene+Name]+AND+Homo+sapiens[Organism]`} target="_blank" rel="noopener noreferrer" className="dossier-verify-link">NCBI Gene <ExternalLink size={9}/></a>
                        </div>
                      </div>
                    </div>
                  ) : (
                    <div className="ai-reasoning-loading" style={{ padding: "20px" }}>
                      <div className="spinner" /><span>Starting dossier generation...</span>
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* ── Tab: Expression ── */}
            {rightTab === "expression" && (
              <div className="tab-content">
                <div className="expression-card fade-in">
                  <div className="expression-header">
                    <BarChart2 size={13} /> Expression Profile
                    {expressionData && <span className="expression-source-badge">{expressionData.source === "uniprot" ? "UniProt" : "Local data"}</span>}
                  </div>
                  {loadingExpression ? (
                    <div className="ai-reasoning-loading" style={{ padding: "20px" }}>
                      <div className="spinner" /><span>Fetching from UniProt...</span>
                    </div>
                  ) : expressionData ? (
                    <div className="expression-body">
                      {expressionData.function_summary && <div className="expression-section"><span className="expression-label">Function</span><p className="expression-text">{expressionData.function_summary}</p></div>}
                      {expressionData.subcellular_locations.length > 0 && (
                        <div className="expression-section">
                          <span className="expression-label">Subcellular Location</span>
                          <div className="expression-tags">{expressionData.subcellular_locations.map((loc, i) => <span key={i} className="expression-tag">{loc}</span>)}</div>
                        </div>
                      )}
                      {expressionData.tissue_specificity && <div className="expression-section"><span className="expression-label">Tissue Specificity</span><p className="expression-text">{expressionData.tissue_specificity}</p></div>}
                      {(expressionData.mass_kda || expressionData.length) && (
                        <div className="expression-stats">
                          {expressionData.length && <div className="expression-stat"><span className="expression-stat-val">{expressionData.length}</span><span className="expression-stat-label">residues</span></div>}
                          {expressionData.mass_kda && <div className="expression-stat"><span className="expression-stat-val">{expressionData.mass_kda}</span><span className="expression-stat-label">kDa</span></div>}
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="ai-reasoning-loading" style={{ padding: "20px" }}>
                      <div className="spinner" /><span>Loading expression data...</span>
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* ── Tab: 4D Screen ── */}
            {rightTab === "screen" && (
              <div className="tab-content">
                {selectedTarget ? (
                  <div className="screening-panel fade-in" id="screening-panel">
                    <div className="screening-header">
                      <Microscope size={13} /> 4-Dimension Receptor Screen
                      <span className="screening-header-note">All data from public databases. Source link on every value.</span>
                    </div>
                    <div className="screening-input-row">
                      <div className="screening-cell-input">
                        <label className="screening-label">Target cell type</label>
                        <div className="screening-input-group">
                          <input className="screening-text-input" type="text" placeholder="e.g. B cell, plasma cell, T cell..."
                            value={cellTypeInput} onChange={(e) => setCellTypeInput(e.target.value)}
                            onKeyDown={(e) => { if (e.key === "Enter" && cellTypeInput.trim()) runScreening(selectedTarget, cellTypeInput, screeningWeights); }} />
                          <button className="screening-run-btn" disabled={!cellTypeInput.trim() || loadingScreening}
                            onClick={() => runScreening(selectedTarget, cellTypeInput, screeningWeights)}>
                            {loadingScreening ? "Running..." : "Run"}
                          </button>
                          <button className={`screening-settings-btn ${showSettingsPanel ? "active" : ""}`} title="Scoring weights"
                            onClick={() => setShowSettingsPanel(!showSettingsPanel)}>
                            <Settings size={14} />
                          </button>
                        </div>
                      </div>
                    </div>
                    {showSettingsPanel && (
                      <div className="screening-settings-panel">
                        <div className="settings-title">Dimension Weights (must sum to 100%)</div>
                        <div className="settings-weights">
                          {(["expression","internalization","shedding","homology"] as const).map(dim => (
                            <div key={dim} className="settings-weight-row">
                              <label className="settings-dim-label">{dim.charAt(0).toUpperCase()+dim.slice(1)}</label>
                              <input type="number" className="settings-weight-input" min={0} max={100} step={5}
                                value={Math.round(screeningWeights[dim] * 100)}
                                onChange={(e) => { const v = parseInt(e.target.value)/100; setScreeningWeights(prev => ({...prev, [dim]: isNaN(v)?0:v})); }} />
                              <span className="settings-pct">%</span>
                            </div>
                          ))}
                          <div className="settings-total">
                            Total: {Math.round(Object.values(screeningWeights).reduce((a,b)=>a+b,0)*100)}%
                            {Math.abs(Object.values(screeningWeights).reduce((a,b)=>a+b,0)-1.0)>0.01 && <span className="settings-error"> ← must equal 100%</span>}
                          </div>
                        </div>
                        <button className="settings-apply-btn" onClick={() => { setShowSettingsPanel(false); if (screeningData) runScreening(selectedTarget, cellTypeInput, screeningWeights); }}>Apply & Recalculate</button>
                      </div>
                    )}
                    {screeningData?.requires_confirmation && (
                      <div className="screening-confirm-box">
                        <AlertTriangle size={13} /> Cell type &ldquo;{cellTypeInput}&rdquo; was not uniquely matched.
                        <div className="screening-candidates">
                          {(screeningData.cell_type_candidates || []).slice(0,5).map((c: any, i: number) => (
                            <button key={i} className="screening-candidate-btn"
                              onClick={() => { setCellTypeInput(c.cell_type_name); runScreening(selectedTarget, c.cell_type_name, screeningWeights); }}>
                              {c.cell_type_name}<span className="candidate-me">me={c.mean_expression?.toFixed(2)}</span>
                            </button>
                          ))}
                        </div>
                      </div>
                    )}
                    {loadingScreening && (
                      <div className="screening-loading"><div className="spinner" /><span>Querying HPA · CELLxGENE · UniProt · Ensembl Compara...</span></div>
                    )}
                    {screeningData && !screeningData.requires_confirmation && !loadingScreening && (() => {
                      const dims = screeningData.dimensions || {};
                      const scores = screeningData.scores || {};
                      const ws = screeningData.weighted_score || {};
                      return (
                        <div className="screening-results">
                          <div className="stotal">
                            <div className="stotal-left">
                              <span className="stotal-label">Weighted Score</span>
                              <span className={`stotal-value stotal-value--${SCORE_TIER(ws.total ?? 0)}`}>{ws.total?.toFixed(2) ?? "—"}</span>
                              <span className="smethod-badge smethod-badge--db"><CheckCircle size={9}/> Formula</span>
                            </div>
                            <div className="stotal-dims-breakdown">
                              {ws.breakdown && Object.entries(ws.breakdown).map(([dim, info]: [string, any]) => (
                                <div key={dim} className="stotal-dim-row">
                                  <span className="stotal-dim-label">{dim.slice(0,3).toUpperCase()}</span>
                                  <div className="stotal-dim-bar"><div className={`stotal-dim-fill stotal-dim-fill--${SCORE_TIER(info.raw_score)}`} style={{ width: `${info.raw_score*100}%` }} /></div>
                                  <span className="stotal-dim-num">{info.raw_score?.toFixed(2)}</span>
                                  <span className="stotal-dim-weight">×{(info.weight*100).toFixed(0)}%</span>
                                </div>
                              ))}
                            </div>
                            <span className="stotal-formula">{ws.formula}</span>
                          </div>
                          <div className="slegend">
                            <span className="slegend-item slegend-db"><CheckCircle size={11} /> Curated sources — deterministic</span>
                            <span className="slegend-sep">·</span>
                            <span className="slegend-item slegend-ai"><AlertTriangle size={11} /> AI-assisted — labeled where used</span>
                          </div>
                          <div className="screening-dims">
                            <div className="sdim-card">
                              <div className="sdim-top"><span className="sdim-name">Expression &amp; Specificity</span><span className="smethod-badge smethod-badge--db"><CheckCircle size={9}/> Curated</span></div>
                              <ScoreMeter score={scores.expression ?? 0} />
                              <div className="sdim-sources">
                                {dims.expression?.tissue?.source_url && <a href={dims.expression.tissue.source_url} target="_blank" rel="noopener" className="sdim-src-btn">HPA <ExternalLink size={9}/></a>}
                                {dims.expression?.single_cell?.source_url && <a href={dims.expression.single_cell.source_url} target="_blank" rel="noopener" className="sdim-src-btn">CZ CELLxGENE <ExternalLink size={9}/></a>}
                              </div>
                              <div className="sdim-facts">
                                {dims.expression?.tissue?.available && (
                                  <div className="sdim-fact">
                                    <span className="sdim-fact-k">Tissue</span>
                                    <span className="sdim-fact-v">{TISSUE_CAT_HUMAN[dims.expression.tissue.tissue_specificity_category ?? ""] || dims.expression.tissue.tissue_specificity_category}</span>
                                    {dims.expression.tissue.tissues && Object.keys(dims.expression.tissue.tissues).length > 0 && (
                                      <span className="sdim-fact-sub">{Object.entries(dims.expression.tissue.tissues as Record<string,number>).map(([t,v]) => `${t}: ${v} nTPM`).join(" · ")}</span>
                                    )}
                                  </div>
                                )}
                                {dims.expression?.target_cell_type_resolved && (
                                  <div className="sdim-fact">
                                    <span className="sdim-fact-k">Target cell type</span>
                                    <span className="sdim-fact-v">{dims.expression.target_cell_type_resolved.name}</span>
                                    <span className="sdim-fact-sub">match confidence: {(dims.expression.target_cell_type_resolved.match_confidence*100).toFixed(0)}%</span>
                                  </div>
                                )}
                                {dims.expression?.score_breakdown?.specificity_ratio != null && (
                                  <div className="sdim-fact">
                                    <span className="sdim-fact-k">Specificity ratio</span>
                                    <span className="sdim-fact-v">{dims.expression.score_breakdown.specificity_ratio}×</span>
                                    <span className="sdim-fact-sub">target cell expression ÷ mean(all other cell types)</span>
                                  </div>
                                )}
                              </div>
                            </div>
                            <div className="sdim-card">
                              <div className="sdim-top"><span className="sdim-name">Internalization</span><span className="smethod-badge smethod-badge--db"><CheckCircle size={9}/> Curated</span></div>
                              <ScoreMeter score={scores.internalization ?? 0} />
                              <div className="sdim-sources">{dims.internalization?.uniprot_url && <a href={dims.internalization.uniprot_url} target="_blank" rel="noopener" className="sdim-src-btn">UniProt <ExternalLink size={9}/></a>}</div>
                              {(() => { const st = dims.internalization?.internalization?.status ?? "unknown"; const tier = st==="confirmed"?"high":st==="uncertain"?"mid":"low"; return <div className={`sdim-verdict sdim-verdict--${tier}`}>{STATUS_HUMAN[st]??st}</div>; })()}
                              {dims.internalization?.internalization?.annotations?.slice(0,2).map((ann: any, i: number) => (
                                <div key={i} className="sdim-fact">
                                  <span className="sdim-fact-k">Evidence [{ann.evidence_code}]</span>
                                  <a href={ann.source_url} target="_blank" rel="noopener" className="sdim-src-link">{ann.go_term?.substring(0,55)} <ExternalLink size={9}/></a>
                                  <span className="sdim-fact-sub">{ann.evidence_meaning?.split(" — ")[0]}</span>
                                </div>
                              ))}
                              {dims.internalization?.internalization?.ui_warning && <div className="sdim-caution"><AlertTriangle size={10}/> {dims.internalization.internalization.ui_warning}</div>}
                              <a href={dims.internalization?.internalization?.pubmed_fallback_url} target="_blank" rel="noopener" className="sdim-pubmed">Search PubMed: {selectedTarget} internalization <ExternalLink size={9}/></a>
                            </div>
                            <div className="sdim-card">
                              <div className="sdim-top"><span className="sdim-name">Ectodomain Shedding Risk</span><span className="smethod-badge smethod-badge--db"><CheckCircle size={9}/> Curated</span></div>
                              <ScoreMeter score={scores.shedding ?? 0} />
                              <div className="sdim-score-context">Higher score = lower shedding risk. Confirmed shedding scores 0.</div>
                              <div className="sdim-sources">{dims.shedding?.shedding?.source_url && <a href={dims.shedding.shedding.source_url} target="_blank" rel="noopener" className="sdim-src-btn">UniProt PTM <ExternalLink size={9}/></a>}</div>
                              {(() => { const st=dims.shedding?.shedding?.status??"unknown"; const tier=(st==="confirmed")?"low":(st==="low_risk")?"high":"mid"; const label=SHEDDING_HUMAN[st]??STATUS_HUMAN[st]??st; return <div className={`sdim-verdict sdim-verdict--${tier}`}>{label}{dims.shedding?.shedding?.ecd_size_aa && <span className="sdim-verdict-sub"> · ECD {dims.shedding.shedding.ecd_size_aa} aa</span>}</div>; })()}
                              {dims.shedding?.shedding?.evidence?.map((ev: any, i: number) => <div key={i} className="sdim-fact"><span className="sdim-fact-k">{ev.type}</span><a href={ev.source_url} target="_blank" rel="noopener" className="sdim-src-link">{ev.keyword||ev.detail?.substring(0,50)} <ExternalLink size={9}/></a></div>)}
                              {dims.shedding?.shedding?.ecd_warning && <div className="sdim-caution"><AlertTriangle size={10}/> {dims.shedding.shedding.ecd_warning}</div>}
                              <a href={dims.shedding?.shedding?.pubmed_fallback_url} target="_blank" rel="noopener" className="sdim-pubmed">Search PubMed: {selectedTarget} ADAM17 shedding <ExternalLink size={9}/></a>
                            </div>
                            <div className="sdim-card">
                              <div className="sdim-top"><span className="sdim-name">Cross-Species Homology</span><span className="smethod-badge smethod-badge--db"><CheckCircle size={9}/> Curated</span></div>
                              <ScoreMeter score={scores.homology ?? 0} />
                              <div className="sdim-sources">{dims.homology?.species?.[0]?.source_url && <a href="https://www.ensembl.org/Human/Gene/Compara_Ortholog" target="_blank" rel="noopener" className="sdim-src-btn">Ensembl Compara <ExternalLink size={9}/></a>}</div>
                              <div className="sdim-fact">
                                <span className="sdim-fact-k">Mean sequence identity</span>
                                <span className="sdim-fact-v">{dims.homology?.mean_identity_pct?.toFixed(1)??"—"}% across {dims.homology?.n_species_found}/4 species</span>
                              </div>
                              <div className="sdim-species-list">
                                {dims.homology?.species?.map((sp: any) => (
                                  <div key={sp.species_name} className="sdim-species-row">
                                    <span className="sdim-species-name">{sp.species_name}</span>
                                    {sp.found ? <a href={sp.source_url} target="_blank" rel="noopener" className="sdim-src-link sdim-species-pct">{sp.identity_pct?.toFixed(1)}% <ExternalLink size={8}/></a>
                                      : <a href={sp.blast_link} target="_blank" rel="noopener" className="sdim-pubmed sdim-species-pct">Not found — run BLASTp <ExternalLink size={8}/></a>}
                                  </div>
                                ))}
                              </div>
                              {dims.homology?.data_gap_note && <div className="sdim-data-gap"><Zap size={10}/>{" Binding pocket conservation requires structural data (PDB). ECD % identity used as proxy. "}<a href={dims.homology.rcsb_link} target="_blank" rel="noopener" className="sdim-src-link">Check RCSB <ExternalLink size={9}/></a></div>}
                            </div>
                          </div>
                          <div className="sai-note">
                            <div className="sai-note-header"><AlertTriangle size={12}/> Where AI is used in this tool</div>
                            <p>The 4 dimension scores above are <strong>100% deterministic</strong> — curated database queries and formula only. AI is used in 2 optional places, both labeled with an amber callout:</p>
                            <div className="sai-note-items">
                              <div className="sai-note-item"><span className="sai-note-num">1</span><span><strong>Target Engagement Risk</strong> — LLM reads UniProt function annotation and writes a 1-sentence risk judgment. Input: database text. No numbers generated.</span></div>
                              <div className="sai-note-item"><span className="sai-note-num">2</span><span><strong>Batch ranking narrative</strong> — When screening multiple genes, LLM receives all 4 dimension scores and writes 2 sentences explaining why the top candidate leads. Input: scores only.</span></div>
                            </div>
                          </div>
                        </div>
                      );
                    })()}
                  </div>
                ) : (
                  <div className="tab-empty-state">
                    <FlaskConical size={32} className="viewer-empty-icon" />
                    <span className="viewer-empty-text">Select a protein to run the 4D screen.</span>
                  </div>
                )}
              </div>
            )}

          </div>
        </div>
      )}
    </div>
  );
};

export default App;
