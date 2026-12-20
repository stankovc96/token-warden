#!/usr/bin/env python3
"""Feature switches for Token Warden. Everything that costs tokens, network or disk can be turned off.

  config.py                       show all switches with what each one costs
  config.py --brief               one line: the switches that are off (cheap for Claude to read)
  config.py set graphify_first off
  config.py set obsidian_dir "D:/Vault/AI"
  config.py set budget_usd 50     dollar budget for pay-per-token use (off = no budget)
  config.py reset                 back to defaults

Stored in ~/.claude/governor/config.json. Scripts read it on every run; no restart needed.
"""
import json, pathlib, sys

HOME = pathlib.Path.home() / ".claude" / "governor"
CONFIG = HOME / "config.json"

# name: (default, costs, what it does)
FEATURES = {
    "task_logging":          (True,  "tokens: one short call per task",       "Claude logs each finished task (model, effort, quality) for learning"),
    "route_lookup":          (True,  "tokens: one short call per task",       "Claude checks the learned route before a task"),
    "announce_routing":      (True,  "tokens: one line per task",             "Claude states the chosen level, model and effort"),
    "graphify_first":        (True,  "saves tokens; graph build costs some",  "use a graphify knowledge graph before reading files, when one exists"),
    "skill_suggestions":     (True,  "tokens: rare, one short call",          "Claude may suggest a catalogue skill when a task clearly needs one"),
    "ledger_snapshots":      (True,  "disk: ~100 MB/year at most",            "status line records budget snapshots in the ledger"),
    "usage_tracking":        (True,  "CPU: ~0.1 s per Write/Edit/agent call", "hook logs agents, skills and memory-file writes"),
    "advice_hook":           (True,  "tokens: one line, only in AMBER/RED",   "budget advice added to your prompt"),
    "context_warnings":      (True,  "tokens: one line at 150K and 200K",     "context-size advice, repeated only after 50K more (needs advice_hook)"),
    "cold_session_hold":     (True,  "saves tokens; one extra send",          "hold a message once when the cache has expired and context is over 100K"),
    "switch_guard":          (True,  "none",                                  "block costly mid-session model switches"),
    "test_output_filter":    (True,  "saves tokens",                          "keep only the last 100 lines of test output"),
    "nightly_learning":      (True,  "none (SQL only)",                       "nightly route learning from the ledger"),
    "nightly_on_session_start": (True, "none (starts it in the background)",  "run a missed nightly job when a session starts (PC was off at night)"),
    "price_check_fetch":     (True,  "network: one GET per night",            "nightly check of Anthropic's pricing page for new models and price changes"),
    "html_report":           (True,  "disk: one small file",                  "nightly report.html"),
    "overhead_report":       (True,  "CPU: a few seconds per report",         "startup overhead section: what skills and plugins add to every session"),
    "markdown_report":       (False, "disk: one small file",                  "nightly Markdown note into obsidian_dir (e.g. an Obsidian vault)"),
    "lesson_proposals":      (False, "tokens: one Haiku run, max $0.05/night", "nightly AI-written lesson candidates (needs the claude CLI)"),
    "catalog_refresh":       (False, "network: ~40 GitHub API calls",         "refresh stars and activity in the skills catalogue (weekly when nightly)"),
}
SETTINGS = {
    "obsidian_dir": ("", "folder for the Markdown report (e.g. your Obsidian vault)"),
    "snapshot_retention_days": (90, "days of budget snapshots to keep"),
    "budget_usd": (None, "dollar budget per period for API-key / usage-credit use (list-price estimate); off = none"),
    "budget_period": ("week", "budget period: day | week | month"),
    "budget_hard_stop": (False, "on: block tool calls once spend reaches budget_usd (config.py stays allowed)"),
}
PERIODS = ("day", "week", "month")
TRUE, FALSE = {"on", "true", "1", "yes"}, {"off", "false", "0", "no"}


def load():
    try:
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    except Exception:
        return {}


def get(name):
    c = load()
    if name in FEATURES:
        return bool(c.get(name, FEATURES[name][0]))
    if name in SETTINGS:
        return c.get(name, SETTINGS[name][0])
    raise KeyError(name)


def save(c):
    HOME.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG.with_suffix(".tmp")
    tmp.write_text(json.dumps(c, indent=1), encoding="utf-8")
    tmp.replace(CONFIG)


def main(argv):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if not argv:
        print(f"{'switch':<22}{'state':<7}{'costs':<42}what it does")
        for k, (d, cost, what) in FEATURES.items():
            print(f"{k:<22}{'on' if get(k) else 'off':<7}{cost:<42}{what}")
        for k, (d, what) in SETTINGS.items():
            v = get(k)
            v = ("on" if v else "off") if isinstance(v, bool) else "off" if v is None else str(v)
            print(f"{k:<22}{v or '-':<7}  {what}")
        print(f"\nchange: config.py set <switch> on|off   (file: {CONFIG})")
        return
    if argv[0] == "--brief":
        off = [k for k in FEATURES if not get(k)]
        print("token-warden off: " + (", ".join(off) if off else "nothing"))
        return
    if argv[0] == "reset":
        save({}); print("defaults restored"); return
    if argv[0] == "set" and len(argv) == 3:
        k, v = argv[1], argv[2]
        c = load()
        if k in FEATURES:
            if v.lower() not in TRUE | FALSE:
                sys.exit("use on or off")
            c[k] = v.lower() in TRUE
        elif k == "budget_usd":
            if v.lower() in FALSE | {"none"}:
                c[k] = None
            else:
                try:
                    c[k] = float(v.lstrip("$"))
                except ValueError:
                    sys.exit("use a dollar amount such as 50, or off")
                if c[k] <= 0:
                    sys.exit("the budget must be above 0 (or off)")
        elif k == "budget_period":
            if v.lower() not in PERIODS:
                sys.exit("use day, week or month")
            c[k] = v.lower()
        elif k == "budget_hard_stop":
            if v.lower() not in TRUE | FALSE:
                sys.exit("use on or off")
            c[k] = v.lower() in TRUE
        elif k in SETTINGS:
            c[k] = int(v) if isinstance(SETTINGS[k][0], int) else v
        else:
            sys.exit(f"unknown switch {k!r}; run config.py to list them")
        save(c)
        print(f"{k} = {'off' if c[k] is None else c[k] if not isinstance(c[k], bool) else ('on' if c[k] else 'off')}")
        return
    sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
