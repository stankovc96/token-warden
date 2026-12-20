"""Shared paths, SQLite ledger and model/effort ladder for the token governor."""
import datetime, json, os, pathlib, sqlite3, time, re, hashlib

HOME = pathlib.Path.home() / ".claude" / "governor"
STATE = HOME / "state.json"
POLICY = HOME / "policy.json"
LESSONS = HOME / "lessons.jsonl"
DB = HOME / "ledger.db"
STALE_S = 600

# Cheapest first. Used to rank routes and to move them one step at a time.
# Automatic route changes never go above this; Fable stays a deliberate, explained choice.
AUTO_MAX = "opus/xhigh"

LADDER = ["haiku/low", "haiku/medium", "sonnet/low", "sonnet/medium", "sonnet/high",
          "opus/low", "opus/medium", "opus/high", "opus/xhigh", "fable/medium", "fable/high", "fable/xhigh"]

# Fixed task vocabulary so statistics group cleanly.
TASK_TYPES = ["search", "summary", "extract", "format", "simple-edit", "tests", "implement",
              "refactor", "bugfix", "hard-bug", "design", "deep-reasoning", "docs", "triage"]

SCHEMA = """
create table if not exists snap(ts,session,model,ctx_tokens,five_hour_pct,seven_day_pct,
                                five_hour_reset,cost_usd,cache_hit,cache_warm,mode);
create table if not exists runs(ts,run_id,task_type,model,effort,cost_usd,turns,
                                outcome,success,compactions,cache_misses,summary);
create table if not exists corrections(ts,session,word);
create table if not exists usage_events(ts,session,kind,name,model,effort,description);
create index if not exists snap_ts on snap(ts);
create index if not exists snap_session on snap(session, ts);
"""
# Columns added after the first release; added in place on older ledgers.
RUN_EXTRA = {"level": "integer", "quality": "integer", "source": "text", "session": "text", "seconds": "real"}


def db():
    HOME.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB, timeout=10)  # several sessions + the nightly job may write at once
    con.executescript(SCHEMA)
    have = {r[1] for r in con.execute("pragma table_info(runs)")}
    for col, typ in RUN_EXTRA.items():
        if col not in have:
            con.execute(f"alter table runs add column {col} {typ}")
    return con


# --- privacy: nothing personal or secret goes into the ledger --------------------------------
_REDACT = [
    (re.compile(r"(sk-ant-[\w-]+|sk-[A-Za-z0-9]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w+|AKIA[0-9A-Z]{16}"
                r"|xox[abprs]-[\w-]+|eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]+)"), "[secret]"),
    (re.compile(r"(?i)\b(password|passwd|pwd|token|secret|api[_-]?key|auth\w*|bearer)\b\s*[:=]?\s*\S+"), r"\1 [secret]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[email]"),
    (re.compile(r"[A-Za-z]:[\\/][^\s\"'`]*|(?:~|/home|/Users|/root)/[^\s\"'`]*"), "[path]"),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b"), "[ip]"),
    (re.compile(r"\b[A-Za-z0-9+/_-]{32,}={0,2}"), "[secret]"),
]


def redact(text, limit=120):
    """Strip secrets, e-mail addresses, file paths and IPs from free text before it is stored."""
    if not text:
        return text
    t = str(text)
    for rx, rep in _REDACT:
        t = rx.sub(rep, t)
    t = " ".join(t.split())
    return t[:limit]


def memory_label(path):
    """Which kind of memory file was written, without the project's name."""
    fp = path.replace("\\", "/")
    low = fp.lower()
    if "/agent-memory/" in low:
        return "agent memory: " + fp.split("/agent-memory/")[1].split("/")[0]
    if "/projects/" in low and "/memory/" in low:
        proj = fp.split("/projects/")[1].split("/")[0]
        return f"project memory #{hashlib.sha1(proj.encode()).hexdigest()[:6]} ({fp.rsplit('/', 1)[-1]})"
    if "/.claude/rules/" in low:
        return "rules: " + fp.rsplit("/", 1)[-1]
    if low.endswith("/.claude/claude.md"):
        return "user CLAUDE.md"
    if low.endswith("claude.md"):
        return f"project CLAUDE.md #{hashlib.sha1(fp.rsplit('/', 1)[0].encode()).hexdigest()[:6]}"
    return "memory file " + fp.rsplit("/", 1)[-1]


def scrub(con):
    """Clean rows written before redaction existed (idempotent; run by install.py and the nightly job)."""
    for rowid, kind, name, desc in con.execute("select rowid, kind, name, description from usage_events").fetchall():
        new_name = memory_label(name) if kind == "memory" and "/" in (name or "") else name
        new_desc = desc if kind == "memory" else (desc if str(desc or "").isdigit() and (kind or "").startswith("switch_") else "")
        if (new_name, new_desc) != (name, desc):
            con.execute("update usage_events set name=?, description=? where rowid=?", (new_name, new_desc, rowid))
    for rowid, summ in con.execute("select rowid, summary from runs where summary is not null").fetchall():
        new = redact(summ, 300)
        if new != summ:
            con.execute("update runs set summary=? where rowid=?", (new, rowid))
    con.commit()


def rung(model, effort):
    key = f"{model}/{effort}"
    return LADDER.index(key) if key in LADDER else None


def read_state():
    """Return (state dict or None, age in seconds or None)."""
    try:
        s = json.loads(STATE.read_text())
        return s, time.time() - s.get("ts", 0)
    except Exception:
        return None, None


def budget_mode(default="GREEN"):
    s, _ = read_state()
    return (s or {}).get("mode", default)


