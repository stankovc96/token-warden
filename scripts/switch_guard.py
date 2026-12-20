#!/usr/bin/env python3
"""PreModelSwitch hook. Blocks a mid-session model switch while context > 100K and the cache
is warm. Creating ~/.claude/governor/allow-switch lets exactly one switch through."""
import json, pathlib, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from ledger import HOME, STALE_S, db, read_state
from config import get  # noqa: E402


def record(kind, to_model="", ctx=""):
    """Count blocked/allowed switches for the savings estimate: model name and context size only."""
    try:
        if not get("usage_tracking"):
            return
        con = db()
        con.execute("insert into usage_events values(?,?,?,?,?,?,?)",
                    (int(time.time()), payload.get("session_id"), kind, "switch", str(to_model or "")[:40], None, str(ctx)))
        con.commit(); con.close()
    except Exception:
        pass

try:
    payload = json.load(sys.stdin)
except Exception:
    payload = {}

if not get("switch_guard"):
    sys.exit(0)
allow = HOME / "allow-switch"
if allow.exists():
    allow.unlink()
    record("switch_allowed", payload.get("to_model"))
    sys.exit(0)

s, age = read_state()
if not s or age > STALE_S:
    sys.exit(0)  # no fresh data: don't block on a guess
if payload.get("session_id") and s.get("session") and payload["session_id"] != s["session"]:
    sys.exit(0)  # state.json was written by another open session: its context size is not ours

ctx = s.get("ctx_tokens") or 0
if ctx > 100_000 and s.get("cache_warm"):
    frm, to = payload.get("from_model", "current model"), payload.get("to_model", "new model")
    print(f"Switching {frm} -> {to} would rebuild the cache for {ctx // 1000}K tokens. "
          f"Use a subagent with model: {to}, or /clear first. "
          f"To allow once: create {allow}", file=sys.stderr)
    record("switch_blocked", payload.get("to_model"), ctx)
    sys.exit(2)
