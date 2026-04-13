"""LLM prompt builders and system messages for all 5 AI functions."""

from data.locations import PROTEIN_LOCATIONS
from data.registry import GENE_REGISTRY

# ---------------------------------------------------------------------------
# System messages
# ---------------------------------------------------------------------------

SCORE_SYSTEM_MSG = (
    "You are a CAR-T therapy expert scoring protein targets. Be evidence-based: "
    "use the subcellular location and calibration anchors provided. Do not invent "
    "clinical trials. Use the full 0-1 range — different proteins should get different "
    "scores. Respond ONLY with valid JSON."
)

COMPARE_SYSTEM_MSG = (
    "You are a CAR-T therapy expert comparing protein targets. "
    "Be evidence-based. Use the subcellular locations provided. "
    "Do not invent clinical trials. Respond ONLY with valid JSON."
)

SUMMARY_SYSTEM_MSG = (
    "You are a biomedical research expert summarizing protein targets for CAR-T therapy. "
    "Be factual and conservative. If you are unsure about clinical trials, say so — do NOT fabricate trial names or NCT numbers. "
    "Respond ONLY with valid JSON."
)

RANK_SYSTEM_MSG = (
    "You are a CAR-T therapy expert explaining target rankings to a scientific team. "
    "Be concise and evidence-based. Respond ONLY with valid JSON."
)

FEASIBILITY_SYSTEM_MSG = (
    "You are a CAR-T therapy expert assessing whether a protein is a feasible target. "
    "Be conservative: if in doubt, say CAUTION, not GO. "
    "Do not fabricate clinical data. Respond ONLY with valid JSON."
)

DOSSIER_SYSTEM_MSG = (
    "You are a biomedical research expert preparing a target dossier for a scientific team evaluating CAR-T targets. "
    "Write in clear, factual prose. If you are unsure about something, say so — do NOT fabricate data or trial names. "
    "Respond ONLY with valid JSON."
)

# ---------------------------------------------------------------------------
# Prompt builders
# ---------------------------------------------------------------------------


def build_score_prompt(gene: str, description: str, family: str, context: str) -> str:
    """Build the scoring prompt for the LLM with grounding rules and calibration examples.

    v4: fixes stability misunderstanding, anti-zero-default, safety reads location detail.
    """
    location = PROTEIN_LOCATIONS.get(gene, "unknown (check UniProt for subcellular location)")

    return f"""Score {gene} ({description}, family: {family}) as a CAR-T target for {context}.

KNOWN FACT — {gene} subcellular location: {location}

IMPORTANT — READ CAREFULLY BEFORE SCORING:

A) NEVER score 0.00 for any dimension. The minimum meaningful score is 0.05. Only intracellular proteins get logic_gate and efficacy near 0.05. All other dimensions should use the full 0.05-0.95 range.

B) STABILITY measures the protein's physical persistence — does it stay on the cell surface or get shed/downregulated? This is a property of the PROTEIN ITSELF, NOT whether it's a good CAR-T target.
   - Intracellular proteins are physically very stable (they don't shed or get downregulated) — score stability 0.80-0.90.
   - Surface receptors (transmembrane) are generally stable — score 0.70-0.90.
   - GPI-anchored proteins or soluble forms may shed — score 0.50-0.70.
   - Antigens with known escape/downregulation (e.g., CD19 loss) — score 0.60-0.75.

C) SAFETY measures off-tumor toxicity. READ the location description carefully:
   - If it says "on ALL T cells" or "on ALL white blood cells" or "stem cells" → safety should be very low (0.05-0.15)
   - If it says "broadly expressed on epithelial tissues" or "cardiac/lung/GI" → safety should be low (0.20-0.35)
   - If it says "B-cell only" or "plasma cell" or restricted lineage → safety can be high (0.70-0.90)
   - "Cell surface" alone does NOT mean safe. You must check WHICH normal cells express it.

D) EFFICACY = actual CAR-T clinical trial evidence:
   - 0.85-0.95: FDA-approved CAR-T products exist (CD19, BCMA)
   - 0.60-0.80: Late-stage clinical trials with response data, OR validated by FDA-approved bispecific/ADC for the same target
   - 0.40-0.60: Early-phase CAR-T trials or closely related modality validates the target
   - 0.15-0.35: Preclinical CAR-T only, or very early Phase I
   - 0.05-0.15: No CAR-T trials (intracellular targets)
   - If you are unsure whether clinical trials exist, score 0.30-0.45 (not zero).

E) LOGIC_GATE = overall CAR-T suitability:
   - 0.80-0.95: Proven CAR-T target
   - 0.50-0.75: Viable but limited by safety, solid tumor barriers, or unproven
   - 0.20-0.45: Major hurdles (broad normal expression, questionable viability)
   - 0.05-0.15: Fundamentally unsuitable (intracellular, fratricide, stem cell ablation)

CALIBRATION ANCHORS — your scores must be consistent with these:
- CD19 [B-cell surface, FDA-approved]: safety=0.85, efficacy=0.95, stability=0.75, logic_gate=0.92
- BCMA [plasma cell surface, FDA-approved]: safety=0.75, efficacy=0.88, stability=0.68, logic_gate=0.85
- GPRC5D [surface, FDA-validated bispecific]: safety=0.72, efficacy=0.76, stability=0.74, logic_gate=0.82
- HER2 [surface, on cardiac/lung tissue]: safety=0.25, efficacy=0.50, stability=0.88, logic_gate=0.40
- EGFR [surface, broadly on epithelium]: safety=0.22, efficacy=0.45, stability=0.82, logic_gate=0.35
- CLDN18.2 [surface, emerging]: safety=0.58, efficacy=0.52, stability=0.70, logic_gate=0.55
- PSMA [surface, on kidney/intestine too]: safety=0.48, efficacy=0.52, stability=0.82, logic_gate=0.58
- CD45 [surface, on ALL leukocytes]: safety=0.08, efficacy=0.58, stability=0.92, logic_gate=0.12
- CD34 [surface, on stem cells]: safety=0.08, efficacy=0.45, stability=0.75, logic_gate=0.10
- TP53 [intracellular, nuclear]: safety=0.20, efficacy=0.12, stability=0.90, logic_gate=0.05
- CD3E [surface, on ALL T cells]: safety=0.05, efficacy=0.50, stability=0.88, logic_gate=0.08

Now score {gene}. Reply ONLY valid JSON, no other text:
{{"safety":{{"score":0.00,"reasoning":"one sentence"}}, "efficacy":{{"score":0.00,"reasoning":"one sentence"}}, "stability":{{"score":0.00,"reasoning":"one sentence"}}, "logic_gate":{{"score":0.00,"reasoning":"one sentence"}}}}"""


