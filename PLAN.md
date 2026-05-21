# my-insta — Complete Plan (Phased)

Full blueprint for the autonomous AI Instagram influencer pipeline. This document is the source of truth for build order and acceptance criteria across all three phases.

---

## Context

Build a fully automated, faceless Instagram account for a hyper-realistic AI female influencer. The persona has a strict character bible (consistent face/body, luxury minimalist interiors, dual niche: PPL fitness + Python backend engineering). The system must produce one Reels-format video per day with zero manual intervention, using agentic workflows for ideation → script → assets → lip-sync → publish.

### Hard constraints

- **No local GPU.** M1 MacBook Air. All GPU work runs on AWS, billed only while active.
- **Phased rollout.** Phase 1 = agents + image carousels. Phase 2 = video + lip-sync. Phase 3 = full Reels auto-publish.
- **Cost target: under $5/day all-in.** Realistic projection ≈ $0.39/day (AWS + ElevenLabs).
- **Character consistency is non-negotiable.** LoRA + ControlNet stack — not raw text-to-image.

---

## Phase 0 — Repo Bootstrap (done)

Already in place at the repo root:

- `pyproject.toml`, `.env.example`, `.gitignore`, `README.md`
- `character/bible.md` — full persona spec
- `character/voice_profile.json` — locked ElevenLabs voice config
- `.claude/settings.local.json` — minimal Claude Code permissions

---

## Phase 1 — Local Agent Loop (Weeks 1–2)

**Goal:** A daily cron produces a 3-image Instagram carousel + caption, manually reviewed and posted. No AWS, no auto-publish. Prove the agent loop holds together for 7 consecutive days.

### Stack (Phase 1 only)

| Layer | Tool | Notes |
|---|---|---|
| Orchestration | **LangGraph** | State-machine graph; nodes are idempotent and persist to `out/{date}/` |
| LLM | **Claude Sonnet 4.6** via Anthropic SDK | Long system prompt holds the character bible |
| Trend research | **Perplexity API** with fallback topic pool | Pool covers offline / no-key dev |
| Image generation | **Replicate hosted SDXL** | Cheap pay-per-call, ~$0.003/image; no AWS needed yet |
| Output | Local filesystem `out/{date}/` | Manual upload to Instagram |

### Files (all built)

- `pyproject.toml`
- `.env.example` — API keys placeholders
- `agents/trend_researcher.py` — niche picker + Perplexity client + fallback pool
- `agents/scriptwriter.py` — Claude Sonnet 4.6, bible-in-system-prompt, returns shot list JSON
- `agents/prompt_engineer.py` — SDXL prompt builder, deterministic per-shot seeds, LoRA trigger placeholder
- `infra/replicate_sd.py` — Replicate SDXL wrapper
- `graph/pipeline.py` — LangGraph: `trend → script → prompts → images`
- `runner/local_dryrun.py` — entry point (`python -m runner.local_dryrun`)

### Agent contracts

**Trend Researcher** → `01_trend.json`
- In: today's date, niche rotation flag (fitness 70% / tech 25% / crossover 5%)
- Out: `{niche, chosen: {topic, hook}, alternates: [...]}`

**Scriptwriter** → `02_script.json` + `caption.txt`
- In: trend JSON + character bible
- Out: `{voiceover_text, caption, shots: [{shot_id, duration_s, visual_brief, location, pose_hint, camera, mood}]}`
- Quality gate: regenerate if voiceover contains banned phrases ("as an AI", brand names, etc.)

**Prompt Engineer** → `03_prompts.json`
- In: shot list
- Out: `{shots: [{sd_prompt, neg_prompt, seed, lora_trigger, width, height, location, pose_hint}]}`

**Image Generator** → `image_{1,2,3}.png`
- In: prompt plan
- Out: 3 PNG keyframes at 832×1216 (9:16 SDXL bucket)

### Verification

```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -e .
cp .env.example .env  # fill ANTHROPIC_API_KEY, REPLICATE_API_TOKEN
python -m runner.local_dryrun --skip-images   # agents only, no $
python -m runner.local_dryrun                  # full run, ~$0.10 in Replicate calls
```

Acceptance:
- `out/{date}/` contains all 7 artifacts (`01_trend.json`, `02_script.json`, `03_prompts.json`, `caption.txt`, `image_{1,2,3}.png`)
- 7 consecutive days of manual review show the persona's voice is recognizable across days
- Niche distribution roughly matches 70/25/5 over 14+ days

### Cost (Phase 1)

