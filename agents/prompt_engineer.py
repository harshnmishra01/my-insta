"""Prompt Engineer agent.

Converts the Scriptwriter's shot list into concrete SDXL prompts.
Phase 1: text-to-image prompts only (no ControlNet). Phase 2 adds:
  - LoRA trigger token injection
  - ControlNet OpenPose + Depth references from assets/poses/
  - Seed pinning per shot for reproducibility
"""

from __future__ import annotations

import hashlib
from typing import Literal

from pydantic import BaseModel

from agents.scriptwriter import ScriptResult, Shot

# Phase 1 placeholder. Replaced with the actual LoRA trigger token after training.
LORA_TRIGGER_TOKEN = "ohwx_woman"

# Negative prompt is shared across shots. Suppresses common AI tells + off-style elements.
NEGATIVE_PROMPT = (
    "(deformed, distorted, disfigured:1.3), poorly drawn, bad anatomy, wrong anatomy, "
    "extra limb, missing limb, floating limbs, disconnected limbs, mutation, mutated, "
    "ugly, disgusting, blurry, amputation, "
    "low quality, lowres, text, watermark, signature, logo, "
    "cartoon, anime, 3d render, painting, illustration, "
    "heavy makeup, glossy lipstick, long acrylic nails, instagram filter, "
    "loud colors, neon, fluorescent lighting, flat overhead lighting"
)

LOCATION_PROMPTS: dict[str, str] = {
    "home_office": (
        "sleek minimalist home office, floor-to-ceiling window, soft natural daylight, "
        "light oak desk, matte black mechanical keyboard, ultrawide monitor, "
        "cream walls, light wood floors, large bird of paradise plant in background, "
        "warm neutral color palette, luxurious interior design"
    ),
    "living_room": (
        "upscale minimalist living room, bouclé cream sofa, low travertine coffee table, "
        "large abstract minimalist wall art, warm 2700K floor lamp, "
        "cream walls, light oak floors, warm neutral color palette, "
        "luxurious interior design, soft natural side light"
    ),
    "gym": (
        "boutique strength gym, black rubber flooring, dark walls, warm edison bulb lighting, "
        "squat rack and dumbbells visible, no cardio machines, "
        "moody warm lighting, premium gym aesthetic"
    ),
}

# Camera framing hints map to a short SDXL phrase.
CAMERA_PHRASES: dict[str, str] = {
    "medium close-up, eye level": "medium close-up shot, eye level, shallow depth of field",
    "wide shot, slightly low angle": "wide shot, slight low angle, full body visible",
    "medium shot, eye level": "medium shot, eye level, shallow depth of field",
    "close-up, eye level": "close-up portrait, eye level, very shallow depth of field",
}

DEFAULT_CAMERA = "medium shot, eye level, shallow depth of field"


class PromptedShot(BaseModel):
    shot_id: int
    sd_prompt: str
    neg_prompt: str
    seed: int
    lora_trigger: str
    lora_strength: float
    width: int
    height: int
    location: str
    pose_hint: str  # Phase 2 will map this to a ControlNet pose image
    aspect: Literal["9:16"]


class PromptPlan(BaseModel):
    shots: list[PromptedShot]


def _seed_for(shot: Shot, run_date: str) -> int:
    """Deterministic seed per (date, shot_id) so reruns are reproducible."""
    h = hashlib.sha256(f"{run_date}:{shot.shot_id}".encode()).digest()
    return int.from_bytes(h[:4], "big")


def _camera_phrase(camera: str) -> str:
    return CAMERA_PHRASES.get(camera.strip().lower(), DEFAULT_CAMERA)


def _build_prompt(shot: Shot) -> str:
    location_text = LOCATION_PROMPTS.get(shot.location, LOCATION_PROMPTS["home_office"])
    camera_text = _camera_phrase(shot.camera)
    return (
        f"photo of {LORA_TRIGGER_TOKEN}, a beautiful curvy woman in her late 20s, "
        f"long dark brown wavy hair, hazel eyes, natural minimal makeup, "
        f"{shot.visual_brief}, "
        f"{location_text}, "
        f"{camera_text}, "
        f"{shot.mood} mood, "
        f"shot on a Sony A7IV, 50mm f/1.8, natural film grain, "
        f"editorial photography, ultra realistic, sharp focus on face, 8k"
    )


def run(script: ScriptResult, run_date: str) -> PromptPlan:
    shots = [
        PromptedShot(
            shot_id=shot.shot_id,
            sd_prompt=_build_prompt(shot),
            neg_prompt=NEGATIVE_PROMPT,
            seed=_seed_for(shot, run_date),
            lora_trigger=LORA_TRIGGER_TOKEN,
            lora_strength=0.85,  # Phase 2 applies this when LoRA is loaded
            width=832,
            height=1216,  # 9:16 at SDXL's native bucket
            location=shot.location,
            pose_hint=shot.pose_hint,
            aspect="9:16",
        )
        for shot in script.shots
    ]
    return PromptPlan(shots=shots)
