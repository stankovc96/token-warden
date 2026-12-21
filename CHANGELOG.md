# Changelog

## 0.7.2 — 2026-12-21
- The main session is now Opus 5.6: routing table, routing line, CLAUDE.md block, price catalogue, savings baseline and docs. `builder` (alias `sonnet`) now means Sonnet 5.6. List prices are the same as the 5.5 versions. Needs Claude Code 2.1.354 or later.
- `models.py check` still knows the previous version of a model, so older Opus 5.5 and Sonnet 5.5 sessions aren't reported as an unknown model. `models.py set` now keeps the old model id in the history.
- Fast mode docs: it isn't generally available on Opus 5.6; with fast mode on, Claude Code starts new sessions on Opus 5.5.

## 0.7.1 — 2026-12-20
- The routing line always names the exact model version and effort, e.g. `Routing: level 5 (CAN timing) → main session, Opus 5.5 / high`. Before, it could say only "opus". If the effort can't be raised from the session, the line says what runs now and what to set.

## 0.7.0 — 2026-12-20
Prepared for the first public release.
- README: working clone URL, plugin install status corrected, contributing and security sections, independence notice.
- Added CONTRIBUTING.md, SECURITY.md and a plugin icon.
- CI runs with read-only permissions.
- Tests: no placeholder URLs, matching version numbers, valid icon.

## 0.6.13 — 2026-12-20
- Parallel-work rules: two lines in SKILL.md, details in `reference/rules.md`. Batch independent calls (saves tokens and time); 2–4 Explore agents only for separate, large reads (AMBER one at a time, RED none unless the current task needs it); one writer per file; parallel agents save time, usually not tokens.
- Faster tests: `tests/smoke_test.py` runs its checks in 11 independent groups, several at a time, each in its own process and home folder. Median 10.4 s instead of 19.6 s on a 4-core Windows PC. Same command, one result with the number of checks, an error exit on any failed check or group that stops early. New options `--group` and `--jobs`.
- Docs: wait for CI with `gh run watch <id> --exit-status`.
- The same 161 checks.

## 0.6.12 — 2026-12-20
- Cold-session hold (`cold_session_hold`): when you return to a session whose prompt cache has expired (1 hour, or 5 minutes with an API key) and whose context is over 100K tokens, the first message is held once with the estimated cost and the choice of `/clear` or sending it again. Automated messages, headless runs, slash commands and messages with attachments are never held; any error lets the message through.
- Context warnings (`context_warnings`): the 150K line stays; at 200K a stronger one gives the size and the list-price cost per request and asks Claude to offer a handoff note. Shown when a threshold is crossed, then only after 50K more tokens, instead of on every prompt. Context size now comes from the session's transcript, so this works in the desktop app.
- Startup overhead (`overhead.py`, `/token-warden overhead`, a section in every report, switch `overhead_report`): estimated tokens each skill and plugin adds to every session, recorded use in the last 30 days, and the unused ones that cost the most. `usage_import.py` keeps the app's measured startup categories. Recommends only.
- `docs/architecture.svg`: the advice hook card names the new warnings.
- 37 new checks (161).

## 0.6.11 — 2026-12-17
- Usage by model lists every model in the price list; one with no tasks, spawns, dispatcher runs or tokens in the period is marked "not used" (e.g. Sonnet, which runs only in the builder subagent).
- 1 new check (124).

