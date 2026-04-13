// TargetLens shared TypeScript interfaces

export interface SearchResult {
  gene: string;
  aliases: string[];
  uniprot: string;
  name: string;
  family: string;
  organism: string;
  registered: boolean;
}

export interface FamilyMember {
  gene: string;
  uniprot: string;
  name: string;
}

export interface FamilyData {
  family: string;
  source_uniprot: string;
  members: FamilyMember[];
}

export interface ReferenceLink {
  source: string;
  url: string;
  description: string;
}

export interface SummaryData {
  gene: string;
  summary: { expression: string; clinical_status: string; toxicity: string; outlook: string; key_trials: string[] };
  references: ReferenceLink[];
  source: string;
}

export interface FeasibilityData {
  gene: string;
  assessment: { verdict: string; confidence: number; recommendation: string; surface_expression: { present: boolean; detail: string }; tumor_specificity: { adequate: boolean; detail: string }; known_toxicity: { severe: boolean; detail: string }; antigen_escape: { risk: string; detail: string } };
  source: string;
}

// --- New types replacing AI scoring / compare / rank ---

export interface DossierData {
  gene: string;
  dossier: {
    mechanism: string;
    therapeutic_relevance: string;
    key_unknowns: string;
    research_gaps: string;
  };
  source: string;
  model: string | null;
}

export interface ExpressionData {
  gene: string;
  uniprot: string;
  subcellular_locations: string[];
  tissue_specificity: string;
  function_summary: string;
  mass_kda: number | null;
  length: number | null;
  source: string;
}

export interface RiskFlag {
  id: string;
  label: string;
  severity: "positive" | "info" | "warning" | "danger";
  detail: string;
}

export interface RiskData {
  gene: string;
  flags: RiskFlag[];
}
