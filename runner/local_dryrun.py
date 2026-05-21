"""Run the Phase 1 pipeline end-to-end on the local laptop.

Usage:
    python -m runner.local_dryrun                 # today
    python -m runner.local_dryrun --date 2026-05-21
    python -m runner.local_dryrun --skip-images   # agents only, no Replicate calls
"""

from __future__ import annotations

import argparse
from datetime import date as date_type
from pathlib import Path

from dotenv import load_dotenv

from graph.pipeline import build_graph

REPO_ROOT = Path(__file__).parent.parent


def main() -> None:
    load_dotenv(REPO_ROOT / ".env")

    parser = argparse.ArgumentParser()
    parser.add_argument("--date", default=date_type.today().isoformat(), help="ISO date YYYY-MM-DD")
    parser.add_argument(
        "--skip-images",
        action="store_true",
        help="Stop after the prompt engineer node (no Replicate calls).",
    )
    args = parser.parse_args()

    out_dir = REPO_ROOT / "out" / args.date
    out_dir.mkdir(parents=True, exist_ok=True)

    initial_state = {"run_date": args.date, "out_dir": out_dir}

    print(f"[dryrun] date={args.date} out_dir={out_dir}")

    graph = build_graph()

    if args.skip_images:
        # Run the first three nodes by invoking the graph with an interrupt.
        # Simpler: just call them directly to avoid LangGraph interrupt config.
        from graph.pipeline import prompt_node, script_node, trend_node

        state = dict(initial_state)
        state.update(trend_node(state))
        print(f"[dryrun] trend: niche={state['trend'].niche} topic={state['trend'].chosen.topic!r}")
        state.update(script_node(state))
        print(f"[dryrun] script: {len(state['script'].shots)} shots, caption written")
        state.update(prompt_node(state))
        print(f"[dryrun] prompts: {len(state['prompts'].shots)} shots ready")
        print(f"[dryrun] done (images skipped). Outputs in {out_dir}")
        return

    final_state = graph.invoke(initial_state)
    print(f"[dryrun] trend: niche={final_state['trend'].niche}")
    print(f"[dryrun] images: {len(final_state['image_paths'])} files")
    for p in final_state["image_paths"]:
        print(f"  - {p}")
    print(f"[dryrun] done. Outputs in {out_dir}")


if __name__ == "__main__":
    main()
