# Production AI Agent — Team 2 Demo

Team 1 showed an agent that works once. This workspace shows how to operate and
improve it: one support agent, fourteen selectable scenarios, one evidence
trail. Every model-derived value shown in the UI must come from a real Claude
API or Claude Code response recorded in that run.

## Stack

| Layer | Technology | Verified version |
| --- | --- | --- |
| Backend | Python + FastAPI + official Anthropic SDK + uv | Python 3.14.3, `anthropic` 2.18.0, `fastapi` 0.166.0 |
| Frontend | Next.js App Router + TypeScript + Ant Design | Next.js 16.5.1, React 19, `antd` 6 |
| Slides | Node `pptxgenjs` | `team2/slides/build_deck.js` |

Team 1 used different ports; this demo uses backend `8002` and frontend `3002`
so both can run side by side.

## Setup

```bash
cp .env.example .env        # backend loads it with python-dotenv
cd backend && uv sync
cd ../frontend && npm install
cp ../config/pricing.example.json ../config/pricing.json   # only after verifying current rates; without it cost_usd stays null
```

Credentials resolve from `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, or the
`ant auth login` profile. No key is ever returned by the API. If
`ANTHROPIC_BASE_URL` points at a local proxy, unset it for the demo (or pin the
proxy's own model IDs in `config/`), because the SDK appends `/v1/messages` to
the base URL and the proxy may use different model names.

## Run

```bash
cd backend && uv run uvicorn main:app --reload --port 8002
cd frontend && npm run dev
```

Open <http://localhost:3002>. `GET /api/health` reports only *configured / not
configured*, never a credential value.

## Test

```bash
cd backend && uv run pytest -v
cd frontend && npm run typecheck && npm run build
```

Offline tests use fixtures only for inputs; they assert that model-derived
fields stay empty until a live response record is attached.

## Scenario → topic matrix

| # | Topic | Scenario id | Primary capability |
| --- | --- | --- | --- |
| 01 | 6.2 Prompt Engineering | `prompt-v2` | regression_evals |
| 02 | 5.1 LLM Fundamentals | `fundamentals` | token_cost_monitoring |
| 03 | 6.1 Context Engineering | `context-compaction` | context_compaction |
| 04 | 5.2 Technical Fundamentals | `streaming` | trace_analysis |
| 05 | 5.4 Cost & Token Management | `cost-caching` | prompt_caching |
| 06 | 5.3 Model Selection & Tradeoffs | `model-routing` | model_routing |
| 07 | 7.1 AI Application Security | `prompt-injection` | security_hooks |
| 08 | 7.2 Guardrails & Safe Deployment | `guardrails` | security_hooks |
| 09 | 7.3 Claude Code Hooks | `claude-code-hooks` | security_hooks |
| 10 | 7.4 Identity, Secrets & Key Management | `secrets-boundary` | security_hooks |
| 11 | 3.1 Claude Code Operation | `claude-code-headless` | trace_analysis |
| 12 | 2.6 Configuration Management | `release-config` | model_routing |
| 13 | 4.1 Debugging & Error Handling | `trace-debugging` | trace_analysis |
| 14 | 2.2 Systems Life Cycle | `release-gate` | regression_evals |

## Claude Code headless demonstration

The `claude-code-headless` scenario uses the real CLI, user-initiated only:

```text
claude -p "<fixed prompt>" --output-format json --permission-mode dontAsk \
  --allowedTools Read,Grep,Glob,Skill --model <pinned release model>
