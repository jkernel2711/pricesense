"""Client for the optional hosted language model."""
import importlib.util
import os
from typing import Any, Dict

from . import config


def available() -> bool:
    return bool(
        os.getenv("LLM_API_KEY")
        and config.MODEL
        and importlib.util.find_spec("anthropic") is not None
    )


def request(prompt: str, system: str, schema: Dict[str, Any]) -> Any:
    api_key = os.getenv("LLM_API_KEY")
    if not api_key or not config.MODEL:
        raise RuntimeError("Set LLM_API_KEY and LLM_MODEL to use language-model sentiment")
    import anthropic

    client = anthropic.Anthropic(api_key=api_key)
    return client.beta.messages.create(
        model=config.MODEL,
        max_tokens=16000,
        system=system,
        messages=[{"role": "user", "content": prompt}],
        output_config={
            "effort": config.EFFORT,
            "format": {"type": "json_schema", "schema": schema},
        },
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
