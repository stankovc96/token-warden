---
name: token-warden
description: Token Warden - quality-first model/effort routing for Claude Code. Use before any non-trivial task to rate its complexity and pick model and effort (Haiku for mechanical work, Opus by default, Fable for the hardest) and after it to log quality; also for token cost, usage limits, prompt cache, subagent routing, usage reports and speed, model prices, skill recommendations and the nightly learner. Trigger: /token-warden [status|report|models|recommend|config|install|dispatch|retro|review|advise].
---

# Token Warden

Most cost is **re-sending context on every request**, not the answers. So: keep context small, route each task to the cheapest model that does it *well* — **by delegating to a subagent, never by switching the session model** — and don't break the prompt cache. **Output quality comes first; savings must never lower it.**

- `/token-warden <sub-command>`: follow [reference/commands.md](reference/commands.md).
- Error cases, learning thresholds, graphify, skill suggestions, cache and context details: [reference/rules.md](reference/rules.md) — load when one comes up.
- Prices, limits, sources: [reference/design.md](reference/design.md). Install, dispatcher, nightly job: [reference/operations.md](reference/operations.md).

On Windows call `python`, never `python3`.

## Every session

**Switches:** before the first routing decision, run `python ~/.claude/governor/config.py --brief` once and respect what is off: `task_logging` → don't log; `route_lookup` → don't call `route` (use `task.py start` for timing); `announce_routing` → no routing line; `graphify_first` → no graphify; `skill_suggestions` → never suggest skills unasked. Missing command → everything on.

**Budget mode** (`~/.claude/governor/state.json`, which also gives `reason`; stale after 10 min — say so; pace = used % ÷ fraction of the window elapsed; weekly pace counts from 20 % used, with at least a day elapsed). **Desktop app** (no status line): if it is missing or > 10 min old, call `mcp__ccd_session_mgmt__get_usage` and pipe its JSON into `python ~/.claude/governor/usage_import.py` — at the first routing decision, on `status`, then at most every 30 min. A dollar budget (`budget_usd`, pay-per-token) counts like a window: its spend and pace trigger the same modes. A model in `avoid_models` is not used; Pro with `extra_usage` off has no Fable (fallback in rules.md):

| Mode | Trigger | Behaviour |
|---|---|---|
| GREEN | both windows < 70 %, both paces ≤ 1.1 | Normal work. Still delegate reading. |
| AMBER | a window ≥ 70 % or a pace > 1.1 | Reading to Explore, short answers, no architect, low effort for mechanical steps. Ask before Fable. |
| RED | a window ≥ 90 %, 5h pace > 1.5, or weekly pace > 1.5 with ≥ 50 % used | Finish the current task only, low effort, no new subagents except Explore, no Fable. Suggest waiting for `resets_at`. |

## Routing: model and effort per task

The main session runs **Opus 5.6 at medium effort**. Before each non-trivial task, pick a level:

| Level | Signs | Runs on | Model / effort |
|---|---|---|---|
| 1 Mechanical | Find, read, grep, list files, summarise logs/docs, extract; checkable at a glance | **Explore** | haiku / low |
| 2 Simple edit | Rename, format, boilerplate, one-file change with an exact spec and nothing to decide | **quick** | haiku / low |
| 3 Well-scoped code | Agreed plan, tests for known behaviour, contained refactor | main, or **builder** for big self-contained pieces | opus / medium (builder: sonnet / medium) |
| 4 Normal (default) | Feature/bug work needing judgement, a few files, some unknowns | main | opus / medium |
| 5 Hard | Unclear bug, concurrency, security, performance, cross-module design, firmware/protocol timing, many interacting constraints | main at **high**, or **architect** for a plan | opus / high (xhigh if high failed) |
| 6 Hardest | Long agentic reasoning, deep algorithmic/mathematical work, or Opus high failed twice | **deep** | fable / high |

- **Say it in one line first, always with the exact model version and effort**: `Routing: level 1 → Explore, Haiku 5.5 / low` or `Routing: level 5 (CAN timing) → main session, Opus 5.6 / high`. Never only "opus". Name the effort that will really run: raise it first; if you can't, write `Opus 5.6 / medium now, high recommended: /effort high`.
- **Unsure between two levels → the higher.** A failed cheap attempt costs more.
- **Escalate one level** after a weak or failed result; never retry at the same level twice.
- **Haiku never has the last word:** check what Explore/quick return (quote matches, edit compiles/tests). Judgement, design, security and final answers stay on Opus.
- Pass `model` and `effort` explicitly on every subagent spawn; this skill is the instruction that authorises those choices. Raise main-session effort for level 5 and lower it after (see rules.md).
- Fable (2× Opus): only at level 6, say why in one line.
- Never switch the **main** session model — it rebuilds the whole cache. Delegate instead.
- **Batch:** independent tool calls go in one message; chain dependent shell steps in one call that stops at the first failure.
- **Parallel agents** save time, not tokens: only for separate, large reads, one writer per file ([rules.md](reference/rules.md#parallel-work)).

## Log every task

Before (also starts the timer): `python ~/.claude/governor/task.py route <task_type>` — a learned route may raise or lower the level, but use a higher one if this task is harder than usual.

After each finished task (once, not per step):

```
python ~/.claude/governor/task.py log --type <task_type> --level <1-6> --model <haiku|sonnet|opus|fable> --effort <low|medium|high|xhigh> --quality <1-5> --outcome <success|weak|escalated|failed> --note "<≤ 15 words, no secrets>"
```

Quality on evidence (tests, build, the user's reaction): 5 right first time · 4 small fixes · 3 rework · 2 mostly wrong · 1 unusable. When the user calls a result good or bad ("ovo ne valja", "perfect"), record it: `task.py rate-last <1-5> --note "<why>"` — their rating overrides yours. Task types and the rest: [reference/rules.md](reference/rules.md#statistics-in-detail).
