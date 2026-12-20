#!/usr/bin/env python3
"""Context size and cache age of a session, read from the end of its transcript. Used by advice.py.

The desktop app runs no status line, so state.json can be missing or old; the transcript is always
there. Only the last part of the file is read. Nothing from it is stored except, in
~/.claude/governor/context_notes.json, numbers under a hash of the session id."""
import hashlib, json, os, pathlib, re, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from ledger import HOME, write_json  # noqa: E402
from savings import alias, catalogue, ctx_of, _ts  # noqa: E402

NOTES = HOME / "context_notes.json"
HOLD_MIN = 100_000              # hold a cold session only above this context size
LIGHT, HEAVY = 150_000, 200_000  # context warning thresholds
GROWTH = 50_000                 # repeat a warning only after this much growth
FIRST_READ, MAX_READ = 256 * 1024, 16 * 1024 * 1024

# Text the app or Claude Code puts into messages nobody typed. The hook payload has no origin field,
# so anything that looks like one of these is let through.
AUTOMATED = re.compile(r"<(?:task-notification|scheduled-task|side-sessions-event|cross-session-message|agent-message"
                       r"|ci-monitor-event|system-reminder|teammate-message)\b"
                       r"|^\s*(?:Another Claude session sent a message|Permission granted for this exact command)")
# A loop or in-session schedule sends plain text that looks typed: never hold in such a session. Only real calls
# count: transcripts also hold every tool's definition ("name": "CronCreate" without a tool_use).
LOOP = re.compile(rb'"type":\s*"tool_use",\s*(?:"id":\s*"[^"]{0,100}",\s*)?"name":\s*"(?:CronCreate|ScheduleWakeup)"|<command-name>/(?:loop|schedule)<')


def last_request(path):
    """dict(ts, ctx, model, ttl) for the last main-session request in the transcript, or None.
    After a compaction ctx is the size it left (without the startup part, so a low estimate)."""
    size, n = os.path.getsize(path), FIRST_READ
    while True:
        with open(path, "rb") as fh:
            fh.seek(max(size - n, 0))
            lines = fh.read(n).split(b"\n")
        whole = n >= size
        found = _last(lines if whole else lines[1:])  # the first line is probably cut
        if found or whole or n >= MAX_READ:
            return found
        n *= 8


def _last(lines):
    req = compact = ttl = None
    for raw in reversed(lines):
        is_compact = b'"compact_boundary"' in raw
        if not is_compact and (ttl or not (b'"usage"' in raw and b'"assistant"' in raw)):
            continue
        try:
            j = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(j, dict) or j.get("isSidechain"):
            continue
        ts = _ts(j.get("timestamp"))
        if ts is None:
            continue
        if j.get("type") == "system" and j.get("subtype") == "compact_boundary":
            if not compact and (not req or ts > req["ts"]):  # replies kept by a compaction follow it with older times
                post = (j.get("compactMetadata") or {}).get("postTokens")
                compact = dict(ts=ts, ctx=post if isinstance(post, int) else 0)
            if req:
                break
            continue
        m = j.get("message")
        if j.get("type") != "assistant" or not isinstance(m, dict) or not isinstance(m.get("usage"), dict):
            continue
        u = m["usage"]
        if not ctx_of(u):
            continue  # a local error message, not a request
        req = req or dict(ts=ts, ctx=ctx_of(u), model=m.get("model"))
        cc = u.get("cache_creation") or {}
        ttl = ttl or (3600 if cc.get("ephemeral_1h_input_tokens") else 300 if cc.get("ephemeral_5m_input_tokens") else None)
    if not req:
        return None
    return dict(req, **(compact or {}), ttl=ttl)


def cost(ctx, model, ttl):
    """(list-price $ to write the context to the cache again, $ to read it from a warm cache), or None
    when the model is not in models.json."""
    cat = catalogue()
    m = cat.get(alias(model, cat))
    if not m:
        return None
    return ctx * m["cache_write_5m" if ttl == 300 else "cache_write_1h"] / 1e6, ctx * m["cache_read"] / 1e6