## 0.6.10 — 2026-12-17
- README brought up to date for 0.6.6–0.6.9: the overview table (budget mode from usage, pace or a dollar budget; the desktop app; savings), Quick start, the control loop, dollar budgets next to the budget modes, "Which model is running?" (`status` in the desktop app, usage by model), the report, `savings.py` in the terminal examples and the install table, and Known limits (the desktop app works through `get_usage`; what the savings can't show).
- `docs/architecture.svg`: the desktop-app usage import next to the status line, blocked switches in the usage hook, transcripts feeding the savings estimate, the budget mode from windows, pace or dollars, and reports with savings. Every text measured to fit its card. `docs/routing.svg` is unchanged (routing itself didn't change).
- No script changes.

## 0.6.9 — 2026-12-17
- Savings with and without the skill: new `savings.py` compares what Token Warden changed with the same work on Opus 5.5 at medium, calculated only from data on this machine: subagent transcripts (tokens per message and model), context kept out of the main session (subagent context growth, later turns until the next compaction), model switches the switch guard blocked, dispatcher costs, escalations from the task log, and the skill's own overhead (file sizes, real `task.py` calls). Net of overhead and escalations; a source without data shows "not measured". Only the skill's own subagents count, and only since its first ledger entry.
- `status` shows one line: net savings, last 7 days. Every report format (HTML, Markdown, text, `--json`) gets a savings section and a with/without comparison.
- Usage by model: tokens (main session and subagents) and list-price cost of every model from the transcripts, next to tasks, spawns and dispatcher runs.
- HTML report redesigned: section menu, plain-language summary, savings cards, charts (savings by source, with vs without, tokens and cost by model, quality, tasks per day and by type, spend and weekly window per day) with hover values, rarely needed tables folded, validated colours for light and dark.
- The switch guard records blocked and allowed switches (target model and context size only). `transcript_cache.json` keeps per transcript only numbers so a report reads just the new lines.
- 12 new checks (123).

## 0.6.8 — 2026-12-17
- Weekly limit forecast follows the same rule as the weekly pace: no forecast below 20 % used, and at least one day counts as elapsed. Before, 19 % about a day into the week could forecast the limit for Tuesday while the mode stayed GREEN. Applies to the status line and the desktop import (`statusline.week_eta`).
- The dollar budget forecast follows the same rule: none below 20 % spent, elapsed floored at 1/7 of the period, like its pace.
- 5 new checks (111).

## 0.6.7 — 2026-12-17
- Dollar budget for pay-per-token use (API key, usage credits, extra usage, team budget). New settings `budget_usd` (default off), `budget_period` (day, week or month; default week) and `budget_hard_stop` (default off).
- Spend (`ledger.spend`): per session the increase of the status line's cost inside the period, plus dispatcher runs. A list-price estimate, not the bill. New ledger indexes on `snap(ts)` and `snap(session, ts)` keep it fast.
- Budget mode on dollars: AMBER at 70 % spent or pace > 1.1, RED at 90 % spent or pace > 1.5 with half spent; reason like `budget $36 of $50 (pace 1.4)`. Works in the status line and the desktop import. Without a budget nothing changes.
- `status` shows spend, pace and when the budget is reached at this pace; the status line shows `budget $x/y`. The report adds spend per day against the budget and cost per successful task by model/effort (interactive tasks costed from the session's cost while timed).
- Optional hard stop: the PreToolUse hooks block Bash, Agent, Skill, Write and Edit calls once the budget is spent; `config.py` and `status.py` stay allowed.
- API-key sessions (no plan limits in the status line): one advice line when the 5-minute cache has gone cold on a large context; documented in rules.md.
- 14 new tests (106 checks).

## 0.6.6 — 2026-12-17
- Desktop app budget mode: the app runs no custom status line, so `state.json` was never written there. New `usage_import.py` reads the app's `get_usage` JSON and writes the same state (mode, reason, paces, weekly forecast, ledger snapshot), plus `source`, `plan`, `extra_usage` and per-model weekly windows. A model at 90 % or more of its own window goes into `avoid_models` and the reason. Bad input or a plan status other than ok leaves `state.json` untouched.
- SKILL.md and `status`: in the desktop app, import `get_usage` when the state is missing or older than 10 minutes (session start, `status`, at most every 30 minutes). Pro without extra usage has no Fable; level 6 falls back to Opus xhigh.
- `status.py` shows the source (CLI status line or desktop app), the plan and per-model windows. The status line now records `source: cli`.
- `install.py` deploys the new script. New tests.

## 0.6.5 — 2026-12-17
- Weekly burn rate: the weekly window now has a pace, like the 5-hour one. It counts from 20 % used, with at least a day elapsed. AMBER above 1.1, RED above 1.5 once half the week's limit is used.
- `/token-warden status` forecasts when the weekly limit is reached at the current pace, and gives the reason for the budget mode. The status line shows `↑pace`; the advice line and reports show the reason and the weekly pace.
- 11 new tests (82 checks).

## 0.6.4 — 2026-12-17
Tested end to end with Claude Code 2.1.351.
- Fix: the plugin didn't load. The marketplace entry had `"strict": false` plus `skills` next to the plugin's own manifest, which Claude Code rejects. The skill is now declared in `plugin.json`; `claude plugin validate` passes. Install shows 1 skill, 0 agents, 1 hook, ~131 tokens per session.
- Fix: the dispatcher counted a failed run (for example "not signed in") as a success, because the CLI reports `subtype: success` with `is_error: true`. Errors now stop the job and show the reason.
- Fix: a CLI failure no longer escalates through every stronger (and pricier) model.
- The dispatcher finds `claude` in `~/.local/bin` when it isn't on PATH yet (the scheduler, terminals opened before the install).
- Tests: dispatcher success, error and CLI failure, and the fallback lookup (71 checks).

## 0.6.3 — 2026-12-17
- README: when effort (low to max), fast mode and `/code-review ultra` pay off, with costs and benefits; overview, control loop, known limits and status brought up to date.
- Routing lines in CLAUDE.md gain one goal line: fewest tokens at maximum quality, effort raised only for hard steps, fast mode only interactively from session start.
- Diagrams show task timing, detailed reports and exports, and privacy.

## 0.6.2 — 2026-12-17
- Fix: subagents showed up twice (`Explore` and `token-warden:Explore`) because Claude Code also loads the skill folder as a plugin and picked up its `agents/` folder. The folder is now `subagents/`; the installer (and the plugin's first-run setup) installs them once, under plain names, so `Explore` still replaces the built-in Explore.
- The installer now updates agent files it installed earlier, and keeps any you changed.
- `architect` is read-only as described: no `memory`, so no write tools.
- `--set-defaults` sets the main model to Opus (was Sonnet) and no longer pushes unrouted subagents to Haiku.

## 0.6.1 — 2026-12-17
- SKILL.md cut from ~4,600 to ~1,700 tokens: it keeps what every task needs (switches, budget modes, routing table and rules, logging). Sub-command details moved to `reference/commands.md`; error cases, learning thresholds, graphify, skill suggestions, cache and context rules to `reference/rules.md`, loaded only when needed. A line-by-line check confirmed no rule was dropped.

## 0.6.0 — 2026-12-17
- Speed tracking: `task.py route` (or `task.py start`) starts a timer and `task.py log` stores the seconds (`--seconds` overrides; an escalated attempt restarts the timer); dispatcher runs store their own duration. The report shows median/average/fastest/slowest per model and effort, and `--detailed` adds speed by task type.
- Privacy: subagent task text and skill arguments are no longer stored; memory writes are stored as anonymous labels (`project memory #hash`); task notes and dispatcher results are redacted (keys, tokens, passwords, e-mail addresses, paths, IPs) and cut to 120 characters; older ledger entries are cleaned by the installer and the nightly job. Reports show labels instead of project paths (`--show-paths` to see them). `.gitignore` covers all local data and exports, and a test fails if a tracked file holds a personal path, e-mail address or token.

## 0.5.0 — 2026-12-17
- Detailed report (`report.py --detailed`, also with `--text`, `--md`, `--open`): tasks and quality per day (charts), quality by level, escalated/weak/failed tasks, tasks rated 2 or lower, sessions (context, list price, cache), activity heatmap by weekday and hour, tasks by hour, cache by day, time in each budget mode, corrections, and the full task log. The nightly report is now the detailed one.
- Data export: `report.py --csv DIR` (raw ledger tables) and `report.py --json FILE` (everything the report computed); `--out FILE` writes the HTML elsewhere.

## 0.4.0 — 2026-12-17
- One-step full setup: `install.py` with no options now installs scripts, agents, status line, every hook, the CLAUDE.md routing block (between markers) and the Windows nightly task. `/token-warden install` does it from chat after a dry run.
- Plugin auto-setup: the plugin's SessionStart hook (`bootstrap.py`) runs the full setup on first use and after each update (opt out with `~/.claude/governor/no-auto-setup`).
- Session-start catch-up (`catchup.py`): runs a missed nightly job in the background, 0 tokens; switch `nightly_on_session_start`. A lock file prevents two runs at once.
- `install.py --uninstall` reverses the setup and keeps your data.
- Fix: a full install skipped the test-output filter when the usage hook was already in `PreToolUse`.
- Tests never touch the machine's scheduler (`TOKEN_WARDEN_NO_SCHEDULE`).

## 0.3.0 — 2026-12-17
- Skills catalogue: 50 skills for design, coding and general work, verified on GitHub, with install commands and the context cost of each; `recommend.py` and `/token-warden recommend`.
- Feature switches (`config.py`) for everything that costs tokens, network or disk; `nightly.py` runs only enabled steps.
- Plugin and marketplace manifests (experimental), GitHub Actions smoke test on Linux, Windows and macOS.
- README: switches, recommendations, plugin install.
- MIT licence.

## 0.2.0 — 2026-12-17
- Model catalogue (`models.json`, `models.py`): price history, new-model and price-change detection.
- Edge cases: test filter keeps exit codes, per-session switch guard, no automatic move to Fable, corrupt policy recovery, snapshot pruning, SQLite lock timeout.
- Report warnings; SKILL.md kept under the compaction limit; quick start and "What if" in README.

## 0.1.0 — 2026-12-17
- First release: complexity-based routing (6 levels), five subagents, status-line sensor, hooks, per-task statistics, nightly route learner, HTML/Markdown reports, `claude -p` dispatcher, installer, Windows scheduler, diagrams, smoke test.
