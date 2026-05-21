"""Trend Researcher agent.

Picks today's niche (weighted random) and surfaces 3 candidate topics with hooks.
Phase 1: Perplexity API for trend research. Falls back to a curated topic pool if no key.
"""

from __future__ import annotations

import json
import os
import random
from datetime import date
from typing import Literal

import requests
from pydantic import BaseModel, Field

Niche = Literal["fitness", "tech", "crossover"]

NICHE_WEIGHTS: dict[Niche, float] = {"fitness": 0.70, "tech": 0.25, "crossover": 0.05}

PERPLEXITY_URL = "https://api.perplexity.ai/chat/completions"

NICHE_QUERIES: dict[Niche, str] = {
    "fitness": (
        "What are 3 specific, currently-discussed topics in the strength training / "
        "Push-Pull-Legs lifting community this week? Focus on exercise selection, "
        "recovery, or programming nuance. Skip generic fitness advice and supplement drama."
    ),
    "tech": (
        "What are 3 specific, currently-discussed topics among Python backend engineers "
        "this week? Focus on Django, FastAPI, or PostgreSQL — performance, patterns, gotchas. "
        "Skip AI/ML hype and frontend topics."
    ),
    "crossover": (
        "What are 3 topics that connect software engineering discipline with strength "
        "training discipline (consistency, logging, progressive overload, deloads, etc.)?"
    ),
}

# Fallback pool when no Perplexity key is configured. Keep these evergreen.
FALLBACK_TOPICS: dict[Niche, list[dict]] = {
    "fitness": [
        {"topic": "Why most people botch their first PPL split", "hook": "If your push day takes 90 minutes, you're doing it wrong."},
        {"topic": "Managing DOMS on a 6-day PPL", "hook": "Soreness isn't a badge. It's a scheduling problem."},
        {"topic": "The one accessory most PPL programs skip", "hook": "Three sets of these and your bench goes up. Nobody runs them."},
    ],
    "tech": [
        {"topic": "Django ORM n+1 queries you don't see until prod", "hook": "Your dashboard works fine on 10 rows. Watch what happens at 10,000."},
        {"topic": "FastAPI dependency injection patterns", "hook": "If your routes are 40 lines each, you skipped Depends()."},
        {"topic": "Postgres index decisions for sorted listings", "hook": "Adding an index made my query slower. Here's why."},
    ],
    "crossover": [
        {"topic": "Why deload weeks belong in your sprint calendar", "hook": "Engineers don't burn out from work. They burn out from never deloading."},
        {"topic": "Logging your lifts vs logging your prod metrics", "hook": "Same skill. Same payoff."},
        {"topic": "Progressive overload, but for code review", "hook": "If every PR is the same difficulty, you're not growing."},
    ],
}


class TrendCandidate(BaseModel):
    topic: str
    hook: str
    references: list[str] = Field(default_factory=list)


class TrendResult(BaseModel):
    date: str
    niche: Niche
    chosen: TrendCandidate
    alternates: list[TrendCandidate]


def _pick_niche(rng: random.Random) -> Niche:
    niches = list(NICHE_WEIGHTS.keys())
    weights = [NICHE_WEIGHTS[n] for n in niches]
    return rng.choices(niches, weights=weights, k=1)[0]


def _query_perplexity(niche: Niche) -> list[TrendCandidate] | None:
    api_key = os.environ.get("PERPLEXITY_API_KEY")
    if not api_key:
        return None

    prompt = NICHE_QUERIES[niche] + (
        ' Reply ONLY as JSON: {"candidates":[{"topic":"...","hook":"...","references":["url",...]},...]}. '
        "Three candidates exactly. Hooks under 15 words."
    )
    resp = requests.post(
        PERPLEXITY_URL,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": "sonar",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.4,
        },
        timeout=30,
    )
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"]
    # Strip code fences if Perplexity wrapped the JSON
    content = content.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    parsed = json.loads(content)
    return [TrendCandidate(**c) for c in parsed["candidates"]]


def run(today: date, seed: int | None = None) -> TrendResult:
    rng = random.Random(seed if seed is not None else today.toordinal())
    niche = _pick_niche(rng)

    candidates = _query_perplexity(niche)
    if candidates is None:
        candidates = [TrendCandidate(**c) for c in FALLBACK_TOPICS[niche]]

    chosen = rng.choice(candidates)
    alternates = [c for c in candidates if c is not chosen]
    return TrendResult(date=today.isoformat(), niche=niche, chosen=chosen, alternates=alternates)
