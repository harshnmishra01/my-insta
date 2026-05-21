# my-insta

Autonomous multi-agent pipeline for an AI Instagram influencer.

Full blueprint: [we-are-in-a-atomic-harp.md](/Users/harsh/.claude/plans/we-are-in-a-atomic-harp.md)

## Phase 1: Local agent loop (this scaffold)

Produces a daily 3-image carousel + caption, written to `out/{date}/`. No AWS, no auto-publish.

### Setup

```
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e .
cp .env.example .env  # fill in ANTHROPIC_API_KEY, PERPLEXITY_API_KEY, REPLICATE_API_TOKEN
```

### Run

```
python -m runner.local_dryrun --date 2026-05-21
```

Outputs:
- `out/2026-05-21/01_trend.json` — chosen topic + hook
- `out/2026-05-21/02_script.json` — voiceover + shot list
- `out/2026-05-21/03_prompts.json` — SDXL prompts per shot
- `out/2026-05-21/image_{1,2,3}.png` — generated keyframes
- `out/2026-05-21/caption.txt` — Instagram caption

### Project layout

```
agents/         # one file per specialized agent
character/      # bible.md + voice_profile.json (the persona spec)
graph/          # LangGraph state machine wiring
infra/          # external service wrappers (Replicate now; AWS in Phase 2)
runner/         # entry points
out/            # generated assets per run (gitignored)
```

## Phase 2 & 3

See the blueprint for AWS migration (g6.xlarge Spot, ComfyUI, LoRA training, LatentSync) and Instagram Graph API auto-publishing.