| Item | Per day | Per month |
|---|---|---|
| Anthropic (Sonnet 4.6, ~3KB system + ~500B user) | ~$0.05 | ~$1.50 |
| Perplexity | ~$0.05 | ~$1.50 |
| Replicate SDXL (3 images × ~$0.003) | ~$0.01 | ~$0.30 |
| **Total** | **~$0.11** | **~$3.30** |

---

## Phase 2 — Character Consistency + Video (Weeks 3–4)

**Goal:** Cron triggers an AWS pipeline that produces a 15–60s Reels-format MP4 with consistent character, lip-synced voiceover, and captions. Video lands in S3. **Still manually published.**

### Stack additions

| Layer | Tool | Why |
|---|---|---|
| Compute (inference) | **EC2 g6.xlarge Spot** (L4, 24GB) | $0.24–0.32/hr Spot; 24GB fits SDXL+ControlNet+LoRA+lip-sync |
| Compute (training) | **EC2 g6.2xlarge Spot** | 2-hr LoRA train ≈ $0.60–0.80; checkpoint to S3 every 200 steps for Spot resilience |
| Image inference | **ComfyUI** headless | Reproducible JSON workflows |
| Character LoRA | **SDXL LoRA** via kohya_ss | 25–40 curated images, network dim 32, ~1500 steps |
| Pose/composition | **ControlNet OpenPose + Depth** | Locks skeleton + room framing |
| Video motion | **AnimateDiff** + motion LoRA, or **SVD** | Animate keyframes; preserves character |
| Voice | **ElevenLabs** Turbo v2.5 | Locked Voice ID; stability=0.45, similarity=0.85 |
| Lip-sync | **LatentSync** (primary), **Wav2Lip-HD** (fallback) | LatentSync handles head turns better |
| Frame smoothing | **RIFE** | Pass animated clip through this before lip-sync if AnimateDiff flickers |
| Video stitching | **FFmpeg** | Concat, audio mux, 1080×1920 crop, ASS captions |
| Cron | **EventBridge Scheduler** → **Step Functions** → Lambda → `RunInstances` | Survives Spot interruptions via SM retries |
| Storage | **S3** + custom AMI with weights pre-baked | EFS rejected ($9/mo just to park 30GB); AMI snapshot = $2.50/mo |
| State | **DynamoDB on-demand** | One write/day; free-tier |
| Secrets | **SSM Parameter Store** SecureString | ElevenLabs key, IG tokens |
| Observability | **CloudWatch Logs** (7-day) + Slack webhook on failure | Cheap |

### Files to build (in order)

1. `character/lora_training/dataset_builder.py` — produces ~30 training images via Replicate SDXL + ControlNet, with manual curation gates between batches. Outputs to `character/lora_training/dataset/`.
2. **One-shot manual LoRA training:**
   - Rent g6.2xlarge Spot via console
   - Upload dataset
   - Run kohya_ss (SDXL LoRA, dim 32, alpha 16, lr 1e-4, ~1500 steps)
   - Copy weights to S3
   - Validate: DeepFace similarity > 0.6 across 20 test generations
3. `infra/ami/packer.pkr.hcl` — Packer template:
   - Ubuntu 22.04, NVIDIA driver, CUDA 12.x
   - ComfyUI + custom nodes
   - SDXL base, ControlNet OpenPose + Depth checkpoints, the trained LoRA
   - LatentSync + Wav2Lip-HD
   - RIFE
   - FFmpeg
4. `assets/poses/` — 50 pose reference images, named by kebab-case (e.g. `sitting-at-desk-looking-at-camera.png`)
5. `agents/av_producer.py` — the heavy lifter:
   - ComfyUI HTTP calls (one keyframe per shot, SDXL + LoRA + ControlNet)
   - AnimateDiff / SVD on each keyframe
   - ElevenLabs TTS
   - LatentSync over the animated clip
   - FFmpeg concat + audio mux + caption burn
6. `pipeline/run_daily.py` — single EC2 entry script; reads run_id from instance user-data, runs the LangGraph pipeline (extended with av_producer node), uploads `final.mp4` to S3, calls instance shutdown.
7. `infra/main.tf` — Terraform: S3 bucket, DynamoDB table, IAM roles, EventBridge schedule, Step Functions state machine, Lambda for `RunInstances`.
8. `orchestration/step_function.asl.json` — state machine:
   ```
   schedule (09:00 UTC daily)
     → Lambda(launch g6.xlarge Spot with run_id + AMI)
     → wait + poll DynamoDB for completion
     → Lambda(terminate instance, write run summary)
     → on failure: Slack-alert + force-terminate
   ```

