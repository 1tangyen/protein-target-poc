"""Response parsers for all 5 AI functions. Validate and normalize LLM output."""

from llm.engine import extract_json


def parse_score_response(text: str) -> dict | None:
    """Extract and validate JSON scores from LLM response."""
    data = extract_json(text)
    if not data:
        return None

    required_dims = ["safety", "efficacy", "stability", "logic_gate"]
    result = {}
    for dim in required_dims:
        if dim not in data:
            return None
        entry = data[dim]
        if not isinstance(entry, dict) or "score" not in entry:
            return None
        score = float(entry["score"])
        reasoning = str(entry.get("reasoning", "No reasoning provided."))
        result[dim] = {
            "score": max(0.0, min(1.0, round(score, 2))),
            "reasoning": reasoning,
        }

    return result


def parse_compare_response(text: str, gene_a: str, gene_b: str) -> dict | None:
    data = extract_json(text)
    if not data:
        return None
    required = ["safety", "efficacy", "stability", "logic_gate", "overall"]
    for key in required:
        if key not in data or not isinstance(data[key], dict):
            return None
        if "winner" not in data[key] or "reasoning" not in data[key]:
            return None
        # Normalize winner to exact gene name
        w = data[key]["winner"].upper().strip()
        if gene_a in w:
            data[key]["winner"] = gene_a
        elif gene_b in w:
            data[key]["winner"] = gene_b
        else:
            data[key]["winner"] = "unclear"
    return data


def parse_summary_response(text: str) -> dict | None:
    data = extract_json(text)
    if not data:
        return None
    required = ["expression", "clinical_status", "toxicity", "outlook"]
    for key in required:
        if key not in data or not isinstance(data[key], str):
            return None
    if "key_trials" not in data:
        data["key_trials"] = []
    if not isinstance(data["key_trials"], list):
        data["key_trials"] = []
    return data


def parse_rank_response(text: str) -> dict | None:
    data = extract_json(text)
    if not data:
        return None
    if "summary" not in data or not isinstance(data["summary"], str):
        return None
    if "top_3" not in data or not isinstance(data["top_3"], list):
        return None
    for entry in data["top_3"]:
        if not isinstance(entry, dict):
            return None
        if "gene" not in entry or "advantage" not in entry:
            return None
    return data


def parse_dossier_response(text: str) -> dict | None:
    """Extract and validate dossier JSON from LLM response."""
    data = extract_json(text)
    if not data:
        return None
    required = ["mechanism", "therapeutic_relevance", "key_unknowns", "research_gaps"]
    for key in required:
        if key not in data or not isinstance(data[key], str):
            return None
    return data


def parse_feasibility_response(text: str) -> dict | None:
    data = extract_json(text)
    if not data:
        return None
    # Validate verdict
    verdict = str(data.get("verdict", "")).upper().strip()
    if verdict not in ("GO", "CAUTION", "NO-GO"):
        return None
    data["verdict"] = verdict
    # Validate confidence
    try:
        conf = float(data.get("confidence", 0))
        data["confidence"] = max(0.0, min(1.0, round(conf, 2)))
    except (ValueError, TypeError):
        data["confidence"] = 0.5
    # Validate sub-fields exist
    for key in ["surface_expression", "tumor_specificity", "known_toxicity", "antigen_escape"]:
        if key not in data or not isinstance(data[key], dict) or "detail" not in data[key]:
            return None
    if "recommendation" not in data:
        return None
    return data
