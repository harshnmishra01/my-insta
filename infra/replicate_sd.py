"""Replicate SDXL wrapper. Phase 1 only — replaced by self-hosted ComfyUI in Phase 2."""

from __future__ import annotations

import os
from pathlib import Path

import replicate
import requests

SDXL_MODEL = "stability-ai/sdxl:7762fd07cf82c948538e41f63f77d685e02b063e37e496e96eefd46c929f9bdc"


def generate_image(
    prompt: str,
    negative_prompt: str,
    out_path: Path,
    seed: int | None = None,
    width: int = 832,
    height: int = 1216,
) -> Path:
    """Generate one 9:16 image via Replicate SDXL and save it.

    Returns the output path. Raises if the API call fails or no image comes back.
    """
    if not os.environ.get("REPLICATE_API_TOKEN"):
        raise RuntimeError("REPLICATE_API_TOKEN not set in environment")

    inputs = {
        "prompt": prompt,
        "negative_prompt": negative_prompt,
        "width": width,
        "height": height,
        "num_outputs": 1,
        "scheduler": "K_EULER",
        "num_inference_steps": 40,
        "guidance_scale": 7.5,
        "refine": "expert_ensemble_refiner",
        "high_noise_frac": 0.8,
    }
    if seed is not None:
        inputs["seed"] = seed

    output = replicate.run(SDXL_MODEL, input=inputs)
    urls = list(output) if not isinstance(output, list) else output
    if not urls:
        raise RuntimeError(f"Replicate returned no images for prompt: {prompt[:80]}")

    resp = requests.get(urls[0], timeout=60)
    resp.raise_for_status()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(resp.content)
    return out_path