### Consistency Protocol (the differentiator)

**Layer A — Character LoRA (one-time, ~$0.80):**
1. Seed identity: SDXL with fixed seed + detailed appearance prompt → 6–8 anchor images, neutral lighting
2. Expand to 25–40 images via img2img + ControlNet across angles (front, ¾ left/right, profile, up/down), expressions (neutral, smiling, talking, focused), wardrobes (athleisure, smart casual), environments (home office, living room)
3. Hand-curate ruthlessly — the LoRA is only as consistent as its worst training image
4. Caption every image with BLIP-2 or manual review; unique trigger token `ohwx_woman` in every caption
5. Train on g6.2xlarge Spot with S3 checkpointing every 200 steps
6. Validate: DeepFace face cosine similarity > 0.6 across 20 diverse test generations

**Layer B — ControlNet (every inference):**
- 50 pose reference images in `assets/poses/`
- Prompt Engineer picks the closest pose match per shot
- OpenPose locks skeleton; Depth locks room composition
- This kills the "glitchy shifting AI" look — small face drift becomes invisible when posture and framing match across cuts

**Layer C — Lip-sync + temporal coherence (every inference):**
- Generate keyframe FIRST, animate from keyframe SECOND. Do not text-to-video — you lose the LoRA.
- AnimateDiff with motion LoRA (subtle camera drift only, no large body motion) or SVD at low motion bucket (~5–10)
- LatentSync at full quality on the animated clip — re-renders only the mouth region, rest of face stays identical
- If AnimateDiff flickers, pass through RIFE for frame interpolation + temporal smoothing before lip-sync

**Validation gate before upload:**
- Sample 3 random frames from `final.mp4`, run DeepFace similarity against canonical front portrait
- Avg similarity < 0.55 → fail the run, Slack-alert
- Better to skip a day than publish a glitchy clip

### Verification

- Trigger Step Function manually via console
- CloudWatch shows: "Spot launched → ComfyUI ready → keyframes done → audio done → lip-sync done → upload done → terminated" within 15 min
- Download `final.mp4` from S3, eyeball it, run DeepFace check
- Wait for next EventBridge firing → runs unattended

### Cost (Phase 2)

| Item | $/mo | Notes |
|---|---|---|
| g6.xlarge Spot, 15 min/day × 30 | $2.10 | 7.5 hr × $0.28 |
| EBS gp3 + AMI snapshot (50GB) | $4.00 | |
| S3 (5GB + ~10k requests) | $0.20 | |
| EventBridge + Step Functions + Lambda | $0.05 | Free tier |
| Data transfer out (~0.6GB) | $0.06 | |
| ElevenLabs Starter (30k chars) | $5.00 | |
| CloudWatch Logs | $0.30 | |
| **AWS subtotal** | **~$6.70** | |
| **All-in** | **~$11.70** | ~$0.39/day |

LoRA retrain: +$1 per event, occasional.

---

## Phase 3 — Full Auto-Publish (Week 5+)

**Goal:** Pipeline triggers, generates, validates, and posts to Instagram with zero human intervention. Only failure alerts reach the user.

### Stack additions

| Layer | Tool | Notes |
|---|---|---|
| Publishing (primary) | **Instagram Graph API** | Business/Creator account + Facebook Page link, 50 posts/day quota |
| Publishing (fallback) | **instagrapi** | Only if Graph API access denied; ban risk real |
| Quality validation | **DeepFace** similarity check in pipeline | Block publish on drift |
| Shadow mode account | Private test Instagram | 5-day burn-in before promoting to production |

### Files to build

1. **Instagram setup (manual, one-time):**
   - Create Instagram Business or Creator account
   - Link to a Facebook Page
   - Create a Meta Developer App
   - Generate long-lived access token (~60 days)
   - Store in SSM Parameter Store as SecureString
2. `agents/publisher.py` — Graph API two-step:
   - `POST /{ig-user-id}/media` with `media_type=REELS`, `video_url=<S3 signed URL>`, `caption=<from Scriptwriter>` → container ID
   - Poll `GET /{container-id}?fields=status_code` until `FINISHED` (30–90s typical)
   - `POST /{ig-user-id}/media_publish` with `creation_id=<container-id>`
   - Write `{run_id, ig_media_id, status, posted_at}` to DynamoDB
3. `agents/publisher_fallback_instagrapi.py` — only if Graph API access blocked
4. **Quality gate as graph node** — between AV Producer and Publisher:
   - 3 random frames from `final.mp4`
   - DeepFace similarity vs canonical portrait
   - Avg < 0.55 → fail the node, route to Slack-alert, skip publish
