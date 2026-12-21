# Governor design reference

Source: "Claude Code token-control orchestrator: analysis and design" (Dec 17, 2026). Load this file only when you need a number or rule not in SKILL.md.

## Models and prices ($ per MTok)

| Model (alias) | Input | Output | Cache read | Cache write 5 min / 1 h | vs Haiku | Fits |
|---|---|---|---|---|---|---|
| Fable 5.2 (`fable`) | 8 | 40 | 0.20 | 10 / 16 | 80x | Hardest reasoning, long agentic runs |
| Opus 5.6 (`opus`) | 4 | 20 | 0.20 | 5 / 8 | 40x | Planning, architecture, hard bugs |
| Sonnet 5.6 (`sonnet`) | 2 | 10 | 0.10 | 2.50 / 4 | 20x | Well-scoped coding, executing a plan |
| Haiku 5.5 (`haiku`), prompt ≤ 100K | 0.10 | 0.50 | 0.01 | 0.125 / 0.20 | 1x | Search, reading, extraction, classification |
| Haiku 5.5, prompt > 100K | 0.50 | 2.50 | 0.05 | 0.625 / 1 | 5x | Avoid: compact or split instead |

- All models: 1M context, 128K max output. Default effort medium; low/medium/high/xhigh/max.
- Thinking tokens bill as output.
- Claude 4.7+ tokenizer produces ~30% more tokens for the same text.
- Batch API is 50% off but not available inside Claude Code (dispatcher on an API key only).
- Fast mode (Opus 5.5: $8 / $40) starts a separate cache. Not generally available on Opus 5.6 (checked 2026-12-21): with fast mode on, new sessions start on Opus 5.5, and a session set to 5.6 runs at standard speed.
- Opus 5.6 and Sonnet 5.6 need Claude Code 2.1.354 or later (Enterprise defaults to Opus 5.5). Same prices as the 5.5 versions, default effort medium. On Opus, an effort level is not the same amount of thinking on 5.5 and 5.6.

## Subscription limits

| Plan | Price | 5-hour window | Weekly | Fable | API credits |
|---|---|---|---|---|---|
| Pro | $20/mo ($17 yearly) | yes | yes, all models | from usage credits | none |
| Max | $100/mo | 5x Pro | 5x Pro | up to half the weekly limit | $100/mo |
| Ultra | $200/mo | none (verified) | 10x Pro | up to 50% of weekly | $200/mo |

- One pool shared by claude.ai, the desktop app and Claude Code. Session clock starts at the first message, resets fully 5 h later.
- Peak hours (reported Mar 2026, unconfirmed now): weekdays 05:00–11:00 PT = 14:00–20:00 CET drain the 5-hour window faster.
- "Session/weekly limit" covers all models — `/model` doesn't help. "Opus/Sonnet limit" lets you continue on another family.
- Past the limit, usage credits bill at API rates and the main cache TTL drops to 5 min unless `promptCacheTtl: "1h"`.
- Status-line JSON: `rate_limits.five_hour|seven_day.used_percentage|resets_at` (Pro/Max/Ultra, after the first response).
- Unknown: how each model counts against the limit. Calibrate: 5h % points per list-price dollar, per model, from the ledger.

## Startup context (docs example, tokens)

system prompt 4,200 · project CLAUDE.md 1,800 · user CLAUDE.md 320 · auto memory 680 · skill descriptions 450 · environment 280 · MCP tool names 120. Run `/context` for real numbers.

## Prompt cache

- Layers: system+tools → project context → conversation. Exact-prefix match; a change re-processes everything after it.
- Breaks: model switch, effort change on older models, fast mode toggle, up-front MCP add/remove, denying a whole tool with tool search off, compaction, dropping old images, upgrading Claude Code.
- Keeps: file edits, CLAUDE.md edits (not reloaded until /clear or /compact), permission mode, output style, skills, /recap, /rewind, subagents. Effort changes keep the cache on Fable 5.1+, Opus 5.5+, Sonnet 5.5+, Haiku 5.5.
- TTL: subscription main conversation 1 h; subagents, compaction, side requests 5 min; API key: all 5 min. Settings `promptCacheTtl`, `subagentPromptCacheTtl`.
- Switch cost example: 300K context on Opus — cached turn ≈ $0.06 input; switch rebuild ≈ $2.40 (1 h) or $1.50 (5 min).

## Compaction

- 1M models: auto window 400K, compaction ≈ 367K. Change with `/autocompact 200k`, `autoCompactWindow`, `modelSettings`, `--autocompact`, `CLAUDE_CODE_AUTO_COMPACT_WINDOW`. Minimum 100K.
- `/compact` is a big request; `/clear` is free. Compact at a break with a focus.
- Survives: root CLAUDE.md, auto memory, skill descriptions, ≤ 5 recently changed files, invoked skill bodies (5K each, 25K total); SessionStart `compact` hooks re-run.
- Idle compaction: `"idleCompaction": false`.

## Skills, memory, MCP, subagents

