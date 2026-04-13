import { useState, useEffect, useRef, useCallback } from "react";
import type { SearchResult, FamilyMember, FamilyData, DossierData, ExpressionData, RiskData, SummaryData, FeasibilityData } from "../types";

export function useTargetLens() {
  const [stage, setStage] = useState("PLANNING");
  const [selectedTarget, setSelectedTarget] = useState<string | null>(null);
  const [localPdbUrl, setLocalPdbUrl] = useState<string | undefined>(undefined);
  const [plddt, setPlddt] = useState<number[] | undefined>(undefined);
  const [foldMeta, setFoldMeta] = useState<any>(null);

  // Search state
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<SearchResult[]>([]);
  const [isSearching, setIsSearching] = useState(false);
  const [showSearchResults, setShowSearchResults] = useState(false);
  const [searchMode, setSearchMode] = useState(false);
  const [searchCandidates, setSearchCandidates] = useState<SearchResult[]>([]);
  const searchTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const searchAbortRef = useRef<AbortController | null>(null);
  const searchContainerRef = useRef<HTMLDivElement>(null);

  // Family state
  const [familyData, setFamilyData] = useState<FamilyData | null>(null);
  const [loadingFamily, setLoadingFamily] = useState(false);

  // Feasibility cache
  const [feasibilityCache, setFeasibilityCache] = useState<Record<string, FeasibilityData>>({});

  // Literature summary
  const [summaryData, setSummaryData] = useState<SummaryData | null>(null);
  const [loadingSummary, setLoadingSummary] = useState(false);

  // Target Dossier (replaces AI scoring)
  const [dossierData, setDossierData] = useState<DossierData | null>(null);
  const [loadingDossier, setLoadingDossier] = useState(false);

  // Expression profile (real data from UniProt)
  const [expressionData, setExpressionData] = useState<ExpressionData | null>(null);
  const [loadingExpression, setLoadingExpression] = useState(false);

  // Risk flags (rule-based, instant)
  const [riskCache, setRiskCache] = useState<Record<string, RiskData>>({});

  // Verification tab
  const [verificationTab, setVerificationTab] = useState<"verify" | "literature">("verify");

  // 4-Dimension Screening
  const [screeningData, setScreeningData] = useState<any>(null);
  const [loadingScreening, setLoadingScreening] = useState(false);
  const [cellTypeInput, setCellTypeInput] = useState("");
  const [screeningWeights, setScreeningWeights] = useState<Record<string, number>>({
    expression: 0.35, internalization: 0.25, shedding: 0.20, homology: 0.20,
  });
  const [showSettingsPanel, setShowSettingsPanel] = useState(false);
  const [showScreeningPanel, setShowScreeningPanel] = useState(false);

  // Fold cache — preserves structure data for switching between proteins
  const [foldCache, setFoldCache] = useState<Record<string, { localPdbUrl: string; plddt: number[]; foldMeta: any }>>({});

  // Close search dropdown on outside click
  useEffect(() => {
    const handleClick = (e: MouseEvent) => {
      if (searchContainerRef.current && !searchContainerRef.current.contains(e.target as Node)) {
        setShowSearchResults(false);
      }
    };
    document.addEventListener("mousedown", handleClick);
    return () => document.removeEventListener("mousedown", handleClick);
  }, []);

  const fetchFamily = async (uniprotId: string) => {
    setLoadingFamily(true);
    try {
      const resp = await fetch(`http://localhost:8001/family?uniprot=${uniprotId}`);
      if (resp.ok) {
        const data = await resp.json();
        setFamilyData(data);
      }
    } catch (err) {
      console.error("Failed to fetch family:", err);
    } finally {
      setLoadingFamily(false);
    }
  };

  const fetchFeasibility = async (gene: string) => {
    const key = gene.toUpperCase();
    if (feasibilityCache[key]) return;
    try {
      const resp = await fetch(`http://localhost:8001/feasibility?gene=${encodeURIComponent(gene)}`);
      if (resp.ok) {
        const data: FeasibilityData = await resp.json();
        setFeasibilityCache(prev => ({ ...prev, [key]: data }));
      }
    } catch (err) {
      console.error("Feasibility fetch failed:", err);
    }
  };

  const fetchRisks = async (gene: string) => {
    const key = gene.toUpperCase();
    if (riskCache[key]) return;
    try {
      const resp = await fetch(`http://localhost:8001/risks?gene=${encodeURIComponent(gene)}`);
      if (resp.ok) {
        const data: RiskData = await resp.json();
        setRiskCache(prev => ({ ...prev, [key]: data }));
      }
    } catch (err) {
      console.error("Risk flags fetch failed:", err);
    }
  };

  const fetchDossier = async (gene: string) => {
    setLoadingDossier(true);
    setDossierData(null);
    try {
      const resp = await fetch(`http://localhost:8001/dossier?gene=${encodeURIComponent(gene)}`);
      if (resp.ok) {
        const data: DossierData = await resp.json();
        setDossierData(data);
      }
    } catch (err) {
      console.error("Dossier fetch failed:", err);
    } finally {
      setLoadingDossier(false);
    }
  };

  const fetchExpression = async (gene: string, uniprot?: string) => {
    setLoadingExpression(true);
    setExpressionData(null);
    try {
      let url = `http://localhost:8001/expression?gene=${encodeURIComponent(gene)}`;
      if (uniprot) url += `&uniprot=${encodeURIComponent(uniprot)}`;
      const resp = await fetch(url);
      if (resp.ok) {
        const data: ExpressionData = await resp.json();
        setExpressionData(data);
      }
    } catch (err) {
      console.error("Expression fetch failed:", err);
    } finally {
      setLoadingExpression(false);
    }
  };

  const fetchSummary = async (gene: string) => {
    setLoadingSummary(true);
    setSummaryData(null);
    try {
      const resp = await fetch(`http://localhost:8001/summary?gene=${encodeURIComponent(gene)}`);
      if (resp.ok) {
        const data: SummaryData = await resp.json();
        setSummaryData(data);
      }
    } catch (err) {
      console.error("Summary fetch failed:", err);
    } finally {
      setLoadingSummary(false);
    }
  };

  // Debounced search
  const handleSearchInput = useCallback((value: string) => {
    setSearchQuery(value);
    if (searchTimerRef.current) clearTimeout(searchTimerRef.current);

    if (value.length < 2) {
      setSearchResults([]);
      setShowSearchResults(false);
      return;
    }

    setIsSearching(true);
    setShowSearchResults(true);
    searchTimerRef.current = setTimeout(async () => {
      searchAbortRef.current?.abort();
      const controller = new AbortController();
      searchAbortRef.current = controller;
      try {
        const resp = await fetch(`http://localhost:8001/search?q=${encodeURIComponent(value)}&limit=10`, {
          signal: controller.signal,
        });
        if (resp.ok) {
          const data = await resp.json();
          if (!controller.signal.aborted) {
            setSearchResults(data.results);
            data.results.slice(0, 5).forEach((r: SearchResult) => {
              fetchFeasibility(r.gene);
              fetchRisks(r.gene);
            });
          }
        }
      } catch (err) {
        if ((err as Error).name !== "AbortError") {
          console.error("Search failed:", err);
        }
      } finally {
        if (!controller.signal.aborted) {
          setIsSearching(false);
        }
      }
    }, 300);
  }, []);

  // Lightweight select — no API calls, just sets the active protein
  const handleTargetSelect = (name: string, uniprot?: string, description?: string) => {
    setSelectedTarget(name);
    setFamilyData(null);
    setSummaryData(null);
    setDossierData(null);
    setExpressionData(null);
    setVerificationTab("verify");

    // Restore from cache if previously folded
    const cached = foldCache[name.toUpperCase()];
    if (cached) {
      setLocalPdbUrl(cached.localPdbUrl);
      setPlddt(cached.plddt);
      setFoldMeta(cached.foldMeta);
      setStage("COMPLETED");
    } else {
      setLocalPdbUrl(undefined);
      setPlddt(undefined);
      setFoldMeta(null);
      setStage("PLANNING");
    }
  };

  // User-triggered: load 3D structure
  const loadStructure = async () => {
    if (!selectedTarget) return;
    const gene = selectedTarget;
    const candidate = searchCandidates.find(c => c.gene === gene);

    // Already cached
    if (foldCache[gene.toUpperCase()]) {
      const cached = foldCache[gene.toUpperCase()];
      setLocalPdbUrl(cached.localPdbUrl);
      setPlddt(cached.plddt);
      setFoldMeta(cached.foldMeta);
      setStage("COMPLETED");
      return;
    }

    setStage("FOLDING");
    try {
      const body: any = { gene, source: "auto" };
      if (candidate?.uniprot) body.uniprot = candidate.uniprot;
      if (candidate?.name) body.description = candidate.name;

      const response = await fetch("http://localhost:8001/fold", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body)
      });

      if (!response.ok) {
        const err = await response.json();
        console.error("Forge error:", err);
        setStage("PLANNING");
        return;
      }

      const data = await response.json();

      const pdbForViewer = data.pdb_text.split('\n').map((line: string) => {
        if (line.startsWith('ATOM') || line.startsWith('HETATM')) {
          const bf = parseFloat(line.substring(60, 66));
          if (!isNaN(bf) && bf >= 0 && bf <= 100) {
            const inverted = (100 - bf).toFixed(2);
            return line.substring(0, 60) + inverted.padStart(6) + line.substring(66);
          }
        }
        return line;
      }).join('\n');

      const blob = new Blob([pdbForViewer], { type: 'text/plain' });
      const url = URL.createObjectURL(blob);
      const meta = {
        source: data.source,
        n_residues: data.n_residues,
        mean_plddt: data.mean_plddt,
        description: data.description,
        uniprot: data.uniprot,
        pdb_id: data.pdb_id,
      };
      setLocalPdbUrl(url);
      setPlddt(data.plddt);
      setFoldMeta(meta);
      setFoldCache(prev => ({ ...prev, [gene.toUpperCase()]: { localPdbUrl: url, plddt: data.plddt, foldMeta: meta } }));
      setStage("COMPLETED");

      if (data.uniprot) {
        fetchFamily(data.uniprot);
      }
    } catch (err) {
      console.error("Failed to fetch structure:", err);
      setStage("PLANNING");
    }
  };

  const handleSearchSelect = (result: SearchResult) => {
    if (searchTimerRef.current) { clearTimeout(searchTimerRef.current); searchTimerRef.current = null; }
    setShowSearchResults(false);
    setSearchResults([]);
    setSearchQuery("");
    setSearchMode(true);
    setSearchCandidates(prev => {
      const exists = prev.some(c => c.uniprot === result.uniprot);
      return exists ? prev : [...prev, result];
    });
    handleTargetSelect(result.gene, result.uniprot, result.name);
  };

  const handleSearchAdd = (result: SearchResult) => {
    const wasWelcome = !searchMode && searchCandidates.length === 0;
    setSearchMode(true);
    setSearchCandidates(prev => {
      const exists = prev.some(c => c.uniprot === result.uniprot);
      return exists ? prev : [...prev, result];
    });
    fetchFeasibility(result.gene);
    fetchRisks(result.gene);
    if (wasWelcome) {
      setShowSearchResults(false);
      setSearchResults([]);
      setSearchQuery("");
    }
  };

  const runScreening = async (gene: string, cellType: string, weights?: Record<string, number>) => {
    if (!cellType.trim()) return;
    setLoadingScreening(true);
    setScreeningData(null);
    try {
      const resp = await fetch("http://localhost:8001/screening/score", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ gene, cell_type: cellType, weights: weights ?? null }),
      });
      if (resp.ok) {
        const data = await resp.json();
        setScreeningData(data);
      }
    } catch (err) {
      console.error("Screening failed:", err);
    } finally {
      setLoadingScreening(false);
    }
  };

  const handleClearSearch = () => {
    if (searchTimerRef.current) {
      clearTimeout(searchTimerRef.current);
      searchTimerRef.current = null;
    }
    searchAbortRef.current?.abort();
    searchAbortRef.current = null;
    setIsSearching(false);
    setSearchQuery("");
    setSearchResults([]);
    setShowSearchResults(false);
    setSearchMode(false);
    setSearchCandidates([]);
    setSelectedTarget(null);
    setFamilyData(null);
    setDossierData(null);
    setExpressionData(null);
    setScreeningData(null);
    setCellTypeInput("");
    setShowScreeningPanel(false);
    setStage("PLANNING");
  };

  const handleFamilyMemberClick = (member: FamilyMember) => {
    if (searchMode) {
      setSearchCandidates(prev => {
        const exists = prev.some(c => c.uniprot === member.uniprot);
        if (exists) return prev;
        return [...prev, { gene: member.gene, aliases: [], uniprot: member.uniprot, name: member.name, family: "", organism: "Homo sapiens", registered: false }];
      });
    }
    handleTargetSelect(member.gene, member.uniprot, member.name);
  };

  const progressWidth = stage === "PLANNING" ? "25%" : stage === "FOLDING" ? "65%" : "100%";

  return {
    // State
    stage,
    selectedTarget,
    localPdbUrl,
    plddt,
    foldMeta,
    searchQuery,
    searchResults,
    isSearching,
    showSearchResults,
    searchMode,
    searchCandidates,
    searchContainerRef,
    familyData,
    loadingFamily,
    feasibilityCache,
    summaryData,
    loadingSummary,
    dossierData,
    loadingDossier,
    expressionData,
    loadingExpression,
    riskCache,
    verificationTab,
    foldCache,
    progressWidth,
    screeningData,
    loadingScreening,
    cellTypeInput,
    setCellTypeInput,
    screeningWeights,
    setScreeningWeights,
    showSettingsPanel,
    setShowSettingsPanel,
    showScreeningPanel,
    setShowScreeningPanel,

    // Actions
    setShowSearchResults,
    setVerificationTab,
    runScreening,
    handleSearchInput,
    handleSearchSelect,
    handleSearchAdd,
    handleClearSearch,
    handleTargetSelect,
    loadStructure,
    fetchDossier,
    fetchExpression,
    fetchSummary,
    handleFamilyMemberClick,
  };
}
