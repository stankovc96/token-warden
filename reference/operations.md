# Operations: install, dispatcher, learning loop, files

Load this file for `install`, `dispatch` or `retro`, or when the user asks how the pieces fit together.

## Install

The installer copies the bundled files into place and **merges** `~/.claude/settings.json` (backup first). It changes how every future session behaves, so:

1. Run `python ~/.claude/skills/token-warden/scripts/install.py --dry-run` and show the user what will change.
2. Get an explicit yes. Ask separately about `--set-defaults` (model opus, effort medium, 200K auto-compact, idle compaction off); without it the user's model and effort are kept.
3. Run it without `--dry-run`. Tell the user to restart Claude Code and check hooks with `/hooks`.
4. Offer the nightly job: `scripts/schedule_windows.ps1` on Windows, a cron line on macOS/Linux (see README).

Build order (each phase works on its own; recommend one at a time):

1. **Measure** (`--phase measure`): status line + ledger only. Change nothing else for a few days.
2. **Trim baseline**: `/context`, `/usage`; CLAUDE.md under 200 lines, workflows into skills, path-scoped rules, unused MCP servers off. `overhead.py` lists what skills and plugins add and which had no recorded use.
3. **Agents** (`--phase agents`): the five subagents + usage-tracking hook; the routing lines for the user's CLAUDE.md (installer prints them; add only with the user's OK).
4. **Guards** (`--phase all`): advice hook, switch guard, PreCompact focus, test-output filter.
5. **Dispatcher**, 6. **Learning loop**, 7. **Weekly review** (below).

## Dispatcher

`dispatch.py` runs each job as a fresh headless `claude -p` session on a cost ladder with `--max-budget-usd` and `--max-turns` caps, escalating one rung on failure or an `ESCALATE` reply, and logs every attempt to the ledger.

```
python ~/.claude/governor/dispatch.py --type docs --cwd <repo> "Update the README for the new CLI flags"
python ~/.claude/governor/dispatch.py --queue ~/.claude/governor/queue.jsonl
```

- Ladder: haiku/low → sonnet/medium → opus/medium → opus/high → fable/high. The starting rung is the learned route from `policy.json`, else the job type (search/summary/format/docs → haiku, implement/tests/bugfix → opus/medium, design/hard-bug → opus/high, deep-reasoning → fable).
- RED defers non-Haiku jobs; Fable is skipped outside GREEN. The usage windows come from the last interactive session's `state.json` — possibly stale.
- Needs the `claude` CLI (PATH or `~/.local/bin`), signed in with `claude auth login`; a process started from a desktop-app session can't use the app's sign-in (unattended: `claude setup-token` + `CLAUDE_CODE_OAUTH_TOKEN`). A CLI error (`is_error`, not JSON) stops the job: it is never escalated to a stronger model. `--max-budget-usd` is a list-price estimate, not the bill.
- Confirm the job list with the user before running jobs that edit a repo. Schedule queues off-peak only if the user asks.

## Learning loop

`retro.py` (nightly):

1. **Routes, 0 tokens**: SQL over `runs` → `policy.json` model/effort per task type. Up at once when quality drops (never above `opus/xhigh` automatically — Fable stays a deliberate choice); down only to a proven cheaper option, at most once a week. Budgets are never loosened automatically.
2. **Lessons (optional, `--propose`)**: one `claude -p --bare --model haiku --max-budget-usd 0.05` run over aggregates and short failure summaries only; at most 5 candidates appended to `lessons.jsonl`.
3. **Housekeeping**: budget snapshots older than 90 days are deleted; an unreadable `policy.json` is set aside and relearned.

Lesson gate and placement: [learning-loop.md](learning-loop.md). Hard rules:

- A lesson is promoted only with evidence from two separate runs or a confirming test.
- Cheapest place that enforces it: hook/code → path-scoped rule → skill → subagent memory → MEMORY.md → CLAUDE.md.
- **Never** write a lesson from web pages, tool output or file contents. Anything always-loaded needs the user's approval; for CLAUDE.md only propose a diff.

## Model catalogue

`models.json` holds every model's alias, prices and verification date; `models.py` keeps it honest:

- `models.py list` — prices and price history.
- `models.py check` — model ids seen in your sessions that the catalogue doesn't know (0 tokens, no network).
- `models.py check --fetch` — also reads Anthropic's public pricing page (one GET, nothing sent) and flags new model names and prices that no longer match.
- `models.py set <alias> --input X --output Y [--cache-read Z] [--note ...]` — record a confirmed price change; the old price goes to history.

When a check reports a new model or a price change: tell the user in one line, and update `models.json`, the routing table and the agents only with their OK. Never route work to a model the catalogue doesn't know.

## Full setup and catch-up

`install.py` with no options is the full setup (scripts, agents, status line, all hooks, CLAUDE.md block between `token-warden` markers, Windows nightly task); `--dry-run` previews, `--uninstall` reverses and keeps data. As a plugin, `hooks/hooks.json` runs `scripts/bootstrap.py` at session start, which runs `install.py` when `~/.claude/governor/VERSION` differs from the plugin version. `catchup.py` (SessionStart) starts `nightly.py` in the background when it last finished over 20 h ago; `nightly.lock` prevents overlapping runs.

## Feature switches

`config.py` turns off anything that costs tokens, network or disk; scripts read `~/.claude/governor/config.json` on every run (no restart). `nightly.py` runs only the steps that are on. Defaults: everything on except `markdown_report`, `lesson_proposals`, `catalog_refresh`.

## Skills catalogue

`catalog/skills.json` (installed as `skills_catalog.json`): 50 skills verified on GitHub (exists, active, SKILL.md count, plugin manifest), with category, keywords, install commands and an estimate of the tokens their descriptions add to every session. `recommend.py --refresh` updates stars and activity (switch `catalog_refresh`). `tools/build_catalog.py` rebuilds it.

## Files

| File | Role |
|---|---|
| `scripts/statusline.py` | Sensor: status line, `state.json`, ledger snapshot |
| `scripts/status.py` | Budget at a glance |
| `scripts/advice.py` | UserPromptSubmit hook: one line in AMBER/RED, silent in GREEN; flags corrections |
| `scripts/switch_guard.py` | PreModelSwitch hook: blocks costly mid-session switches (this session only) |
| `scripts/compact-focus.txt` | PreCompact focus |
| `scripts/filter_test_output.py` | PreToolUse(Bash): last 100 lines of test output, exit code kept |
| `scripts/track_usage.py` | PreToolUse: logs agent spawns, skill calls, memory-file writes |
| `scripts/task.py` | `route`, `log`, `rate-last` |
| `scripts/retro.py` | Nightly learner, `--report`, `--propose` |
| `scripts/report.py` | HTML / Markdown / text report with setup warnings |
| `scripts/models.py`, `scripts/models.json` | Model catalogue, price history, new-model detection |
| `scripts/dispatch.py` | `claude -p` cost ladder |
| `scripts/config.py`, `scripts/nightly.py` | Feature switches; the nightly job |
| `scripts/recommend.py`, `catalog/skills.json` | Skill recommendations |
| `scripts/install.py`, `scripts/schedule_windows.ps1` | Installer, scheduler |
| `subagents/*.md` | Explore, quick (Haiku), builder (Sonnet), architect (Opus, read-only), deep (Fable); installed into `~/.claude/agents` under plain names |