def build_compare_prompt(gene_a: str, gene_b: str, context: str) -> str:
    loc_a = PROTEIN_LOCATIONS.get(gene_a, "unknown")
    loc_b = PROTEIN_LOCATIONS.get(gene_b, "unknown")
    info_a = GENE_REGISTRY.get(gene_a, {})
    info_b = GENE_REGISTRY.get(gene_b, {})
    desc_a = info_a.get("description", gene_a)
    desc_b = info_b.get("description", gene_b)

    return f"""Compare {gene_a} vs {gene_b} as CAR-T targets for {context}.

KNOWN FACTS:
- {gene_a}: {desc_a}. Subcellular location: {loc_a}
- {gene_b}: {desc_b}. Subcellular location: {loc_b}

SCORING DIMENSIONS:
- safety: off-tumor toxicity risk (higher = safer). Surface proteins on restricted lineages are safer than broadly expressed ones.
- efficacy: clinical trial evidence for CAR-T (higher = more proven). FDA-approved > clinical trials > preclinical > none.
- stability: protein physical persistence on cell surface (higher = more stable). Transmembrane > GPI-anchored. Intracellular proteins are physically stable but not targetable.
- logic_gate: overall CAR-T suitability (higher = better candidate). Combines surface accessibility, safety, efficacy, and feasibility.

For each dimension, pick a winner and explain in ONE sentence why.
Then give an overall winner with a one-sentence summary.

Reply ONLY valid JSON:
{{"safety":{{"winner":"{gene_a} or {gene_b}","reasoning":"one sentence"}},"efficacy":{{"winner":"...","reasoning":"..."}},"stability":{{"winner":"...","reasoning":"..."}},"logic_gate":{{"winner":"...","reasoning":"..."}},"overall":{{"winner":"...","reasoning":"one-sentence summary"}}}}"""