def typed(payload, path, env=os.environ):
    """True only when a person clearly typed this message in an attended session and can get it back."""
    p = payload.get("prompt")
    if not isinstance(p, str) or not p.strip() or payload.get("agent_id") or payload.get("attachments"):
        return False  # attachments would be lost: the block message returns only the text
    if p.lstrip().startswith("/") or AUTOMATED.search(p):
        return False
    attended, entry = env.get("CLAUDE_CODE_SESSION_ATTENDED"), env.get("CLAUDE_CODE_ENTRYPOINT") or ""
    if attended == "0" or entry.startswith("sdk") or not (attended or entry):
        return False  # headless (claude -p, SDK), or unknown
    with open(path, "rb") as fh:
        tail = b""
        while True:
            chunk = fh.read(4 * 1024 * 1024)
            if not chunk:
                return True
            if LOOP.search(tail + chunk):
                return False
            tail = chunk[-300:]


def _key(session):
    return hashlib.sha1(str(session).encode("utf-8", "replace")).hexdigest()[:16]


def note(session):
    try:
        n = json.loads(NOTES.read_text(encoding="utf-8")).get(_key(session))
        return n if isinstance(n, dict) else {}
    except Exception:
        return {}


def save_note(session, n):
    try:
        notes = json.loads(NOTES.read_text(encoding="utf-8"))
        assert isinstance(notes, dict)
    except Exception:
        notes = {}
    now = int(time.time())
    notes = {k: v for k, v in notes.items() if isinstance(v, dict) and v.get("t", 0) > now - 30 * 86400}
    notes[_key(session)] = dict(n, t=now)
    HOME.mkdir(parents=True, exist_ok=True)
    write_json(NOTES, notes)


def ago(s):
    return f"{s / 60:.0f} minutes" if s < 5400 else f"{s / 3600:.0f} hours" if s < 48 * 3600 else f"{s / 86400:.0f} days"


def hold(payload, req, api_key=False, now=None):
    """The message to hold this prompt with, or None. Holds once per idle period."""
    now = time.time() if now is None else now
    sid = payload.get("session_id")
    ttl = req["ttl"] or (300 if api_key else 3600)
    idle = now - req["ts"]
    if not sid or req["ctx"] <= HOLD_MIN or idle <= ttl:
        return None
    n = note(sid)
    if n.get("held") == int(req["ts"]) or not typed(payload, payload["transcript_path"]):
        return None
    c = cost(req["ctx"], req["model"], ttl)
    save_note(sid, dict(n, held=int(req["ts"])))  # first: if this fails, the message goes through
    price = (f" at about ${c[0]:.2f} list price (estimate), instead of ${c[1]:.2f} from a warm cache" if c
             else " at the cache-write price")
    return (f"Token Warden held this message once; nothing was sent. This session was idle for {ago(idle)}, so its "
            f"prompt cache has expired: continuing re-reads about {req['ctx'] // 1000}K tokens{price}.\n"
            "- New or separate task: type /clear, then send your message (copy it from below).\n"
            "- You need this conversation: send the same message again; it goes through.\n"
            "Turn this off: python ~/.claude/governor/config.py set cold_session_hold off")


def context_line(session, ctx, model=None, ttl=None):
    """The context warning to add to this prompt, or None. Shown when a threshold is crossed, then only
    after GROWTH more tokens; a compaction starts over."""
    n = note(session)
    shown = n.get("shown") or 0
    if shown and ctx < shown - GROWTH / 2:
        shown = 0
    level = (ctx > LIGHT) + (ctx > HEAVY)
    if not level or (shown and level <= (shown > LIGHT) + (shown > HEAVY) and ctx < shown + GROWTH):
        if shown != (n.get("shown") or 0):
            save_note(session, dict(n, shown=shown))
        return None
    save_note(session, dict(n, shown=ctx))
    if level == 1:
        return "Context over 150K: suggest /compact or /clear at the next break."
    c = cost(ctx, model, ttl)
    return (f"Context is {ctx // 1000}K tokens" + (f"; every request re-reads it for about ${c[1]:.2f} from cache "
            "(list-price estimate)" if c else "; every request re-reads it")
            + ". Finish the current step at full quality, then offer the user a short handoff note (goal, state, files, "
              "next step) to paste after /clear.")
