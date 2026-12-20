#!/usr/bin/env python3
"""PreToolUse hook (matcher: Agent|Task|Skill|Write|Edit|MultiEdit). Silently logs every subagent
spawn, skill invocation and write to a memory file (MEMORY.md, agent memory, CLAUDE.md, rules)
to the ledger, so you can see which agents/models/memory were really used. Prints
nothing and costs 0 tokens. Blocks only with budget_hard_stop on and the dollar budget spent."""
import json, pathlib, re, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).parent))
try:
    from ledger import db, hard_stop, memory_label
    from config import get
    p = json.load(sys.stdin)
    tool, ti = p.get("tool_name") or "", p.get("tool_input") or {}
    try:
        stop = hard_stop(tool, ti)
    except Exception:
        stop = None  # never block on an error
    if stop:
        print(stop, file=sys.stderr)
        sys.exit(2)
    if not get("usage_tracking"):
        sys.exit(0)
    if tool in ("Agent", "Task"):
        name = ti.get("subagent_type") or "general-purpose"
        model, effort = ti.get("model"), ti.get("effort")
        if not model or not effort:  # fall back to the agent file's frontmatter
            f = pathlib.Path.home() / ".claude" / "agents" / f"{name}.md"
            if f.exists():
                head = f.read_text(encoding="utf-8").split("---")[1] if f.read_text(encoding="utf-8").startswith("---") else ""
                fm = dict(re.findall(r"^(\w+):\s*(.+)$", head, re.M))
                model, effort = model or fm.get("model"), effort or fm.get("effort")
        row = ("agent", name, model or "inherit", effort or "inherit", "")  # the task text is not stored
    elif tool == "Skill":
        row = ("skill", ti.get("skill") or "?", None, None, "")  # skill arguments are your words: not stored
    elif tool in ("Write", "Edit", "MultiEdit"):
        fp = (ti.get("file_path") or "").replace("\\", "/")
        if not re.search(r"(/memory/|/agent-memory/|CLAUDE\.md$|MEMORY\.md$|/\.claude/rules/)", fp, re.I):
            sys.exit(0)
        row = ("memory", memory_label(fp), None, None, tool)  # kind of file, not the project's name
    else:
        sys.exit(0)
    con = db()
    con.execute("insert into usage_events values(?,?,?,?,?,?,?)", (int(time.time()), p.get("session_id"), *row))
    con.commit(); con.close()
except Exception:
    pass
sys.exit(0)