def build_summary_prompt(gene: str, description: str, family: str, location: str) -> str:
    return f"""Summarize {gene} ({description}, family: {family}) as a CAR-T therapy target.

KNOWN FACT — {gene} subcellular location: {location}

Cover these areas based on what you know. If unsure, say "insufficient data" rather than guessing:
1. Expression profile — where is this protein expressed? (tumor types and normal tissues)
2. Clinical status — what is the current status of CAR-T trials targeting this protein?
3. Known toxicity — what safety concerns exist? (off-tumor effects, CRS, neurotoxicity)
4. Outlook — what is the future potential?
5. Key trials — list specific trial names or NCT numbers ONLY if you are confident they exist. Empty list is fine.

Reply ONLY valid JSON:
{{"expression":"one sentence","clinical_status":"one sentence","toxicity":"one sentence","outlook":"one sentence","key_trials":["trial name or NCT if known"]}}"""


def build_rank_prompt(candidates: list[dict], context: str) -> str:
    from svc.ranking import weighted_score

    ranked = sorted(candidates, key=weighted_score, reverse=True)

    ranked_text = ""
    for i, c in enumerate(ranked, 1):
        gene = c.get("gene", "?")
        s = c.get("scores", {})
        loc = PROTEIN_LOCATIONS.get(gene.upper(), "unknown")
        ranked_text += (
            f"{i}. {gene} — safety={s.get('safety', '?')}, efficacy={s.get('efficacy', '?')}, "
            f"stability={s.get('stability', '?')}, logic_gate={s.get('logic_gate', '?')} "
            f"[location: {loc}]\n"
        )

    top_n = min(3, len(ranked))
    top_genes = [ranked[i]["gene"] for i in range(top_n)]

    return f"""Given these scored CAR-T targets for {context}, ranked by average score:

{ranked_text}
Explain in ONE paragraph why the top {top_n} are preferred over the rest.
Then for each of the top {top_n}, give ONE sentence on their key advantage.

Reply ONLY valid JSON:
{{"summary":"one paragraph explaining the ranking logic","top_3":[{{"gene":"{top_genes[0] if top_genes else '?'}","rank":1,"advantage":"one sentence"}},{{"gene":"{top_genes[1] if len(top_genes) > 1 else '?'}","rank":2,"advantage":"one sentence"}},{{"gene":"{top_genes[2] if len(top_genes) > 2 else '?'}","rank":3,"advantage":"one sentence"}}]}}"""


def build_dossier_prompt(gene: str, description: str, family: str, location: str) -> str:
    return f"""Prepare a research dossier for {gene} ({description}, family: {family}) as a potential CAR-T therapy target.

KNOWN FACT — {gene} subcellular location: {location}

Write a structured brief covering these 4 areas. Use 2-4 sentences per area.
Be specific and evidence-based. If you don't know something, say "insufficient data" — do NOT guess.

1. MECHANISM — What does this protein do? Where is it expressed? What is its biological role?
2. THERAPEUTIC RELEVANCE — What makes this protein interesting (or not) as a CAR-T target? Any existing therapies targeting it?
3. KEY UNKNOWNS — What critical information is missing? What would a scientist need to investigate further?
4. RESEARCH GAPS — What experiments or data would strengthen the case for/against this target?

Reply ONLY valid JSON:
{{"mechanism":"2-4 sentences","therapeutic_relevance":"2-4 sentences","key_unknowns":"2-4 sentences","research_gaps":"2-4 sentences"}}"""


def build_feasibility_prompt(gene: str, description: str, location: str) -> str:
    return f"""Assess {gene} ({description}) as a potential CAR-T target.

KNOWN FACT — {gene} subcellular location: {location}

Check these 4 criteria:
1. Surface expression — Is the protein expressed on the cell surface? Intracellular proteins CANNOT be targeted by CAR-T.
2. Tumor specificity — Is expression restricted to tumor cells or a dispensable lineage (e.g., B cells)? Or is it broadly expressed on essential tissues?
3. Known toxicity — Are there reports of severe on-target/off-tumor toxicity (cardiac, pulmonary, neurological)?
4. Antigen escape — Is there evidence the tumor downregulates or loses this antigen?

VERDICT RULES:
- NO-GO: protein is intracellular, OR expressed on essential cells (all T cells, stem cells) with no workaround
- CAUTION: protein is surface-expressed but has significant safety concerns (broad normal tissue expression, known severe toxicity)
- GO: protein is surface-expressed, has restricted/dispensable expression, manageable toxicity profile

Reply ONLY valid JSON:
{{"verdict":"GO or CAUTION or NO-GO","confidence":0.0,"surface_expression":{{"present":true,"detail":"one sentence"}},"tumor_specificity":{{"adequate":true,"detail":"one sentence"}},"known_toxicity":{{"severe":false,"detail":"one sentence"}},"antigen_escape":{{"risk":"low or medium or high","detail":"one sentence"}},"recommendation":"one sentence overall"}}"""
