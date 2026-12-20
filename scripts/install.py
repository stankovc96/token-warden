#!/usr/bin/env python3
"""Install Token Warden into ~/.claude. The default is the full setup in one step.

  install.py                           full setup: scripts, agents, status line, all hooks (incl. the
                                       session-start catch-up), routing lines in CLAUDE.md, nightly schedule
  install.py --dry-run                 show what would change
  install.py --phase measure           status line + ledger only
  install.py --phase agents            + subagents, usage hook, CLAUDE.md routing lines
  install.py --no-claude-md            don't touch ~/.claude/CLAUDE.md
  install.py --no-schedule             don't register the Windows scheduled task
  install.py --no-agents               don't install the subagents
  install.py --set-defaults            also set model=opus, effortLevel=medium, autoCompactWindow=200000,
                                       idleCompaction=false, goal check-ins off
  install.py --uninstall               remove hooks, status line, CLAUDE.md block, scheduled task and
                                       unchanged agents; keeps your data in ~/.claude/governor

settings.json and CLAUDE.md are merged, never replaced; a timestamped backup is written first.
"""
import argparse, hashlib, json, re, os, pathlib, shutil, subprocess, sys, time

SKILL = pathlib.Path(__file__).resolve().parent.parent
CLAUDE = pathlib.Path.home() / ".claude"
GOV = CLAUDE / "governor"
AGENTS = CLAUDE / "agents"
SETTINGS = CLAUDE / "settings.json"
CLAUDE_MD = CLAUDE / "CLAUDE.md"
SCHEDULER = SKILL / "scripts" / "schedule_windows.ps1"
MD_START, MD_END = "<!-- token-warden:start -->", "<!-- token-warden:end -->"
SUBAGENTS = SKILL / "subagents"  # not "agents/": a plugin would load that folder a second time, namespaced
INSTALLED_AGENTS = GOV / "agents_installed.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def ours(name, dst):
    """True when dst is an agent file this installer wrote and the user has not changed since."""
    try:
        known = set(json.loads((SKILL / "scripts" / "agent_versions.json").read_text(encoding="utf-8")).get(name, []))
    except Exception:
        known = set()
    try:
        known.add(json.loads(INSTALLED_AGENTS.read_text(encoding="utf-8")).get(name))
    except Exception:
        pass
    return sha(dst) in known
PY = "python" if os.name == "nt" else "python3"
SCRIPTS = ["ledger.py", "statusline.py", "usage_import.py", "status.py", "advice.py", "switch_guard.py",
           "filter_test_output.py", "dispatch.py", "retro.py", "task.py", "track_usage.py", "report.py", "savings.py", "session_ctx.py", "overhead.py", "models.py", "config.py", "nightly.py", "recommend.py", "catchup.py", "compact-focus.txt"]
CLAUDE_MD_LINES = """\
# Model and effort routing (token-warden)
- Main session: Opus 5.5, medium effort. Output quality comes first; never trade it for savings.
- Goal: fewest tokens at maximum output quality; quality wins any conflict. Raise effort (high, then xhigh) only for a hard step and return to medium after; fast mode only for interactive work, switched on at session start (own cache, ~2x price); `/code-review ultra` only for large or risky changes.
- Before each non-trivial task, rate its complexity with the token-warden skill's table, pick model and effort, and say the choice in one line with the exact model version and effort (e.g. `Routing: level 5 → main session, Opus 5.5 / high`): Haiku (Explore / quick subagents) only for mechanical work, Opus medium by default, Opus high for hard problems, Fable (deep subagent) only for the hardest. When unsure, take the higher level.
- After each finished task, log it with `python ~/.claude/governor/task.py log ...` (see the skill); record my verdict with `task.py rate-last` when I say a result was good or bad."""


def cmd(script):
    return f'{PY} "{(GOV / script).as_posix()}"'


def hook(event, command, matcher=None):
    h = {"hooks": [{"type": "command", "command": command}]}
    if matcher:
        h = {"matcher": matcher, **h}
    return event, h


