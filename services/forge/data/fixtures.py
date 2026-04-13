"""Fixture/fallback scores for when MLX model is unavailable."""

import json
import logging
from pathlib import Path

from config import FIXTURE_SCORES_PATH

logger = logging.getLogger("forge")

FALLBACK_SCORES = {
    "safety": {"score": 0.70, "reasoning": "No AI model available — using default estimate."},
    "efficacy": {"score": 0.70, "reasoning": "No AI model available — using default estimate."},
    "stability": {"score": 0.70, "reasoning": "No AI model available — using default estimate."},
    "logic_gate": {"score": 0.70, "reasoning": "No AI model available — using default estimate."},
}


def load_fixture_scores() -> dict:
    """Load precomputed scores from fixture file."""
    try:
        if FIXTURE_SCORES_PATH.exists():
            with open(FIXTURE_SCORES_PATH) as f:
                return json.load(f)
    except Exception as e:
        logger.warning(f"Failed to load fixture scores: {e}")
    return {}
