"""MLX model loading, inference, and JSON extraction utilities."""

import asyncio
import json
import logging
import re

from config import MLX_MODEL_ID, MLX_MAX_TOKENS, MLX_SCORE_TIMEOUT

logger = logging.getLogger("forge")

# Global state — lazy-loaded on first inference call
_mlx_model = None
_mlx_tokenizer = None
_mlx_available = None  # None = not checked yet, True/False after first attempt
_mlx_lock = asyncio.Lock()  # Serialize all MLX inference — Metal GPU is not thread-safe


def get_mlx_available():
    """Check MLX availability status (for /health endpoint)."""
    return _mlx_available


def _load_mlx_model():
    """Lazy-load MLX model. Returns (model, tokenizer) or (None, None) on failure."""
    global _mlx_model, _mlx_tokenizer, _mlx_available
    if _mlx_available is False:
        return None, None
    if _mlx_model is not None:
        return _mlx_model, _mlx_tokenizer
    try:
        from mlx_lm import load, generate
        logger.info(f"Loading MLX model: {MLX_MODEL_ID} (first call, may download ~4.5GB)...")
        _mlx_model, _mlx_tokenizer = load(MLX_MODEL_ID)
        _mlx_available = True
        logger.info("MLX model loaded successfully.")
        return _mlx_model, _mlx_tokenizer
    except ImportError:
        logger.warning("mlx-lm not installed. AI scoring will use fixture fallback.")
        _mlx_available = False
        return None, None
    except Exception as e:
        logger.warning(f"MLX model load failed: {e}. AI scoring will use fixture fallback.")
        _mlx_available = False
        return None, None


async def run_llm(system_msg: str, user_prompt: str, label: str) -> str | None:
    """Run MLX inference with standard chat template. Returns raw text or None.
    Serialized via _mlx_lock — Metal GPU crashes on concurrent inference.
    """
    async with _mlx_lock:
        model, tokenizer = _load_mlx_model()
        if model is None:
            return None

        messages = [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": user_prompt},
        ]
        prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)

        try:
            from mlx_lm import generate

            def _run_inference():
                return generate(
                    model, tokenizer, prompt=prompt,
                    max_tokens=MLX_MAX_TOKENS,
                    verbose=False,
                )

            loop = asyncio.get_event_loop()
            raw_output = await asyncio.wait_for(
                loop.run_in_executor(None, _run_inference),
                timeout=MLX_SCORE_TIMEOUT,
            )
            logger.info(f"MLX output for {label}: {raw_output[:200]}...")
            return raw_output

        except asyncio.TimeoutError:
            logger.warning(f"MLX timed out for {label} ({MLX_SCORE_TIMEOUT}s)")
            return None
        except Exception as e:
            logger.error(f"MLX error for {label}: {e}")
            return None


def extract_json(text: str) -> dict | None:
    """Extract JSON object from LLM response. Handles markdown fences."""
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1:
        return None
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None