def version():
    try:
        return json.loads((SKILL / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    except Exception:
        return "dev"


def backup(path):
    if path.exists():
        bak = path.with_name(f"{path.name}.bak-{time.strftime('%Y%m%d-%H%M%S')}")
        shutil.copy2(path, bak)
        print(f"backup: {bak}")


def claude_md(say, dry, remove=False):
    """Add (or remove) the routing block in ~/.claude/CLAUDE.md, between markers so it can be updated."""
    text = CLAUDE_MD.read_text(encoding="utf-8") if CLAUDE_MD.exists() else ""
    block = f"{MD_START}\n{CLAUDE_MD_LINES}\n{MD_END}"
    if MD_START in text and MD_END in text:
        head, rest = text.split(MD_START, 1)
        new = head.rstrip("\n") + ("" if remove else ("\n\n" if head.strip() else "") + block) + rest.split(MD_END, 1)[1]
    elif remove:
        return
    elif "routing (token-warden)" in text:
        say(f"keep {CLAUDE_MD} (already has token-warden routing lines without markers)")
        return
    else:
        new = (text.rstrip("\n") + "\n\n" if text.strip() else "") + block + "\n"
    if new == text:
        return
    say(("remove routing block from " if remove else "write routing block to ") + str(CLAUDE_MD))
    if not dry:
        backup(CLAUDE_MD)
        CLAUDE_MD.parent.mkdir(parents=True, exist_ok=True)
        CLAUDE_MD.write_text(new, encoding="utf-8")


def schedule(say, dry, remove=False):
    if os.environ.get("TOKEN_WARDEN_NO_SCHEDULE"):  # tests and CI: never touch the machine's scheduler
        say("skip scheduler (TOKEN_WARDEN_NO_SCHEDULE is set)")
        return
    if os.name != "nt":
        if not remove:
            say("no OS scheduler set up: the session-start catch-up runs the nightly job (see README for cron)")
        return
    say(("remove" if remove else "register") + " Windows scheduled task 'Token Warden nightly'")
    if not dry:
        args = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCHEDULER)] + (["-Remove"] if remove else [])
        p = subprocess.run(args, capture_output=True, text=True)
        print((p.stdout or p.stderr).strip() or f"scheduler exit {p.returncode}")


