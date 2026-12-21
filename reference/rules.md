# Rules in detail

SKILL.md holds what every task needs. Load this file when one of these situations comes up.

## When things go wrong

- **Fable unavailable** (plan without it, e.g. Pro with extra usage off; Fable in `avoid_models`; "Fable limit" reached, unknown alias): run the task on Opus at `xhigh` in the main session, say so in one line, and log what actually ran.
- **"Session" or "weekly" limit reached**: it covers every model, so switching won't help. Stop, tell the user when the window resets (`status.py`), and leave a short note of where the task stands.
- **"Opus limit" or "Sonnet limit" reached**: another model family can continue; ask the user before moving level 3–5 work to it.
- **Governor not installed** (`~/.claude/governor/task.py` missing): route by the table anyway, skip logging, and mention once that `/token-warden install` enables statistics.
- **Unknown model** (a check or the status line shows a model id `models.json` doesn't know): tell the user; don't route work to it until the catalogue and table are updated with their OK.
- **Hook or script error**: hooks fail open; don't retry in a loop — mention it once and carry on.

## Model and effort details

- Keep Haiku requests under 100K tokens (above that its price rises 5×): give it a narrow question, split big reads.
- **Main-session effort:** changing effort does not break the cache on Opus/Sonnet 5.5 and later, Haiku 5.5 and Fable 5.1 and later. For level 5 raise it, and lower it back to medium when the hard part is done. If a tool to set session effort is available (e.g. `set_session_effort`), use it; otherwise tell the user in one line to run `/effort high` (or `/effort medium`).
- **Fable** costs 2× Opus. On Max it can use at most half of the weekly limit; on Pro it is billed from usage credits.
- In AMBER/RED, push only levels 1–2 to Haiku more eagerly. Do not downgrade levels 3–6: finish carefully or suggest waiting for the reset.
- Queueable batch work (doc passes, test writing, log triage, mechanical refactors) can go to the **Dispatcher** (`claude -p` cost ladder), off-peak. See [operations.md](operations.md).

## Parallel work

- **Batch calls (saves tokens and time).** Every extra request re-reads the whole context. Put independent reads, searches and commands in one message. Chain shell steps that depend on each other in one call that stops at the first failure (`a && b && c`; Windows PowerShell 5.1: `a; if ($?) { b }`).
- **Keep in sequence:** steps that need an earlier result, work on the same files, and small tasks. Run nothing next to a performance measurement.
- **Fan-out (saves time, usually not tokens).** 2–4 Explore agents at once only for separate areas that each need a lot of reading; otherwise one, or none. The budget mode limits it: GREEN 2–4, AMBER one at a time, RED none unless the current task needs it (then one Explore).
- **One writer per file.** Builders run in parallel only when their files don't overlap; name each one's files in its brief. Then check the combined result once in the main session.
- **What it costs:** each agent loads its own context, and all agents and sessions share the same usage limits. A full session costs the most, so use one only for a task of its own that the user wants to run separately.
- **Waiting:** wait for the result, not a fixed time. CI: `gh run watch <id> --exit-status`. Run a test suite once and take both the result and the count from that run.

## Statistics in detail

- Task types: search, summary, extract, format, simple-edit, tests, implement, refactor, bugfix, hard-bug, design, deep-reasoning, docs, triage.
- A learned route replaces the table's model/effort for that task type, **but only upward-safe**: if this particular task is harder than usual, use the higher level anyway.
- `task.py route` also starts the task's timer. If `route_lookup` is off, run `task.py start <task_type>` instead, so speed is still measured. `task.py log` stores the seconds; add `--seconds N` only if you know a better figure.
- Log the model/effort that **produced** the result. If you escalated, log the failed attempt (`escalated`) and the final one separately.
- Quality must rest on evidence (tests, build, the user's reaction), not on confidence: 5 right first time · 4 small fixes · 3 needed rework · 2 mostly wrong · 1 unusable.
- Notes: at most 15 words, no secrets, names or paths (they are redacted anyway).
- Skip logging for pure conversation and one-line answers.
- `retro.py` turns the log into routes (quality first): a route **moves up at once** when success < 60 %, average quality < 3.5, or the user rated it ≤ 2 twice; it **moves down** only to a cheaper model/effort that has ≥ 10 runs with ≥ 80 % success, average quality ≥ 4 and no bad user rating, at most once per week. `retro.py --report` shows the table.

## Suggesting skills (switch `skill_suggestions`)

Only when a task clearly needs a capability no installed skill covers (e.g. the user starts on slides, PDFs, a security audit), run `recommend.py "<task>" --top 3 --json` once and mention at most one match in one line with its install command. Never more than once per topic per session; never install it yourself.

## Knowledge graph first (graphify, switch `graphify_first`)

If the project has `graphify-out/graph.json` in its root, codebase questions ("where is X", "what calls Y", "how does A reach B", architecture) go to the graph **before** any file reading:

- `graphify query "<question>" --budget 1500` (BFS, broad) or `--dfs` (trace one path). The budget caps the answer's tokens.
- If the `graphify` command is missing, read `graphify-out/GRAPH_REPORT.md` instead.
- Read files only to confirm or to edit; cite `source_location` from the graph.
- After many code changes, refresh with `/graphify . --update`. Never run a full rebuild without the user asking: extraction itself costs tokens.
- For a large repo the user works on often and that has no graph yet, suggest building one once (`/graphify .`); do not build it on your own.
- Log graph lookups as task type `search` at level 1 with the model that ran them.

## Cache rules

- With 300K context on Opus, a model switch costs ≈ 40 cached turns.
- Breaks the cache: switching model, toggling fast mode, adding/removing an up-front MCP server, compaction, upgrading Claude Code, skill `model:` frontmatter (breaks it twice).
- Safe: editing files or CLAUDE.md, changing effort (current models), permission mode, output style, invoking skills, spawning subagents, `/rewind`.
- Fast mode has its own cache and higher prices — leave it off when cost matters.
- With an API key the main session's cache lasts 5 minutes, not 1 hour: a break over 5 minutes makes the next turn re-read the context at full price. Prefer `/clear` with a short handoff note over continuing a large cold session.

## Context hygiene

- Context warnings come from `advice.py`: a light line at 150K, and at 200K an instruction to offer a handoff note. Finish the current step first; write the note (goal, state, files, next step; ≤ 15 lines) only when the user accepts.
- A large session whose cache has expired holds the user's first message once (`cold_session_hold`). If they send it again, they chose to continue: don't argue, just work.
- Suggest `/clear` between unrelated tasks (free). Suggest `/compact focus on <X>` at a natural break once context passes ~150K (`/compact` itself is one large request); prefer `/clear` with a short handoff note when the next part needs little of the history.
- Never paste whole files or long logs into the main context; delegate or `tail`.
- Ask for specifics (file, function, test to verify) instead of scanning the codebase widely.
- Background turns (prompt suggestions, idle compaction, `/loop`, goal check-ins) re-send the full context: recommend turning them off.