def write_json(path, obj):
    """Atomic write: readers never see a half-written file."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def read_policy(strict=False):
    try:
        return json.loads(POLICY.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except Exception:
        if strict:
            raise
        return {}


# --- dollar budget (pay-per-token: API key, usage credits, team budget) -----------------------
# Spend is a list-price estimate from the status line's session cost and the dispatcher's runs,
# not the bill. One period: day (from local midnight), week (from Monday 00:00) or month.

def period_bounds(period, now=None):
    """(start, end) epoch seconds of the current local day / week / month."""
    now = time.time() if now is None else now
    d = datetime.datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "day":
        start, end = d, d + datetime.timedelta(days=1)
    elif period == "month":
        start = d.replace(day=1)
        end = (start + datetime.timedelta(days=32)).replace(day=1)
    else:
        start = d - datetime.timedelta(days=d.weekday())
        end = start + datetime.timedelta(days=7)
    return int(start.timestamp()), int(end.timestamp())


def spend(period="week", now=None, con=None):
    """List-price dollars spent in the current period: per session the increase of its running
    cost inside the period (a session that started earlier counts only from the period start),
    plus dispatcher runs."""
    t0, t1 = period_bounds(period, now)
    own = con is None
    con = con or db()
    try:
        sessions = con.execute(
            "select coalesce(sum(case when hi > lo then hi - lo else 0 end), 0) from ("
            " select session, max(case when ts >= ? then cost_usd end) hi,"
            "        coalesce(max(case when ts < ? then cost_usd end), 0) lo"
            " from snap where cost_usd is not null and session in"
            "   (select distinct session from snap where ts >= ? and ts < ? and cost_usd is not null)"
            " group by session)", (t0, t0, t0, t1)).fetchone()[0]
        disp = con.execute("select coalesce(sum(cost_usd), 0) from runs where source='dispatcher' "
                           "and ts >= ? and ts < ?", (t0, t1)).fetchone()[0]
    finally:
        if own:
            con.close()
    return round(float(sessions or 0) + float(disp or 0), 4)


def budget(now=None, con=None):
    """The budget's state, or None when no budget is set:
    dict(usd, spent, period, pct, pace, at, start, end). pace = share spent / share of the period
    elapsed (elapsed floored at 1/7 of the period); at = when the budget is reached at the
    current rate (None below 20 % spent or if the period ends first)."""
    from config import get
    usd = get("budget_usd")
    if not usd:
        return None
    period = get("budget_period") or "week"
    now = time.time() if now is None else now
    t0, t1 = period_bounds(period, now)
    spent = spend(period, now, con)
    frac = max((now - t0) / (t1 - t0), 1 / 7)
    pct = spent / usd * 100
    pace = pct / 100 / frac
    at = None
    if spent >= usd:
        at = int(now)
    elif pct >= 20:  # same rule as the pace: no forecast below 20 % spent, elapsed floored at 1/7
        eta = t0 + max(now - t0, (t1 - t0) / 7, 3600) * usd / spent
        at = int(eta) if eta < t1 else None
    return dict(usd=float(usd), spent=spent, period=period, pct=round(pct, 1), pace=round(pace, 2),
                at=at, start=t0, end=t1, hard_stop=bool(get("budget_hard_stop")))


def budget_line(b):
    """One line for status: 'budget: $x of $y this week, pace p, ...'."""
    when = {"day": "today", "week": "this week", "month": "this month"}[b["period"]]
    line = f"budget: ${b['spent']:.2f} of ${b['usd']:g} {when}"
    if b["pct"] >= 20:
        line += f", pace {b['pace']:.1f}"
    if b["spent"] >= b["usd"]:
        line += ", reached"
    elif b["at"]:
        line += f", at this pace reached {time.strftime('%a %H:%M', time.localtime(b['at']))}"
    return line + " (list-price estimate, not your bill)"


def spend_by_day(days, con):
    """[(day, list-price $)] over the last `days` days: per session the increase of its running cost
    on each day, plus dispatcher runs."""
    t0 = int(time.time()) - days * 86400
    out = {}
    prev = {}
    for sess, ts, cost in con.execute(
            "select session, ts, cost_usd from snap where cost_usd is not null and session in "
            "(select distinct session from snap where ts >= ? and cost_usd is not null) order by session, ts", (t0,)):
        last = prev.get(sess, 0)
        if cost > last:
            if ts >= t0:
                day = time.strftime("%Y-%m-%d", time.localtime(ts))
                out[day] = out.get(day, 0) + cost - last
            prev[sess] = cost
    for day, usd in con.execute("select date(ts,'unixepoch','localtime'), sum(cost_usd) from runs "
                                "where source='dispatcher' and ts >= ? and cost_usd is not null group by 1", (t0,)):
        out[day] = out.get(day, 0) + (usd or 0)
    return sorted(out.items(), reverse=True)


STOP_ALLOWED = re.compile(r"\b(config|status)\.py\b")


def hard_stop(tool, tool_input):
    """Message to block a tool call with, or None. Only when budget_hard_stop is on, a budget is
    set and the period's spend has reached it. Bash calls that run config.py or status.py always
    pass, so the budget can be raised or the stop turned off from the session."""
    from config import get
    if not get("budget_hard_stop") or not get("budget_usd"):
        return None
    if tool == "Bash" and STOP_ALLOWED.search(str((tool_input or {}).get("command") or "")):
        return None
    b = budget()
    if not b or b["spent"] < b["usd"]:
        return None
    return (f"Token Warden hard stop: list-price spend ${b['spent']:.2f} has reached the ${b['usd']:g} "
            f"{b['period']} budget. Raise it with `python ~/.claude/governor/config.py set budget_usd <dollars>` "
            f"or turn the stop off with `python ~/.claude/governor/config.py set budget_hard_stop off`.")
