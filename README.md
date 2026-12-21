# Token Warden

**Quality-first model routing and usage-limit control for Claude Code**, plus recommendations from a catalogue of 50 verified skills.

![smoke test](https://github.com/stankovc96/token-warden/actions/workflows/test.yml/badge.svg) ![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)

Token Warden is a Claude Code skill. Before each task, Claude rates how hard the task is and picks a model and effort level to match. Mechanical work goes to Haiku, normal work stays on Opus, and only the hardest problems go to Fable. After each task, Claude logs how good the result was. Every night, a local job learns from those logs which model and effort actually work for each kind of task. If quality drops, it moves to a stronger model right away. It moves to a cheaper model only after that model has proven itself.

Everything runs on your machine. The sensors, statistics and learning are plain Python and SQLite and use no tokens.

![How Token Warden routes a task](docs/routing.svg)

## Quick start: install and use

**Install** (about 2 minutes; needs Claude Code and Python 3.8+). One command does the full setup:

```bash
git clone https://github.com/stankovc96/token-warden ~/.claude/skills/token-warden
python ~/.claude/skills/token-warden/scripts/install.py
```

Then restart Claude Code. On Windows, use `python`. `python3` there is usually the Microsoft Store placeholder.

You can also ask Claude to do it: `/token-warden install`. Claude shows a dry run first, then installs.

The installer sets up:
- the scripts and the five subagents
- the status line and every hook, including the session-start catch-up
- the routing lines in `~/.claude/CLAUDE.md`
- the nightly job (on Windows)

Your `settings.json` and `CLAUDE.md` are merged, never replaced, and backed up first. Preview the changes with `--dry-run`. Undo everything with `--uninstall`.

**Use:**

- **Work as usual.** Before each task Claude prints one line such as `Routing: level 4 → main session, Opus 5.6 / medium`, then logs the result when it's done.
- **Tell Claude when a result was good or bad.** Your rating outweighs its own score.
- **Check your budget:** `/token-warden status`. It also shows the net savings of the last 7 days.
- **See what's working:** `/token-warden report`, or open `~/.claude/governor/report.html`: savings with and without the skill, usage of every model, quality and speed.
- **Check model prices:** `/token-warden models` shows prices and any new models.
- **Find a skill for a job:** `/token-warden recommend build a landing page` suggests matching skills, with install commands.
- **Pick effort and fast mode wisely:** see [Effort, fast mode and deep review](#effort-fast-mode-and-deep-review-when-they-pay-off).
- **Turn off what you don't need:** `/token-warden config` lists every feature with what it costs. Switch one off with `config.py set graphify_first off`.

---

## Why

Most of what a Claude Code session costs comes from **re-sending the whole context on every request**. Every tool call is a request. The model's answers are a smaller share. So saving tokens is mostly about three things:

1. **Keep the context small.** Clear between unrelated tasks, compact at natural breaks, and keep large file and log reads out of the main conversation.
2. **Send each piece of work to the cheapest model that does it well.** Do this by *delegating* to a subagent, not by switching the session's model. A switch throws away the prompt cache: with 300K tokens of context on Opus, one switch costs about as much as 40 normal turns.
3. **Don't break the prompt cache.** Reading from the cache costs 5% of the normal input price. Rebuilding it costs 125–200%.

Simple "use a cheaper model" rules save tokens but cost quality. Token Warden reverses the priority: **quality first, then savings, based on evidence.**

## What it does

| | |
|---|---|
| **Routes every task** | A 6-level complexity table maps each task to a model and effort. Claude states its choice in one line, e.g. `Routing: level 1 → Explore, Haiku 5.5 / low`. |
| **Works in parallel where it pays** | Independent calls go out together, which saves tokens and time. Parallel agents are limited to separate, large reads, with one writer per file: they save time, usually not tokens. |
| **Protects quality** | When unsure, Claude takes the higher level. After a weak result, it goes one level up. Haiku never has the last word: Opus checks what it returns. |
| **Logs every task** | Task type, level, model, effort, outcome, a 1–5 quality score and how long it took. Your own "good / bad" verdict overrides Claude's score. |
| **Measures speed** | Median, average, fastest and slowest time per model and effort, so you see what each choice costs in time as well as tokens. |
| **Learns routes** | A nightly job turns the statistics into a learned model and effort per task type (`policy.json`). If the PC was off, the next session catches up in the background. |
| **Watches your budget** | A budget mode, GREEN, AMBER or RED, from your 5-hour and weekly usage and how fast you use them, or from a dollar budget if you pay per token. In the CLI the status line shows usage, context, cache and cost; in the desktop app the mode comes from the app's own usage data. |
| **Guards the cache** | A hook blocks model switches that would rebuild a large, warm cache, and records each block. |
| **Warns before a cold restart** | Come back to a large session after its prompt cache expired, and your first message is held once, with the estimated cost and the choice: `/clear`, or send again to continue. |
| **Warns about a growing context** | One light line at 150K tokens; at 200K the cost per request and an offer of a handoff note. Works in the desktop app too. |
| **Checks the startup overhead** | Lists what every installed skill and plugin adds to each session, and which had no recorded use. It only recommends. |
| **Shows its savings** | Net savings against an all-Opus setup, and the same work with and without the skill, calculated from your session transcripts and the ledger. A source without data shows "not measured". |
| **Shows what was used** | A silent hook records every subagent call, skill call, and write to a memory file. |
| **Reports** | An HTML report with charts and a plain-language summary, a Markdown note (works in an Obsidian vault), or a short text summary. Usage of every model, with tokens and list-price cost. `--detailed` adds an activity heatmap, sessions and the full task log. CSV and JSON export. |
| **Tracks model prices** | A catalogue with price history. A nightly check spots new models and price changes. |
| **Runs batch jobs** | An optional `claude -p` dispatcher runs queued jobs on a cost ladder with hard dollar caps. |
| **Recommends skills** | A catalogue of 50 skills, each checked on GitHub, with matches for what you need. Each entry shows what its descriptions add to every session, and how to install it. |
| **Lets you switch things off** | Every feature that costs tokens, network or disk has an on/off switch. |
| **Keeps your data private** | No prompts, project names or secrets in the ledger; notes are redacted. A test stops private data from entering the repository. |
| **Installs in one step** | `install.py` does the full setup, `--uninstall` reverses it. As a plugin, it sets itself up on first use. |
| **Uses a knowledge graph** | If the project has a [graphify](https://github.com/Graphify-Labs/graphify) graph, Claude queries it (with a token cap) before reading any files. |

## How it works

### 1. Routing: six levels

| Level | Signs | Runs on | Model / effort | Price vs Haiku |
|---|---|---|---|---|
| 1 Mechanical | search, read files, logs, extract data | `Explore` subagent | Haiku · low | 1× |
| 2 Simple edit | rename, formatting, boilerplate, exact spec | `quick` subagent | Haiku · low | 1× |
| 3 Well-scoped code | agreed plan, tests, contained refactor | main session or `builder` | Opus · medium (builder: Sonnet) | 20–40× |
| **4 Normal work (default)** | features, bug fixes, needs judgement | main session | **Opus · medium** | 40× |
| 5 Hard | unclear bug, security, concurrency, design | main session or `architect` | Opus · high | 40× + thinking |
| 6 Hardest | Opus high failed twice, deep reasoning | `deep` subagent | Fable · high | 80× |

Prices are list prices per token, relative to Haiku 5.5 with prompts under 100K tokens. Above 100K tokens, Haiku's price rises 5×, so Haiku work is kept small. Thinking tokens are billed as output, so higher effort costs more.

The main session's model is chosen once, at the start. Effort can change mid-session without breaking the cache on Opus 5.5 and later, so level 5 raises the effort and then lowers it again.

### 2. The control loop

![Token Warden control loop](docs/architecture.svg)

- **Sense**
  - The status-line script runs every 30 seconds. It writes `state.json` and adds a snapshot to the ledger. In the desktop app, which runs no custom status line, `usage_import.py` writes the same state from the app's `get_usage` data.
  - A hook logs every subagent call, skill call and memory-file write. The switch guard records each switch it blocks.
  - At report time, `savings.py` reads the token usage in Claude Code's own session transcripts (numbers only) to calculate the savings.
  - `task.py route` starts a timer, and `task.py log` records each finished task with its duration.
- **Record:** everything goes into one local SQLite ledger, `~/.claude/governor/ledger.db`.
- **Learn:** `retro.py` runs every night, together with the price check and the reports. It uses only SQL and costs no tokens. If the PC was off, the next session starts it in the background.
  - **Up at once:** if a route's success rate falls below 60%, its average quality falls below 3.5, or you rate it 2 or lower twice, it moves to the cheapest *proven* stronger option. If there is none, it moves to Opus medium.
  - **Down slowly:** a route moves to a cheaper model and effort only when that option has at least 10 runs, at least 80% success, average quality of at least 4, and no bad rating from you. It moves at most once a week.
- **Act:**
  - learned routes feed the next routing decision
  - the budget mode drives the advice hook and the switch guard
  - reports show everything, including the savings with and without the skill

### 3. Budget modes

| Mode | When | Behaviour |
|---|---|---|
| GREEN | both windows under 70% and both burn rates ≤ 1.1 | Normal work |
| AMBER | a window at 70% or more, or a burn rate above 1.1 | Delegate all reading, keep answers short, no architect, ask before Fable |
| RED | a window at 90% or more, the 5-hour burn rate above 1.5, or the weekly burn rate above 1.5 with at least 50% used | Finish the current task only, low effort, no Fable |

With a dollar budget set (`budget_usd`), the share spent and its pace count like a third window: AMBER at 70% or a pace above 1.1, RED at 90% or a pace above 1.5 with half spent. See [Pay-per-token and credit budgets](#pay-per-token-and-credit-budgets).

The burn rate is the percentage of a window used, divided by the share of that window's time that has passed. A value above 1 means you will hit the limit before the window resets.

Both windows have one. The weekly burn rate counts only once 20% of the week is used, and never treats less than a day as elapsed, so a busy Monday morning doesn't raise an alarm. Example: 45% used after 2 days is a burn rate of 1.6. That's AMBER, and `/token-warden status` says when the limit would be reached at that pace. The status line marks it as `7d 45% ↑1.6`, and the advice line names the reason, e.g. `Budget AMBER (weekly pace 1.6)`. Tasks at levels 3–6 are never downgraded to save budget. Claude finishes them carefully or suggests waiting for the reset.

**Where the numbers come from.** In the CLI the status line (`statusline.py`) writes `~/.claude/governor/state.json` on every refresh. The desktop app runs no custom status line, so there Claude calls the app's `get_usage` tool and pipes its JSON into `usage_import.py`: at the first routing decision of a session, on `/token-warden status`, and at most every 30 minutes, whenever `state.json` is missing or older than 10 minutes. The import writes the same state plus the plan, whether extra usage is on, and any per-model weekly windows (e.g. a separate Fable or Opus limit). A model whose own window is at 90% or more is named in the mode reason and avoided. On Pro with extra usage off, Fable isn't available, so level-6 tasks run on Opus at xhigh. `/token-warden status` shows which source wrote the state.

## Requirements

- [Claude Code](https://docs.claude.com/en/docs/claude-code) (CLI or desktop app)
- Python 3.8 or later (standard library only)
- Windows, macOS or Linux
- Optional:
  - the `claude` CLI, signed in (`claude auth login`), for the dispatcher and lesson proposals. Found on PATH or in `~/.local/bin`.
  - [graphify](https://github.com/Graphify-Labs/graphify)
  - [Obsidian](https://obsidian.md)

Usage-limit percentages appear in the status line only on Pro, Max and Ultra plans, starting with the first reply in a session.

## Install

```bash
# 1. Put the skill where Claude Code finds it
git clone https://github.com/stankovc96/token-warden ~/.claude/skills/token-warden

# 2. Run the full setup
python ~/.claude/skills/token-warden/scripts/install.py
```

Then restart Claude Code. To see first what it would change:

```bash
python ~/.claude/skills/token-warden/scripts/install.py --dry-run
```

### As a plugin (setup runs automatically)

```
/plugin marketplace add stankovc96/token-warden
/plugin install token-warden@token-warden
```

The plugin brings the skill. The first time a session starts after you install it, its `SessionStart` hook (`bootstrap.py`) runs the rest of the setup: the subagents, the status line, the hooks, the routing lines and the nightly job. It runs again after each plugin update. It then tells you once to restart Claude Code. The log is in `~/.claude/governor/install.log`. To do the setup yourself instead, create the empty file `~/.claude/governor/no-auto-setup` first.

The plugin install was tested end to end with Claude Code 2.1.351 on Windows. If the status line doesn't appear after the restart, run `install.py` as above.

Opus 5.6 and Sonnet 5.6 need Claude Code 2.1.354 or later. Run `claude update` if yours is older.

### Options

| Option | Effect |
|---|---|
| *(none)* | Full setup |
| `--dry-run` | Shows what would change and writes nothing |
| `--no-claude-md` | Leaves `~/.claude/CLAUDE.md` alone |
| `--no-schedule` | Doesn't register the Windows scheduled task. The session-start catch-up still runs the job. |
| `--no-agents` | Doesn't install the subagents |
| `--uninstall` | Removes everything the installer added; keeps your data |

Or install in phases, if you'd rather start small. Each phase is useful on its own.

| Phase | Command | Adds |
|---|---|---|
| 1. Measure | `install.py --phase measure` | Status line and ledger only. Run it alone for a few days. |
| 2. Agents | `install.py --phase agents` | The five subagents, the usage-tracking hook and the `CLAUDE.md` routing lines |
| 3. Everything | `install.py` (same as `--phase all`) | Advice hook, switch guard, compaction focus, test-output filter, session-start catch-up, nightly schedule |
| Defaults | add `--set-defaults` | Sets the main model to Opus, effort to medium, a 200K auto-compact window, idle compaction off and goal check-ins off. It does not push unrouted subagents to Haiku, because that would cost quality. **Optional:** leave it out to keep your own model and effort. |

How the installer handles your files:
- It **merges** `~/.claude/settings.json` and writes a timestamped backup first.
- Running it twice changes nothing the second time.
- It never overwrites an agent file you already have.

The installer adds these routing lines to `~/.claude/CLAUDE.md`, between `<!-- token-warden:start -->` and `<!-- token-warden:end -->` markers, so a later install can update them and `--uninstall` can remove them. If your file already has token-warden routing lines without the markers, it leaves them alone. Edit the lines to change the default model.

```markdown
# Model and effort routing (token-warden)
- Main session: Opus 5.6, medium effort. Output quality comes first; never trade it for savings.
- Goal: fewest tokens at maximum output quality; quality wins any conflict. Raise effort (high, then xhigh) only for a hard step and return to medium after; fast mode only for interactive work, switched on at session start (own cache, ~2x price); `/code-review ultra` only for large or risky changes.
- Before each non-trivial task, load the token-warden skill, rate the task's complexity with its table and pick model and effort, and say the choice in one line (e.g. `Routing: level 1 → Explore, Haiku 5.5 / low`): Haiku (Explore / quick subagents) only for mechanical work, Opus medium by default, Opus high for hard problems, Fable (deep subagent) only for the hardest. When unsure, take the higher level.
- After each finished task, log it with `python ~/.claude/governor/task.py log ...` (see the skill); record my verdict with `task.py rate-last` when I say a result was good or bad.
```

Restart Claude Code, then check that the hooks are registered with `/hooks`.

### The nightly job

The nightly job is `nightly.py`. It runs only the steps that are switched on. Up to three things can start it, and whichever comes first wins:

1. **Session-start catch-up** (every system, set up by the installer). When a Claude Code session starts, `catchup.py` checks when the job last finished. If that was more than 20 hours ago, it starts the job in the background and returns at once. It prints nothing, so it costs 0 tokens. Switch: `nightly_on_session_start`.
2. **The OS scheduler.** The Windows installer registers it. On macOS and Linux it's optional (cron).
3. **You**, any time: `python ~/.claude/governor/nightly.py`.

A lock file stops two runs at once. A crashed run's lock is ignored after 15 minutes.

**Windows** (the installer does this; Task Scheduler: daily at 03:00 and 10 minutes after you log in; a missed run starts as soon as the PC is on):

```powershell
powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\.claude\skills\token-warden\scripts\schedule_windows.ps1"
```

**macOS / Linux** (optional cron; the catch-up hook already covers missed nights):

```bash
0 3 * * * python3 ~/.claude/governor/nightly.py
@reboot  sleep 600 && python3 ~/.claude/governor/nightly.py
```

Pick a time outside your heaviest usage. The 5-hour window was reported to drain faster on weekdays from 05:00 to 11:00 PT.

**PC off at night?** Nothing is lost. The ledger only grows while you use Claude Code, so a missed night just means the next run learns from more data. The next session you start runs the missed job in the background. Running the learner twice is harmless: routes move down at most once a week.

## Usage

In Claude Code:

```
/token-warden status     # budget mode, windows, context, cache
/token-warden report     # summary + link to the full report
/token-warden models     # model prices, new models, price changes
/token-warden recommend <need>   # skills that fit a job, with install commands
/token-warden overhead   # what skills and plugins add to every session
/token-warden config     # feature switches
/token-warden advise     # routing advice for the current task
/token-warden review     # weekly review of statistics and lessons
```

From a terminal:

```bash
python ~/.claude/governor/status.py                    # budget at a glance
python ~/.claude/governor/report.py --open             # HTML report in the browser
python ~/.claude/governor/report.py --md ~/Vault/AI    # Markdown note (e.g. Obsidian)
python ~/.claude/governor/savings.py --days 30         # savings with and without the skill
python ~/.claude/governor/overhead.py                  # what skills and plugins add to every session
python ~/.claude/governor/retro.py --report            # statistics per task type × model/effort
python ~/.claude/governor/task.py route bugfix         # learned route for a task type
python ~/.claude/governor/task.py rate-last 2 --note "missed an edge case"
python ~/.claude/governor/dispatch.py --type docs --cwd ./repo "Update the README for the new flags"   # needs `claude auth login` once
```

Task types: `search, summary, extract, format, simple-edit, tests, implement, refactor, bugfix, hard-bug, design, deep-reasoning, docs, triage`.

### Which model is running?

| Where | What it shows | When |
|---|---|---|
| **The routing line in the chat** | Before each task Claude writes e.g. `Routing: level 1 → Explore, Haiku 5.5 / low`: the level, where it runs, the exact model version and the effort | Before every non-trivial task |
| **The subagent call in the transcript** | When work goes to a subagent, the call shows its name (Explore, quick, builder, architect, deep). Each one has a fixed model and effort. | While it runs |
| **The status line** | The main session's model, plus context, cache and budget | All the time (CLI; see Known limits) |
| **`/token-warden status`** | The model and budget mode; in the desktop app also the plan, extra usage and per-model weekly windows from `get_usage` | Any time |
| **`/token-warden report`** | "Usage by model" (tokens and list-price cost of every model, main session and subagents, from your transcripts), "Agents used", "Quality by model / effort" and "Speed by model / effort" | Afterwards |
| **`report.py --detailed`** | The task log: every task with its level, model, effort, quality and time | Afterwards |
| **`/model`, `/effort`** | The main session's current model and effort | Any time |

The main session stays on one model (Opus medium by default) and doesn't switch, because a switch rebuilds the cache. Other models run only inside subagents, so the routing line and the subagent call are where you see them.

## The report

`report.py` builds one page with a section menu, a plain-language summary at the top, charts, and the rarely
needed tables folded away. It shows:
- savings against an all-Opus setup, and the same work with and without the skill (see below)
- usage of every model: tokens and list-price cost from your session transcripts, tasks, spawns, dispatcher runs
- quality and success rate by model and effort
- each task type with its learned route
- which agents and skills were really used
- your memory files, with line counts, estimated tokens, and warnings when a file is cut off on load
- writes to memory files
- budget by day, and the 5-hour usage curve for the last 48 hours
- dispatcher spend and the nightly log

The page supports light and dark mode.

### Savings: with and without the skill

`savings.py` (also `status`, one line, and every report format, incl. `--json`) compares what the skill
changed with the same work on Opus 5.6 at medium, the default without the skill. Every number is calculated
in Python from data on your machine; a source with no data shows **not measured**, never a guess.

| Source | Data it uses | Calculation |
|---|---|---|
| Delegation | each subagent's transcript (tokens per message, model) | the subagent's tokens at its model's price vs the same tokens at Opus; Fable subagents count as a cost |
| Context kept out | each subagent's context growth and the main session's later turns | (growth − the answer it returned) written once to the Opus cache, plus re-read on every later main-session turn until the next compaction |
| Cache protection | model switches the switch guard blocked, with the context size | context × (new model's 1-hour cache-write price − cache-read price); a switch you allowed afterwards cancels one block |
| Dispatcher | each job's real cost | cost of the successful attempt × (Opus price ÷ its model's price) − everything the job cost |
| Escalations | escalated or failed tasks below Opus medium in your task log | minus the average Opus-priced subagent on that model: the work was done twice |
| Skill overhead | its description, routing block and SKILL.md sizes; the real `task.py` calls and their output | characters ÷ 3 = tokens, written once and re-read on every later turn; subtracted |

Limits, said plainly:
- The comparison prices the **same tokens** at Opus. It does not prove the same work would take as many
  tokens on Opus, and it cannot measure whether quality would differ (the task log's quality scores are the
  check on that).
- Only the skill's own subagents (Explore, quick, builder, architect, deep) count, and only since its first
  ledger entry: built-in agents such as web-fetch choose their model with or without the skill.
- List prices, not your bill. On a subscription the plan's limits matter more than dollars; the token figures
  show what Opus did not have to process.
- To stay fast, `~/.claude/governor/transcript_cache.json` keeps per transcript only numbers (byte offset,
  message ids, times, model, token counts) under a hash of the file's path, so a later run reads just the new
  lines. Delete it at any time.

### Startup overhead: skills and plugins

`overhead.py` (also a section in every report) shows what loads before you type anything:

- **Size:** the skill list Claude Code put into your latest session, read from its transcript; characters ÷ 3 = tokens, an **estimate**. With no transcript it uses the `SKILL.md` files on disk.
- **Use:** skill calls, slash commands and plugin MCP calls from your transcripts and the ledger in the last 30 days. The output states when each source starts: *no use recorded* is not *never used*.
- **MCP servers, system prompt and tools:** measured by the desktop app's `get_usage`, saved when `usage_import.py` runs; otherwise "not measured". Parts built into the app are marked as not removable.
- **The limit:** Claude Code shortens the skill list to fit a limit. When it does, removing a few skills mostly gives the others fuller descriptions; the total falls only once the rest fits. The output says so.

It never disables or uninstalls anything. Make plugin, skill and MCP changes before you start a new session.

### Detailed report

Add `--detailed` for the full picture. The nightly job always writes the detailed version.

```bash
python ~/.claude/governor/report.py --detailed --open     # HTML in the browser
python ~/.claude/governor/report.py --detailed --text     # short text (what Claude reads)
python ~/.claude/governor/report.py --detailed --md "D:/Vault/AI"   # Markdown / Obsidian note
python ~/.claude/governor/report.py --detailed --days 7 --out week.html
```

| Section | What it tells you |
|---|---|
| Tasks and quality per day | Charts and a table. Is quality steady, are you doing more or fewer tasks? |
| Quality by level | Whether each complexity level (1–6) gets good results on the model it runs on |
| Escalated, weak or failed | Where the first choice wasn't enough. Many rows for one task type mean its route should start higher. |
| Rated 2 or lower | Every poor result, with who rated it (you or Claude) and the note |
| Sessions | Start and end, model, peak context, list price, cache hit ratio, cold refreshes, tasks |
| When you work | A weekday × hour heatmap, plus tasks by hour. Useful for spotting heavy hours that drain the 5-hour window. |
| Cache by day | Hit ratio and cold refreshes. A low ratio means context is being rebuilt. |
| Time in budget mode | Share of time in GREEN, AMBER and RED |
| Corrections | Pushback words from your prompts. Only the word is stored. |
| Task log | Every task, newest first (up to 300) |

### Speed

Each task is timed from the routing decision (`task.py route`) to the logged result (`task.py log`). Dispatcher runs record their own duration. The report shows median, average, fastest and slowest time per model and effort, and `--detailed` adds speed by task type.

Speed is only reported. Routing still decides by quality and cost first. The times include tool calls and the time you take to reply, so compare tasks of the same type.

### Export the data

```bash
python ~/.claude/governor/report.py --csv ~/token-warden-data      # raw tables: tasks, snapshots, usage, corrections
python ~/.claude/governor/report.py --json ~/token-warden.json     # everything the report computed
```

The CSV files open in Excel. The JSON is for your own scripts or charts. Both accept `--days N`.

## Turn features on or off

Some users don't want graphify, the price check or Markdown reports. Everything that costs tokens, network or disk has a switch. The scripts read the switches on every run, so no restart is needed.

```bash
python ~/.claude/governor/config.py                          # list switches, state and cost
python ~/.claude/governor/config.py set graphify_first off
python ~/.claude/governor/config.py set markdown_report on
python ~/.claude/governor/config.py set obsidian_dir "D:/Vault/AI"
python ~/.claude/governor/config.py reset                    # back to defaults
```

| Switch | Default | Costs | What it does |
|---|---|---|---|
| `task_logging` | on | tokens: one short call per task | Logs each finished task. Learning needs this. |
| `route_lookup` | on | tokens: one short call per task | Checks the learned route before a task |
| `announce_routing` | on | tokens: one line per task | Prints `Routing: level … → …` |
| `graphify_first` | on | saves tokens; building a graph costs some | Queries the graphify graph before reading files |
| `skill_suggestions` | on | tokens: rare | Suggests a catalogue skill when a task clearly needs one |
| `ledger_snapshots` | on | disk: under ~100 MB a year | Budget snapshots for the report and calibration |
| `usage_tracking` | on | CPU: ~0.1 s per Write/Edit/agent call | Logs which agents and skills are used, and memory-file writes |
| `advice_hook` | on | tokens: one line, only in AMBER/RED | Budget advice. Off also silences the context warnings. |
| `context_warnings` | on | tokens: one line at 150K and at 200K | Context-size advice, repeated only after 50K more tokens. Needs `advice_hook`. |
| `cold_session_hold` | on | saves tokens; one extra send | Holds a message once when the cache has expired and the context is over 100K |
| `switch_guard` | on | none | Blocks costly mid-session model switches |
| `test_output_filter` | on | saves tokens | Keeps the last 100 lines of test output |
| `nightly_learning` | on | none (SQL only) | Learns the routes |
| `nightly_on_session_start` | on | none (starts in the background) | Runs a missed nightly job when a session starts |
| `price_check_fetch` | on | network: one GET a night | Checks for new models and price changes |
| `html_report` | on | disk | Writes `report.html` every night |
| `overhead_report` | on | CPU: a few seconds per report | Startup-overhead section in the reports. `overhead.py` itself always works. |
| `markdown_report` | off | disk | Writes a Markdown note into `obsidian_dir` every night |
| `lesson_proposals` | off | tokens: one Haiku run, up to $0.05 a night | Proposes candidate lessons (needs the `claude` CLI) |
| `catalog_refresh` | off | network: ~40 GitHub API calls a week | Updates star counts and activity in the skills catalogue |

Settings: `obsidian_dir` (the folder for the Markdown note), `snapshot_retention_days` (default 90), and the dollar budget: `budget_usd` (default off), `budget_period` (`day`, `week` or `month`; default `week`) and `budget_hard_stop` (default off). See [Pay-per-token and credit budgets](#pay-per-token-and-credit-budgets).

The nightly job (`nightly.py`) runs only the steps that are switched on. Hooks that are switched off exit at once.

## Large and cold sessions

**Cold-session hold.** The prompt cache lasts 1 hour on a subscription and 5 minutes with an API key. After that, the next message in a session writes the whole context to the cache again: about $2 at list price for 250K tokens on Opus, instead of $0.05 from a warm cache. When you come back to a session like that with more than 100K tokens, the hook holds your first message, sends nothing, and shows the estimated cost and two choices:

- **A new or separate task:** type `/clear`, then send your message. Claude Code doesn't put the text back in the input box, but the notice ends with your original message, so you can copy it.
- **You need the conversation:** send the same message again. It goes through, and there is no second hold until the next long break.

Never held: messages with images or files (they couldn't be recovered), slash commands, scheduled tasks, loops, notifications, messages from other sessions, `claude -p` runs, and anything that can't be told apart from those. If the app adds its own note to your message (for example when linked sessions are open), it goes through too. Any error lets the message through.

**Context warnings.** One light line at 150K tokens. At 200K the line gives the size and the approximate list-price cost per request, and asks Claude to finish the step and then offer a short handoff note (goal, state, files, next step) to paste after `/clear`. It comes back only after 50K more tokens.

Both read the context size from the end of the session's transcript, so they also work in the desktop app. The check adds about 20 ms to a message; a hold takes up to a second, once, on a very large transcript. Switches: `cold_session_hold`, `context_warnings`.

## Pay-per-token and credit budgets

For people who pay per token: an API key, usage credits or extra usage on Pro or Max, or a team budget. Set a dollar budget and the same GREEN / AMBER / RED budget mode works on dollars, so routing, the advice line and the reports work as before.

```bash
python ~/.claude/governor/config.py set budget_usd 50          # $50 per period; "off" removes it
python ~/.claude/governor/config.py set budget_period week     # day | week (from Monday) | month
python ~/.claude/governor/config.py set budget_hard_stop on    # optional: block tool calls once it is spent
```

- **What it measures:** per session, the increase of the session cost the CLI status line reports inside the period (a session that began earlier counts only from the period start), plus dispatcher runs. It is a **list-price estimate, not your bill**: discounts, batch pricing and anything outside Claude Code are not in it, and the desktop app reports no cost.
- **Mode:** AMBER at 70 % spent or a pace above 1.1, RED at 90 % spent or a pace above 1.5 with half spent. Pace is share spent ÷ share of the period elapsed (counted from 20 % spent, with at least 1/7 of the period elapsed). The reason reads like `budget $36 of $50 (pace 1.4)`. Plan limits still count when you also have them. No budget set: nothing changes.
- **Where you see it:** the status line (`budget $36/50`), `/token-warden status` (`budget: $36.00 of $50 this week, pace 1.4, at this pace reached Fri 14:00`), and the report (spend per day against the day's share of the budget, cost per successful task by model and effort).
- **Hard stop:** off by default. When on and the budget is spent, the PreToolUse hooks block Bash, Agent, Skill, Write and Edit calls with a one-line message saying how to raise the budget or turn the stop off. Commands that run `config.py` or `status.py` always pass. Read-only tools are not blocked.
- **The 5-minute cache:** API-key sessions keep the prompt cache for 5 minutes, not an hour. After a longer break the next turn re-reads the whole context at full price, so prefer `/clear` with a short handoff note over continuing a large cold session. When the status line shows an API-key session (no plan limits) with a cold cache and over 50K context, the advice line says so.

## Skill recommendations

`catalog/skills.json` lists **50 skills for design, coding and general work**. See the full table in [catalog/CATALOG.md](catalog/CATALOG.md).

How the list was made:
- **Sources:** GitHub search and four curated lists (travisvn, ComposioHQ and BehiSecc awesome-claude-skills; VoltAgent).
- **Checks on every repository, using the GitHub API:**
  - the repository exists and is not archived
  - it was updated recently
  - how many `SKILL.md` files it has
  - whether it ships a plugin manifest
- **What each entry gives:** category, keywords, install commands, and an estimate of how many tokens its descriptions add to every session.

| Category | Examples |
|---|---|
| Design | Frontend Design, UI/UX Pro Max, Unslop, Superdesign, Genjutsu, Theme Factory |
| Coding | Superpowers, graphify, Vercel Agent Skills, Birdview, Chisle, MCP Builder, Skill Creator |
| Testing & security | Webapp Testing, Playwright, VibeSec, Trail of Bits |
| Platforms | Android RE, REA, iOS Simulator, Flutter, AWS, Postgres, n8n |
| Docs & writing | Word, PDF, PowerPoint, Excel, Simplified Technical English, ZeroSlop |
| Research, business, meta | Scientific skills, Skill Seekers, PM and marketing skills, Deja Vu |

```bash
python ~/.claude/governor/recommend.py "I want a nicer UI for my Flutter app"
python ~/.claude/governor/recommend.py --list --category design
```

How recommendations work:
- The keyword match is only a first filter. Claude then picks the one to three skills that really fit and explains why.
- **Nothing is ever installed automatically.** Skills run with your permissions, so read a skill before you install it.
- **Watch the context cost.** Every installed skill's description loads into every session. A 73-skill bundle costs tokens in every session, even when you don't use it. For big bundles, copy just the one skill folder you need. For single Anthropic skills, the catalogue lists that command first.
- **Skills you already have are marked** `[installed]`.

What the research showed: the best skill repositories (Anthropic's `anthropics/skills` and `obra/superpowers`) ship as Claude Code **plugins**, with `.claude-plugin/` manifests. They also keep one skill per folder, keep each `SKILL.md` short with details in separate files, and include tests or CI. Token Warden follows the same layout. There are no mature skills yet for embedded or ESP32 work, so general coding skills and graphify cover it best.

## Effort, fast mode and deep review: when they pay off

The goal is **the best output for the fewest tokens**. Effort, fast mode and deep review can each improve the result or save your time. Used on everything, they double or triple the spend without a better result. This is when each one is worth it.

### Effort: low · medium · high · xhigh · max

Effort sets how much the model thinks before it answers. Thinking tokens are billed as **output** tokens, the expensive kind, and higher effort is slower. On Opus 5.5 and later, changing effort does **not** break the prompt cache, so you can raise it for one hard step and lower it again.

| Effort | Use it for | Don't use it for |
|---|---|---|
| **low** | Search, formatting, renames, boilerplate (levels 1–2) | Anything that needs judgement |
| **medium** | Normal feature and bug work. **The default.** | — |
| **high** | Unclear bugs, design, security, concurrency, firmware timing (level 5) | Routine work: it adds cost, not quality |
| **xhigh** | When `high` gave a weak result | A first attempt |
| **max** | Almost never. When `xhigh` failed, Fable (level 6) is usually the better next step. | Anything routine. It can spend a lot of tokens on one answer. |

How Token Warden applies this:
- The routing table picks the effort per level.
- After the hard step, effort goes back to `medium`.
- Automatic learning never goes past `opus/xhigh`. `max` and Fable are never chosen without you.

To change it yourself, type `/effort high` and later `/effort medium`.

### Fast mode

Fast mode is the same model with faster output, at about **2× the price** (Opus 5.5: $8 / $40 per million tokens instead of $4 / $20). The quality is the same.

**Not on Opus 5.6 yet:** on a subscription or API key, fast mode isn't generally available for Opus 5.6 (checked 2026-12-21). With fast mode on, new sessions start on Opus 5.5. If you pick Opus 5.6 yourself, it runs at standard speed even though `/fast` shows ON. For fast mode, run `/model claude-opus-5-5` at the start of a session.

| Worth it | Not worth it |
|---|---|
| Interactive work where you wait on every answer: live debugging, quick iterations, a demo | Long or background tasks, subagents, batch work |
| Plenty of budget left (GREEN) | AMBER or RED |

**Hidden cost:** fast mode keeps its **own prompt cache**. Switching it on or off mid-session resends your whole context at full price. At 300K context that's about 40 normal turns' worth. If you want it, turn it on **at the start of a session** and leave it on. Token Warden leaves it off by default.

### Deep code review (`/code-review ultra`)

A multi-agent review that runs in the cloud and is **billed separately**. Only you can start it; Claude can't.

| Worth it | Not worth it |
|---|---|
| A large or risky PR, security-sensitive code, a release | Small changes and everyday commits: `/code-review` at `low` to `high` is enough |

### Quick guide

| You want | Use |
|---|---|
| Normal work, best value | Opus · `medium` |
| A hard problem | Opus · `high`, then `xhigh` if needed |
| The hardest problem | Fable (level 6), before `max` |
| A faster answer now, with budget to spare | Fast mode, turned on at the start of the session |
| A check before a big merge | `/code-review ultra` |

## Model prices and new models

Prices, aliases and the date they were last checked live in one file, `scripts/models.json`, installed as `~/.claude/governor/models.json`.

- **New models.** Every night, `models.py check --fetch` reads Anthropic's public pricing page and reports any model name it hasn't seen before. This is one GET request, and nothing is sent. Any model id that appears in your sessions but isn't in the catalogue is flagged as well.
- **Price changes.** The same check compares every price with the page. A change shows up as a warning in the report. It is *not* applied automatically.
- **History.** After you confirm a change with `models.py set <alias> --input X --output Y`, the old price moves to the model's history. The report shows the history next to your list-price spend per week and model, so you can see how prices move between releases.
- **Adopting a new model.** Token Warden never sends work to a model the catalogue doesn't know. When a new release appears, review it, add it with `models.py set <alias> --name ... --id-prefix ... --input ... --output ...`, then update the routing table and agent files. Claude asks before doing this.

```bash
python ~/.claude/governor/models.py list           # prices, "vs Haiku" multiple, history
python ~/.claude/governor/models.py check --fetch  # compare with the pricing page now
```

## Integrations

- **graphify.** When `graphify-out/graph.json` exists in a project:
  - Claude and the Explore agent run `graphify query "<question>" --budget 1500` before reading files. If the command is missing, they read `graphify-out/GRAPH_REPORT.md` instead.
  - After many code changes, Claude refreshes the graph with `/graphify . --update`.
  - Claude only *suggests* building a graph, because building one costs tokens.
- **Obsidian.** `report.py --md <vault folder>` writes a note with YAML front matter and plain tables. graphify can also export a code graph as a vault (`/graphify . --obsidian`).

## What if…

| Situation | What happens |
|---|---|
| **The PC is off at night** | Nothing is lost. The ledger only grows while you use Claude Code. The next session you start runs the missed job in the background, and on Windows the scheduler also catches up 10 minutes after you log in. |
| **The scheduler and a session start the job at the same time** | A lock file lets only one run. The other exits at once. |
| **The status line doesn't run** (e.g. in the desktop app) | In the desktop app Claude imports `get_usage` instead (see Budget modes). Elsewhere the budget mode stays unknown, and hooks treat that as GREEN; the report warns "No status-line data". Check the `statusLine` setting. |
| **You use an API key, not a subscription** | There are no usage-limit percentages, so the budget mode stays GREEN. Routing, statistics and costs still work. |
| **Two Claude Code sessions at once** | The budget mode applies to your whole account, so both sessions share it. Context warnings and the cold-session hold read each session's own transcript; the switch guard acts only on the session that wrote `state.json`. |
| **Fable isn't on your plan, or its limit is reached** | Level 6 runs on Opus at `xhigh` instead, and that's what gets logged. Automatic learning never moves a route to Fable. |
| **You return to a large session after a long break** | Your first message is held once with the estimated cost; send it again to continue, or `/clear`. See [Large and cold sessions](#large-and-cold-sessions). |
| **The "session" or "weekly" limit is hit** | It covers every model, so switching won't help. Claude stops, says when the window resets, and notes where the task stands. |
| **The "Opus" or "Sonnet" limit is hit** | Another model family can continue. Claude asks first for level 3–5 work. |
| **Claude forgets to log tasks** | The report warns "No tasks were logged". Check the routing lines in `CLAUDE.md`. |
| **You never rate results** | Learning uses Claude's own quality check. The report reminds you after 20 unrated tasks. |
| **A learned route starts giving weak results** | It moves up at the next nightly run. Two bad ratings from you are enough. |
| **`policy.json` gets corrupted** | It's moved aside as `policy.json.corrupt-<time>`, and the routes are relearned from the ledger. |
| **The ledger grows** | Budget snapshots older than 90 days are deleted every night. Task statistics are kept. |
| **The ledger is busy** (several sessions plus the nightly job) | SQLite waits up to 10 seconds for a lock. Hooks never block your work. |
| **A test fails behind the output filter** | The filter keeps the test runner's exit code (`pipefail`), so a failure is still reported as a failure. |
| **Anthropic changes prices or releases a model** | The nightly check flags it, and the report shows a warning. Nothing changes until you confirm. |
| **Python moves or is upgraded** | Hooks call `python` from your PATH. The scheduled task stores a full path, so run `schedule_windows.ps1` again. |
| **You don't want graphify, Obsidian, the price check or suggestions** | Switch them off with `config.py set <switch> off`. They stop at once, with no restart needed. See [Turn features on or off](#turn-features-on-or-off). |
| **A script errors** | Hooks fail open: Claude Code carries on, and the error appears in the hook output. |

## What gets installed

| Path | What |
|---|---|
| `~/.claude/skills/token-warden/` | This repository: the skill and its sources |
| `~/.claude/governor/` | Installed scripts, `ledger.db`, `state.json`, `policy.json`, `config.json`, `models.json`, `skills_catalog.json`, `report.html`, `retro.log`, `transcript_cache.json` (token counts only, for the savings), `context_notes.json`, `startup_categories.json` |
| `~/.claude/agents/` | `Explore.md` (Haiku), `quick.md` (Haiku), `builder.md` (Sonnet), `architect.md` (Opus, read-only), `deep.md` (Fable). A later install updates a file only if you haven't changed it; your own edits are kept. |
| `~/.claude/settings.json` | `statusLine`, plus the hooks for the phases you chose (including `SessionStart` → `catchup.py`) |
| `~/.claude/CLAUDE.md` | The routing lines, between `token-warden` markers |
| Task Scheduler (Windows) | "Token Warden nightly" |

A user agent named `Explore` replaces Claude Code's built-in Explore agent, which runs on Opus on subscription plans. This one change saves the most.

## Privacy and safety

- **Nothing leaves your machine.** The only network traffic is:
  - the dispatcher's own `claude -p` runs
  - the nightly price check, which reads Anthropic's public pricing page
  - the optional catalogue refresh, which reads public GitHub repository data

  None of these send your data anywhere.
- **No personal data in the ledger.** Everything stays in `~/.claude/governor` on your machine, and even there the skill keeps as little as possible:

  | Data | What is stored |
  |---|---|
  | Your prompts | Never. The correction detector keeps only the matched word ("no", "wrong"). |
  | Subagent tasks and skill arguments | Never. Only the agent or skill name, model and effort. |
  | Memory-file writes | The kind of file, such as `project memory #a1b2c3`, with a short hash instead of the project's name |
  | Task notes and dispatcher results | Short (120 characters). Before saving, the text is redacted: keys and tokens, passwords, e-mail addresses, file paths and IP addresses are replaced with `[secret]`, `[email]`, `[path]` and `[ip]`. |
  | Status line | Numbers only (percentages, context size, cost, cache), the model id and a random session id |
  | Blocked model switches | The target model and the context size |
  | Transcript usage (savings) | Read from Claude Code's own transcripts at report time; the cache keeps only token counts, times, models and message ids under a hashed path, never message text |
  | Context warnings and holds | The context size and time of the last warning or hold, under a hash of the session id |
  | Startup overhead | Token counts of the app's own categories (such as "MCP tools"). Skill and plugin names are printed in the report, not stored in the ledger. |

  The installer and the nightly job also clean any older entries the same way.
- **Reports show labels, not project names.** Memory files appear as labels by default. `report.py --show-paths` shows the real paths, for your own use only. Exports (`--md`, `--csv`, `--json`) go only to a folder you name.
- **Nothing private reaches the repository.** `.gitignore` covers the ledger, reports, exports, config and backups. A test fails, in CI too, if any tracked file contains a personal path, an e-mail address or an access token.
- **Budgets are never loosened automatically.** Learned routes move toward cheaper models only on evidence. Fable is never used in RED.
- **Lessons are treated as code.**
  - The optional `retro.py --propose` reads only aggregates and short failure summaries.
  - Its suggestions are candidates until confirmed.
  - Lessons are never written to `CLAUDE.md` automatically. The installer adds only its own marked routing block, and `--no-claude-md` skips even that.
- **Hooks fail open.** A sensor or logging hook that errors never blocks your work.

## Uninstall

```bash
python ~/.claude/skills/token-warden/scripts/install.py --uninstall
```

The uninstaller removes:
- the status line and every Token Warden hook from `settings.json` (with a backup first)
- the marked routing block from `CLAUDE.md`
- the Windows scheduled task
- any agents you haven't changed

It keeps your data in `~/.claude/governor` (the ledger, reports and switches). To remove everything, also delete that folder and the skill:

```bash
rm -rf ~/.claude/governor ~/.claude/skills/token-warden
```

Installed as a plugin? Run the same `--uninstall` before `/plugin uninstall token-warden`. Otherwise the hooks the plugin set up stay in `settings.json`.

## Testing

```bash
python tests/smoke_test.py                  # everything: one result with the number of checks
python tests/smoke_test.py --group budget   # one group while you work on it
gh run watch <id> --exit-status             # after a push: wait for CI and get its result
```

The checks run in independent groups, several at a time, each with its own home folder. On a 4-core Windows PC that takes about 10 seconds instead of 20. A failed check, or a group that stops early, makes the command exit with an error. `--jobs 1` runs one group after the other.

The test runs every script against a throwaway home folder. Your real `~/.claude` is never touched. It covers:
- budget modes and the hooks
- usage tracking
- task logging and ratings
- route learning, both upward and downward, and that it never moves a route to Fable on its own
- the what-if cases: a failing test behind the filter, two sessions at once, a corrupt `policy.json`, an unknown model id
- feature switches (a feature switched off really stops), the nightly plan, and skill recommendations
- the full install (every hook, the `CLAUDE.md` block written once), the session-start catch-up and its lock, the plugin bootstrap, and `--uninstall`

Tests never register a real scheduled task. The `TOKEN_WARDEN_NO_SCHEDULE` environment variable makes the installer skip the scheduler.

GitHub Actions runs the same test on Linux, Windows and macOS on every push.
- HTML and Markdown reports
- the installer's merge, including running it twice

## Known limits

- Prices, plan limits and model facts reflect Anthropic's published information as of December 2026. Check [the pricing page](https://docs.claude.com/en/docs/about-claude/pricing) before you rely on the numbers.
- Anthropic doesn't publish how each model counts against plan limits. You can measure it from your own ledger.
- It isn't confirmed whether `PreModelSwitch` fires on `opusplan`'s automatic plan-mode switches.
- `--max-budget-usd` in the dispatcher and the dollar budget (`budget_usd`) are list-price estimates, not your bill. The budget sees only CLI sessions with the status line and dispatcher runs.
- The quality score is Claude's own check unless you rate the task. Your ratings make the statistics much more reliable.
- Task times run from the routing decision to the log, so they include tool calls and the time you take to reply. Compare tasks of the same type.
- The Claude Code desktop app doesn't run custom status lines, but the budget mode works there: it comes from the app's `get_usage` tool through `usage_import.py`. It is refreshed only when Claude calls it (session start, `status`, at most every 30 minutes), so it can lag behind, and it has no cost or cache numbers, so the dollar budget sees only dispatcher runs there. Savings and usage by model work in both, because they come from the session transcripts. The CLI still uses the status line.
- The savings compare the same tokens at Opus prices. They can't show whether the same work would take as many tokens on Opus, or whether quality would differ; the task log's quality scores are the check on that.
- The dispatcher needs the CLI's own sign-in: a program started from a Claude desktop-app session can't use the app's sign-in. Run it from your own terminal, or for unattended runs use `claude setup-token` and set `CLAUDE_CODE_OAUTH_TOKEN`.

## Repository layout

```
SKILL.md                 the skill Claude loads: routing table and core rules (~1,700 tokens)
subagents/               Explore, quick, builder, architect, deep (copied to ~/.claude/agents;
                         not named agents/, so a plugin doesn't load them a second time)
scripts/                 statusline, hooks, task log, retro learner, report, savings, dispatcher, installer
reference/               loaded only when needed: sub-commands, detailed rules, design notes,
                         operations (install, dispatcher, learning, models), learning-loop spec
catalog/                 skills catalogue (skills.json) and its readable table (CATALOG.md)
tools/                   rebuild the catalogue from GitHub (fetch_meta.py, build_catalog.py, catalog_md.py)
.claude-plugin/          plugin and marketplace manifests
hooks/                   plugin hook: first-run setup (bootstrap.py)
docs/                    diagrams
tests/smoke_test.py      end-to-end test in a throwaway home folder
```

## Contributing and security

Bug reports and pull requests are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). Report security problems privately, as described in [SECURITY.md](SECURITY.md).

## Changelog

See [CHANGELOG.md](CHANGELOG.md).

## License

[MIT](LICENSE). The skills listed in `catalog/` belong to their authors and keep their own licences; the catalogue only links to them.

## Status

Version 0.7.2, an early release: it works and is tested on Windows, Linux and macOS, but it has had little real-world use so far. See [CHANGELOG.md](CHANGELOG.md).

Token Warden is an independent project. It is not affiliated with or endorsed by Anthropic.
