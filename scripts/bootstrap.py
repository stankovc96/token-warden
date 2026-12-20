#!/usr/bin/env python3
"""Plugin SessionStart hook: runs the full setup (install.py) the first time the plugin
is used and again after each update, so installing the plugin is the whole install.

Does nothing when ~/.claude/governor/VERSION already matches the plugin version, or when
~/.claude/governor/no-auto-setup exists (create it to manage the setup yourself).
Prints one line (added to the session) only when it has just installed or updated.
"""
import json, pathlib, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
GOV = pathlib.Path.home() / ".claude" / "governor"


def main():
    try:
        sys.stdin.read()
    except Exception:
        pass
    try:
        want = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
        have = (GOV / "VERSION").read_text(encoding="utf-8").strip() if (GOV / "VERSION").exists() else None
        if have == want or (GOV / "no-auto-setup").exists():
            return
        # agents are installed under plain names (~/.claude/agents), so Explore replaces the built-in one
        p = subprocess.run([sys.executable, str(ROOT / "scripts" / "install.py")],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        GOV.mkdir(parents=True, exist_ok=True)
        (GOV / "install.log").write_text(p.stdout + p.stderr, encoding="utf-8")
        if p.returncode == 0:
            verb = "updated to" if have else "set up"
            print(f"Token Warden {verb} {want}: status line, hooks, nightly learning and routing lines are installed. "
                  f"Tell the user once that a restart of Claude Code activates the status line and hooks; "
                  f"details in {GOV / 'install.log'}.")
    except Exception:
        pass  # never break a session


if __name__ == "__main__":
    main()