5. **Token refresh job** — Lambda on 50-day schedule to refresh the long-lived IG token before expiry
6. **Shadow mode** (5-day burn-in):
   - Flip IG user ID env var to the private test account
   - Run pipeline normally
   - Manually inspect each post for character consistency, audio sync, caption quality, hashtag relevance
7. **Promote to production:**
   - Flip IG user ID back
   - Watch first 3 auto-runs end-to-end
   - After that, only failure alerts reach you

### Verification

- Shadow mode: 5 posts to test account, all visually acceptable
- Production: first 3 posts hand-verified, no manual intervention required for the next 7
- DynamoDB run history shows status `posted` for >95% of runs (drift / Spot interruption failures should be <5%)

### Cost (Phase 3)

Same as Phase 2 — Graph API is free; the additional Lambda is free-tier.

---

## Ongoing — Monitoring & Maintenance

### Monthly
- Review DeepFace similarity trend in DynamoDB. If drifting down, retrain LoRA (~$1).
- Review caption engagement, refine bible if voice is landing flat.
- Refresh IG long-lived token before expiry (Lambda handles, but verify).

### Quarterly
- Re-render the canonical front portrait if you want to evolve her look subtly (hair length, wardrobe additions). Treat as a new bible version.
- Audit AWS Cost Explorer (tag: `project=ai-influencer`). Should stay <$15/mo. Set AWS Budgets alert at $20/mo.

### Failure modes & responses

| Failure | Detection | Response |
|---|---|---|
| Spot reclaimed mid-run | Step Functions timeout | SM restart; nodes resume from S3 keys |
| ElevenLabs rate limit | HTTP 429 | Exponential backoff in `av_producer` |
| DeepFace similarity < 0.55 | Quality gate node | Slack-alert, skip publish; investigate next day |
| Graph API token expired | HTTP 401 from `media_publish` | Lambda refresh failed → page on-call |
| AnimateDiff flicker | Visual review | Increase RIFE smoothing, lower SVD motion bucket |
| Instagram shadowban | Drop in reach | Pause for 7 days, vary posting time, review caption template |

---

## Decisions Log

- **LangGraph over CrewAI / AutoGen:** Linear deterministic pipeline with clear failure modes. CrewAI's role abstractions add ceremony without payoff here. AutoGen overkill for non-conversational flow.
- **Self-host SDXL+SVD+LatentSync over managed APIs (Kling/HeyGen):** Character consistency across days requires a custom LoRA — only viable self-hosted. Break-even is ~$0.80/video vs managed; self-host wins by 10×.
- **EFS rejected:** $9/mo to park 30GB of weights. Bake weights into AMI snapshot for $2.50/mo with zero cold-load.
- **g6.xlarge (L4) over g5.xlarge (A10G):** ~25% cheaper Spot, only ~30% slower for our workload. L4's FP8 helps SDXL/SVD throughput.
- **Sonnet 4.6 over Opus 4.7:** 3× cheaper input tokens; the scriptwriting task is well within Sonnet's capability ceiling.
- **No prompt caching on the bible (Phase 1):** Bible is ~750 tokens — below Sonnet 4.6's 2048-token cache minimum. Once-per-day cadence wouldn't recoup the cache-write premium even if it were eligible.

---

## File Manifest (when complete)

```
my-insta/
├── pyproject.toml
├── .env.example
├── .gitignore
├── README.md
├── PLAN.md                                  # this file
├── character/
│   ├── bible.md
│   ├── voice_profile.json
│   └── lora_training/
│       ├── dataset_builder.py               # Phase 2
│       └── dataset/                         # Phase 2, gitignored
├── agents/
│   ├── trend_researcher.py
│   ├── scriptwriter.py
│   ├── prompt_engineer.py
│   ├── av_producer.py                       # Phase 2
│   ├── publisher.py                         # Phase 3
│   └── publisher_fallback_instagrapi.py     # Phase 3, only if needed
├── graph/
│   └── pipeline.py
├── runner/
│   └── local_dryrun.py
├── infra/
│   ├── replicate_sd.py                      # Phase 1
│   ├── main.tf                              # Phase 2
│   └── ami/packer.pkr.hcl                   # Phase 2
├── pipeline/
│   └── run_daily.py                         # Phase 2, EC2 entry
├── orchestration/
│   └── step_function.asl.json               # Phase 2
├── assets/
│   └── poses/                               # Phase 2, ~50 PNGs
└── out/                                     # gitignored, generated per run
```