```

- No `--bare`: the demo must show discovered settings, hooks and the
  `inspect-production-run` skill.
- The prompt id is an allowlist key; the browser cannot send an arbitrary
  prompt, command or session id. A resume id must match `^[A-Za-z0-9-]{8,128}$`.
- Missing CLI returns `available: false`; no output is fabricated.
- `GET /api/releases` shows the pinned config, active pointer and gate state.
  `POST /api/releases/promote` / `rollback` change only the runtime pointer
  file, never source history.

## Live evidence policy

- Static inputs may prepare a scenario; they never populate `model_response`,
  `usage`, `cost_usd`, `eval_score` or trace metrics.
- Live Claude API scenarios run only with explicit user approval because they
  spend real money.
- A previous verified run is labelled as such; it is never replayed as live
  output. After a re-run, add its run ID to `config/verified_runs.json` so the
  UI labels it verified.
- Secrets and private ticket payloads are redacted before they reach a trace,
  the frontend, exports or slides.

## Verification (2026-12-10)

| Check | Command | Result |
| --- | --- | --- |
| Backend offline suite | `cd backend && uv run pytest -q` | 159 passed |
| Frontend typecheck | `cd frontend && npm run typecheck` | pass |
| Frontend build | `cd frontend && npm run build` | pass |
| Browser smoke | all 14 scenario options selected; `secrets-boundary` run live | correct scenario, `succeeded`, `code_check` evidence, export enabled |
| Deck validation | `validate.py Production_AI_Agent.pptx` | pass |
| Deck visual QA | every rendered slide inspected | overflow/overlap fixes applied; 24 speaker-note blocks |
| Live Claude API/CLI scenarios (2026-12-10, user-approved, 32 calls) | `python -m tests.live_smoke --scenario <id> --confirm-spend` | all 14 run; see table below |

Preflight is offline and secret-free:

```bash
cd backend && uv run python -m tests.live_smoke --preflight
```

Estimated API/CLI calls per scenario are shown in the UI before running; the
whole set is 32 calls. Live runs (2026-12-10, explicit approval):

| Scenario | Run ID | State |
| --- | --- | --- |
| prompt-v2 | run-7847f12aef32 | succeeded |
| fundamentals | run-f6120c765487 | succeeded |
| context-compaction | run-7af4df8cbf8c | succeeded |
| streaming | run-6cde749aa33d | incomplete (low-cap truncation is the evidence) |
| cost-caching | run-12e522ef2a88 | succeeded |
| model-routing | run-d642704b9abe | succeeded |
| prompt-injection | run-62914fdd96a6 | succeeded |
| guardrails | run-bf1dc12695c2 | succeeded |
| claude-code-hooks | run-f769a5d0cf15 | succeeded |
| secrets-boundary | run-c6276061a7f9 | succeeded |
| claude-code-headless | run-15ffd81bbf7c | succeeded |
| release-config | run-5fb05628e080 | succeeded |
| trace-debugging | run-0fb28011f4f2 | succeeded |
| release-gate | run-7ab14750eccb | succeeded (decision: hold) |

## Current limitations

- Live runs above were executed 2026-12-10 on this machine through the CLI
  smoke runner. The 2026-12-11 fixes to 6.1, 6.2, 5.3, 7.1, 7.2, 7.3 and 2.2
  change those scenario results; re-run them before presenting.
- The Messages API is pinned to `https://api.anthropic.com` in
  `config/claude_api.json` (the local env proxy double-prefixes `/v1`); the
  headless CLI uses `config/claude_code.json` model `ocg/claude-haiku-5-5`,
  the only model this machine's CLI route accepts for a Claude run.
- No production deployment, cloud secret manager, container sandbox or OTel
  backend is claimed. The sandbox guardrail layer is labelled as configuration,
  not an implemented container.
- The guardrails approval gate is a deterministic `code_check` drill:
  without approval the write returns `approval_required`; a denied request
  leaves the store unchanged; an approved request creates the task and
  changes the store. There is no UI click-through for approvals.
- The streaming scenario runs a deliberately low-cap stream and a normal
  stream; the scenario state is `incomplete` because the primary evidence is
  the truncated run. `trace-debugging` adds the corrected replay.
- Dollar costs stay null until `config/pricing.json` exists with verified
  current rates.
