#!/usr/bin/env python3
"""UserPromptSubmit hook. Silent in GREEN (0 tokens). Prints one advice line in AMBER/RED and when the
context crosses 150K / 200K. Holds a typed message once when the session's prompt cache has expired and
its context is large (nothing is sent; the next send goes through). Flags user corrections in the
ledger (word only, no prompt text). Any error lets the message through."""
import json, pathlib, re, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from ledger import STALE_S, db, read_state
from config import get  # noqa: E402

CORRECTION = re.compile(r"^\s*(no[,.!]|wrong\b|don'?t\b|that'?s not\b|stop\b)", re.I)


def transcript(payload):
    """(has a transcript path, last request in it or None)"""
    path = payload.get("transcript_path")
    if not path:
        return False, None
    try:
        import session_ctx
        return True, session_ctx.last_request(path)
    except Exception:
        return True, None  # a new session has no file yet


def log_correction(payload):
    m = CORRECTION.search(payload.get("prompt") or "")
    if m and get("usage_tracking"):
        con = db()
        con.execute("insert into corrections values(?,?,?)",
                    (int(time.time()), payload.get("session_id"), m.group(1).lower().strip(",.! ")))
        con.commit(); con.close()


def advice(payload, s, has_path, req):
    """Advice lines. s: a fresh state.json, or None."""
    lines = []
    s = s or {}
    why = f" ({s['reason']})" if s.get("reason") else ""
    if s.get("mode") == "AMBER":
        lines.append(f"Budget AMBER{why}: delegate reading to Explore, keep answers short, no architect.")
    elif s.get("mode") == "RED":
        lines.append(f"Budget RED{why}: finish the current task only; effort low.")
    sid = payload.get("session_id")
    same_session = not (sid and s.get("session")) or sid == s["session"]
    if same_session and s.get("api_key") and s.get("cache_warm") is False and (s.get("ctx_tokens") or 0) > 50_000:
        lines.append(f"API key: the 5-minute cache has expired, so this turn re-reads {s['ctx_tokens'] // 1000}K tokens "
                     "at full price; after long breaks prefer /clear with a short handoff note.")
    if get("context_warnings") and not payload.get("agent_id"):
        # the transcript belongs to this session; state.json is the fallback when there is no path
        ctx = req["ctx"] if req else 0 if has_path or not same_session else s.get("ctx_tokens") or 0
        try:
            from session_ctx import context_line
            line = context_line(sid, ctx, *((req["model"], req["ttl"]) if req else (s.get("model"),)))
        except Exception:
            line = None
        if line:
            lines.append(line)
    return lines


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    s, age = read_state()
    has_path, req = transcript(payload) if get("cold_session_hold") or get("context_warnings") else (False, None)
    if req and get("cold_session_hold"):
        try:
            from session_ctx import hold
            reason = hold(payload, req, api_key=bool((s or {}).get("api_key")))
        except Exception:
            reason = None
        if reason:
            print(json.dumps({"decision": "block", "reason": reason}))
            return
    try:
        log_correction(payload)  # after the hold, so a message sent twice counts once
    except Exception:
        pass
    if not get("advice_hook"):
        return
    lines = advice(payload, s if s and age <= STALE_S else None, has_path, req)
    if lines:
        print(" ".join(lines))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass  # never block on an error
    sys.exit(0)