def uninstall(a, say):
    if SETTINGS.exists():
        s = json.loads(SETTINGS.read_text(encoding="utf-8"))
        before = json.dumps(s, sort_keys=True)
        if "governor" in json.dumps(s.get("statusLine", "")):
            s.pop("statusLine"); say("remove statusLine")
        for event, lst in list(s.get("hooks", {}).items()):
            keep = [h for h in lst if "governor" not in json.dumps(h)]
            if len(keep) != len(lst):
                say(f"remove hook {event}")
            if keep:
                s["hooks"][event] = keep
            else:
                del s["hooks"][event]
        if json.dumps(s, sort_keys=True) != before and not a.dry_run:
            backup(SETTINGS)
            SETTINGS.write_text(json.dumps(s, indent=2), encoding="utf-8")
    claude_md(say, a.dry_run, remove=True)
    for f in sorted(SUBAGENTS.glob("*.md")):
        dst = AGENTS / f.name
        if dst.exists():
            if sha(f) == sha(dst) or ours(f.name, dst):
                say(f"remove {dst}")
                if not a.dry_run:
                    dst.unlink()
            else:
                say(f"keep {dst} (you changed it)")
    if not a.no_schedule:
        schedule(say, a.dry_run, remove=True)
    print(f"\nYour data stays in {GOV} (ledger, reports, config). Delete that folder to remove it too.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--phase", choices=["measure", "agents", "all"], default="all")
    ap.add_argument("--set-defaults", action="store_true")
    ap.add_argument("--no-claude-md", action="store_true")
    ap.add_argument("--no-schedule", action="store_true")
    ap.add_argument("--no-agents", action="store_true")
    ap.add_argument("--uninstall", action="store_true")
    a = ap.parse_args()
    say = (lambda s: print("[dry-run] " + s)) if a.dry_run else print
    if a.uninstall:
        return uninstall(a, say)

    # files
    for f in SCRIPTS:
        say(f"copy scripts/{f} -> {GOV / f}")
        if not a.dry_run:
            GOV.mkdir(parents=True, exist_ok=True)
            shutil.copy2(SKILL / "scripts" / f, GOV / f)
    if a.phase in ("agents", "all") and not a.no_agents:
        record = {}
        for src in sorted(SUBAGENTS.glob("*.md")):
            dst = AGENTS / src.name
            if dst.exists() and sha(dst) == sha(src):
                record[src.name] = sha(src)
                continue
            if dst.exists() and not ours(src.name, dst):
                say(f"keep {dst} (you changed it; compare with subagents/{src.name} by hand)")
                continue
            say(("update " if dst.exists() else "copy ") + f"subagents/{src.name} -> {dst}")
            record[src.name] = sha(src)
            if not a.dry_run:
                AGENTS.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
        if not a.dry_run and record:
            GOV.mkdir(parents=True, exist_ok=True)
            INSTALLED_AGENTS.write_text(json.dumps(record, indent=1), encoding="utf-8")

    # model catalogue: keep the user's copy if it was verified more recently (models.py set / ack)
    src, dst = SKILL / "scripts" / "models.json", GOV / "models.json"
    try:
        newer = json.loads(src.read_text(encoding="utf-8"))["verified"] >= json.loads(dst.read_text(encoding="utf-8"))["verified"]
    except Exception:
        newer = True
    if newer:
        say(f"copy scripts/models.json -> {dst}")
        if not a.dry_run:
            GOV.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    else:
        say(f"keep {dst} (verified more recently than the bundled catalogue)")

    # skills catalogue: same rule, by generation date
    src, dst = SKILL / "catalog" / "skills.json", GOV / "skills_catalog.json"
    try:
        newer = json.loads(src.read_text(encoding="utf-8"))["generated"] >= json.loads(dst.read_text(encoding="utf-8"))["generated"]
    except Exception:
        newer = True
    if newer:
        say(f"copy catalog/skills.json -> {dst}")
        if not a.dry_run:
            GOV.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

    # settings merge
    s = json.loads(SETTINGS.read_text(encoding="utf-8")) if SETTINGS.exists() else {}
    before = json.dumps(s, sort_keys=True)
    if "statusLine" in s and "governor" not in json.dumps(s["statusLine"]):
        say(f"replacing existing statusLine: {s['statusLine']}")
    s["statusLine"] = {"type": "command", "command": cmd("statusline.py"), "refreshInterval": 30}
    if a.phase in ("agents", "all"):
        lst = s.setdefault("hooks", {}).setdefault("PreToolUse", [])
        if not any("track_usage" in json.dumps(x) for x in lst):
            lst.append(hook("PreToolUse", cmd("track_usage.py"), matcher="Agent|Task|Skill|Write|Edit|MultiEdit")[1])
            say("add hook PreToolUse(Agent|Task|Skill|Write|Edit) -> track_usage.py")
    if a.phase == "all":
        hooks = s.setdefault("hooks", {})
        for event, h in [hook("UserPromptSubmit", cmd("advice.py")),
                         hook("PreModelSwitch", cmd("switch_guard.py")),
                         hook("PreCompact", f'{PY} -c "print(open(r\'{(GOV / "compact-focus.txt").as_posix()}\').read())"'),
                         hook("PreToolUse", cmd("filter_test_output.py"), matcher="Bash"),
                         hook("SessionStart", cmd("catchup.py"))]:
            lst = hooks.setdefault(event, [])
            key = re.search(r"[\w-]+\.(?:py|txt)", h["hooks"][0]["command"]).group(0)  # e.g. advice.py
            if not any(key in json.dumps(x) for x in lst):
                lst.append(h)
                say(f"add hook {event}")
    if a.set_defaults:
        for k, v in {"model": "opus", "effortLevel": "medium", "autoCompactWindow": 200000,
                     "idleCompaction": False}.items():
            if s.get(k) != v:
                say(f"set {k}: {s.get(k)!r} -> {v!r}")
                s[k] = v
        # no CLAUDE_CODE_SUBAGENT_MODEL=haiku: unrouted subagents would drop to Haiku and lose quality
        s.setdefault("env", {}).setdefault("CLAUDE_CODE_GOAL_CHECKIN_MINUTES", "0")
    if json.dumps(s, sort_keys=True) != before:
        if a.dry_run:
            say("settings.json would become:\n" + json.dumps({k: s[k] for k in s if k != "permissions"}, indent=2))
        else:
            if SETTINGS.exists():
                bak = SETTINGS.with_name(f"settings.json.bak-{time.strftime('%Y%m%d-%H%M%S')}")
                shutil.copy2(SETTINGS, bak)
                print(f"backup: {bak}")
            SETTINGS.write_text(json.dumps(s, indent=2), encoding="utf-8")
            print(f"updated {SETTINGS}")

    if a.phase in ("agents", "all") and not a.no_claude_md:
        claude_md(say, a.dry_run)
    if a.phase == "all" and not a.no_schedule:
        schedule(say, a.dry_run)
    if not a.dry_run:
        GOV.mkdir(parents=True, exist_ok=True)
        (GOV / "VERSION").write_text(version(), encoding="utf-8")
        try:  # clean free text stored by older versions (privacy)
            sys.path.insert(0, str(GOV))
            from ledger import db as _db, scrub as _scrub
            con = _db(); _scrub(con); con.close()
        except Exception as ex:
            print(f"note: ledger clean-up skipped ({ex})")
    if a.dry_run:
        print(f"\nDry run for Token Warden {version()}: nothing was changed.")
    else:
        print(f"\nToken Warden {version()} installed. Restart Claude Code, then check /hooks and the status line.")


if __name__ == "__main__":
    sys.exit(main())
