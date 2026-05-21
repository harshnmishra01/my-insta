"""LangGraph pipeline wiring for Phase 1.

Nodes: trend_researcher -> scriptwriter -> prompt_engineer -> image_generator
Each node persists its output to out/{date}/ so failed runs can be inspected and resumed.

Phase 2 will add: av_producer (lip-sync, animation, stitching), publisher.
"""

from __future__ import annotations

import json
from datetime import date as date_type
from pathlib import Path
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph

from agents import prompt_engineer, scriptwriter, trend_researcher
from agents.prompt_engineer import PromptPlan
from agents.scriptwriter import ScriptResult
from agents.trend_researcher import TrendResult
from infra import replicate_sd


class PipelineState(TypedDict, total=False):
    run_date: str
    out_dir: Annotated[Path, "absolute path to runs/{date}/"]
    trend: TrendResult
    script: ScriptResult
    prompts: PromptPlan
    image_paths: list[Path]


def _write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if hasattr(payload, "model_dump"):
        data = payload.model_dump()
    else:
        data = payload
    path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")


def trend_node(state: PipelineState) -> PipelineState:
    today = date_type.fromisoformat(state["run_date"])
    trend = trend_researcher.run(today)
    _write_json(state["out_dir"] / "01_trend.json", trend)
    return {"trend": trend}


def script_node(state: PipelineState) -> PipelineState:
    script = scriptwriter.run(state["trend"])
    _write_json(state["out_dir"] / "02_script.json", script)
    (state["out_dir"] / "caption.txt").write_text(script.caption, encoding="utf-8")
    return {"script": script}


def prompt_node(state: PipelineState) -> PipelineState:
    plan = prompt_engineer.run(state["script"], state["run_date"])
    _write_json(state["out_dir"] / "03_prompts.json", plan)
    return {"prompts": plan}


def image_node(state: PipelineState) -> PipelineState:
    image_paths: list[Path] = []
    for shot in state["prompts"].shots:
        out_path = state["out_dir"] / f"image_{shot.shot_id}.png"
        replicate_sd.generate_image(
            prompt=shot.sd_prompt,
            negative_prompt=shot.neg_prompt,
            out_path=out_path,
            seed=shot.seed,
            width=shot.width,
            height=shot.height,
        )
        image_paths.append(out_path)
    return {"image_paths": image_paths}


def build_graph():
    graph = StateGraph(PipelineState)
    graph.add_node("trend", trend_node)
    graph.add_node("script", script_node)
    graph.add_node("prompts", prompt_node)
    graph.add_node("images", image_node)

    graph.add_edge(START, "trend")
    graph.add_edge("trend", "script")
    graph.add_edge("script", "prompts")
    graph.add_edge("prompts", "images")
    graph.add_edge("images", END)

    return graph.compile()
