"""Scriptwriter agent.

Turns a trend topic + character bible into a short-form video script with a shot list.
Phase 1: 3 still-image shots (carousels). Phase 2 will extend the same shape to motion clips.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import anthropic
from pydantic import BaseModel, Field

from agents.trend_researcher import TrendResult

MODEL = "claude-sonnet-4-6"
BIBLE_PATH = Path(__file__).parent.parent / "character" / "bible.md"

SCRIPT_INSTRUCTIONS = """You are the Scriptwriter agent for an autonomous Instagram persona.

Your job: turn today's trend topic into a 30-45 second monologue in the persona's voice, then break it into 3 visual shots for a still-image carousel.

You will receive:
- The Character Bible (her identity, voice, niches, banned phrases).
- Today's trend JSON: {niche, topic, hook}.

You must return ONLY valid JSON matching this exact schema (no prose, no markdown fences):

{
  "voiceover_text": "<the full 30-45s monologue as one string, ~80-120 words>",
  "caption": "<2-4 short lines for the Instagram caption, with 5-8 lowercase hashtags at the end>",
  "shots": [
    {
      "shot_id": 1,
      "duration_s": 12,
      "visual_brief": "<concrete description of what's in frame: setting, her posture, expression, framing>",
      "location": "home_office" | "living_room" | "gym",
      "pose_hint": "<short pose name from the pose library, e.g. 'sitting-at-desk-looking-at-camera', 'standing-presenting-medium', 'gym-mid-set'>",
      "camera": "<e.g. 'medium close-up, eye level', 'wide shot, slightly low angle'>",
      "mood": "<one or two adjectives, e.g. 'calm focused', 'wry dry'>"
    },
    { ... shot 2 ... },
    { ... shot 3 ... }
  ]
}

Rules:
- Follow the Character Bible's voice rules exactly. Never use banned phrases.
- Niche must match the trend's niche (fitness / tech / crossover).
- voiceover_text reads aloud in 30-45 seconds — keep it tight, no filler.
- Shots progress: hook -> meat -> payoff. Don't repeat the same framing across shots.
- pose_hint must be a short kebab-case string the Prompt Engineer can match against a pose library.
- location matches the bible's vocabulary: home_office, living_room, or gym only.
- No emojis in voiceover_text. Caption may have none either — see bible.
- Hashtags lowercase, niche-relevant, no #love #instagood spam."""


class Shot(BaseModel):
    shot_id: int
    duration_s: int
    visual_brief: str
    location: str
    pose_hint: str
    camera: str
    mood: str


class ScriptResult(BaseModel):
    voiceover_text: str
    caption: str
    shots: list[Shot] = Field(min_length=3, max_length=3)


def _bible() -> str:
    return BIBLE_PATH.read_text(encoding="utf-8")


def run(trend: TrendResult) -> ScriptResult:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise RuntimeError("ANTHROPIC_API_KEY not set in environment")

    client = anthropic.Anthropic()

    user_payload = json.dumps(
        {
            "niche": trend.niche,
            "topic": trend.chosen.topic,
            "hook": trend.chosen.hook,
        },
        indent=2,
    )

    response = client.messages.create(
        model=MODEL,
        max_tokens=2000,
        system=f"{SCRIPT_INSTRUCTIONS}\n\n---\n\nCHARACTER BIBLE:\n\n{_bible()}",
        messages=[
            {
                "role": "user",
                "content": f"Today's trend:\n```json\n{user_payload}\n```\n\nReturn the JSON now.",
            }
        ],
    )

    text = next((b.text for b in response.content if b.type == "text"), "")
    text = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    parsed = json.loads(text)
    return ScriptResult(**parsed)