- Skill descriptions always loaded (cut at 1,536 chars); body loads on invoke and stays. SKILL.md < 500 lines; `!`cmd`` lines run before Claude sees the skill.
- CLAUDE.md < 200 lines; rules with `paths:` load only for matching files; MEMORY.md first 200 lines / 25KB.
- MCP tool definitions are deferred by default (names only). CLIs like `gh` cost nothing until used.
- Subagents: own context, return only the final report, same usage limits; up to 20 concurrent, 3 levels deep. A user subagent named `Explore` overrides the built-in one (which runs on Opus on a subscription).

## Background spend

Session recap, idle compaction, prompt suggestions, `/loop` and scheduled tasks, goal check-ins, background-command check-ins, messages from other sessions all re-send full context. Agent teams in plan mode use ~7x tokens.

## Cost levers, ranked

1. `/clear` between unrelated tasks.
2. Smaller auto-compact window (`/autocompact 200k`).
3. Delegate reading to Haiku/low-effort subagents.
4. Keep the cache warm: pick the model at start, don't switch mid-task (read = 5% of input, rebuild = 125–200%).
5. Match effort to task (`/effort low` for mechanical work; `effort:` in frontmatter).
6. Session model by task: default Sonnet, Opus only for design (or `opusplan`).
7. Trim per-request load: CLAUDE.md < 200 lines, `paths:` rules, workflows in skills, unused MCP off.
8. Pre-filter tool output with PreToolUse `updatedInput` (e.g. `| tail -n 100`).
9. Stop background turns: prompt suggestions off, `idleCompaction: false`, `CLAUDE_CODE_GOAL_CHECKIN_MINUTES=0`, no long `/loop`.
10. Batch jobs off-peak (outside 14:00–20:00 CET weekdays).
11. Specific prompts and plan mode.

## Model-switch mechanisms

| Mechanism | Switches | Cache | Use |
|---|---|---|---|
| `/model`, `--model`, `ANTHROPIC_MODEL`, settings `model` | main session | full rebuild mid-session | choose once per session |
| `opusplan` | Opus in plan mode, Sonnet executing | every toggle rebuilds | long sessions, few phases |
| subagent `model:` | one delegated task | parent untouched | **main routing mechanism** |
| `CLAUDE_CODE_SUBAGENT_MODEL` (+`_FORCE=1`) | all subagents | same | global floor |
| skill `model:` | that turn | breaks twice | avoid; use `context: fork` + `agent:` |
| skill `context: fork` + `agent:` | skill in a subagent | parent untouched | packaged cheap workflows |
| `fallbackModel` | current turn on overload | one turn | availability only |
| PreModelSwitch hook | can block (from_model, to_model) | prevents rebuilds | guard large warm contexts |
| outer `claude -p --model X` | each job fresh | none shared | full control + hard budgets |

No hook can *change* the model. An LLM gateway rewriting models only works on API billing and still breaks the cache — not recommended.

## Headless flags

`claude -p` accepts `--max-budget-usd` (list-price estimate incl. subagents), `--max-turns`, `--model`, `--effort`, `--autocompact`, `--bare` (skips CLAUDE.md, skills, subagents, MCP, memory, hooks), `--output-format json`, `--no-session-persistence`. The status line doesn't run in `-p` mode. Agent SDK: `max_budget_usd`/`maxBudgetUsd`; result has `total_cost_usd` and `model_usage`; dedupe per-step usage by message ID; take output tokens from the result message.

## Open questions

- How much each model counts against plan limits (measure in phase 1).
- Whether PreModelSwitch fires on `opusplan`'s automatic switches — test before relying on it.

## Cold-session hold and context warnings (checked 2026-12-20, Claude Code 2.1.352)

- A UserPromptSubmit hook blocks with `{"decision": "block", "reason": ...}` (code.claude.com/docs/en/hooks). Tested: no request is made ($0), the text is not put back in the input box (`prompt_kept: false`), and the notice ends with "Original prompt:" and the full text (checked with 21,600 characters). Attachments are not in it, so messages with attachments are never held.
- The payload has no origin field. Headless runs have `CLAUDE_CODE_SESSION_ATTENDED=0` or an `sdk-…` entrypoint in the environment; app-made messages carry tags such as `<task-notification>` or `<cross-session-message>`. Loop prompts look typed, so a session that ever called CronCreate or ScheduleWakeup is never held. Unclear → let it through.
- Context = input + cache read + cache creation of the last main-session reply in the transcript; its `cache_creation` split also shows whether the 1-hour or the 5-minute cache is in use. After a compaction the size is `postTokens`, which leaves out the startup part (about 65K in real sessions), so it is a low estimate until the next reply.
- The hold is recorded before it is shown; if it can't be recorded, the message goes through.

## Startup overhead

- Transcripts hold the exact skill list (`skill_listing` attachment). Characters ÷ 3 gave 9,830 tokens where the app measured 9,936.
- With 177 and 182 skills the list was 29.5K and 29.8K characters and ended with "This list is shortened to save room", so it seems capped near 30K characters: removing skills lowers the total only once the rest fits.
