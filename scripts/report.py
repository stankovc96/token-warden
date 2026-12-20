#!/usr/bin/env python3
"""Governor report from the ledger. 0 tokens.

  report.py              write ~/.claude/governor/report.html
  report.py --open       ...and open it in the browser
  report.py --text       short plain-text summary (cheap for Claude to read)
  report.py --md DIR     write "Token Warden report.md" into DIR (e.g. an Obsidian vault)
  report.py --days N     period (default 30)
  report.py --detailed   add the detailed sections: trends by day, quality by level, escalations,
                         low-rated tasks, full task log, sessions, activity by hour/weekday, cache,
                         time per budget mode, corrections (works with --text, --md and --open too)
  report.py --csv DIR    export the raw ledger tables (tasks, snapshots, usage, corrections) as CSV
  report.py --json FILE  export everything the report computed as JSON (for your own scripts)
"""
import argparse, csv, datetime, html, json, pathlib, sys, time, webbrowser

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from ledger import HOME, budget, budget_line, memory_label, read_policy, read_state, db, spend_by_day  # noqa: E402
import savings  # noqa: E402
from config import get  # noqa: E402
import overhead  # noqa: E402

SHOW_PATHS = False  # --show-paths: real file paths (contain project names) instead of labels

CLAUDE = pathlib.Path.home() / ".claude"
OUT = HOME / "report.html"


def since(days):
    return int(time.time()) - days * 86400


def memory_files():
    """Files that load into every session (or into one agent) and so cost tokens each time."""
    cands = [(CLAUDE / "CLAUDE.md", "every session", 200)]
    cands += [(p, "every session in that project", 200) for p in CLAUDE.glob("projects/*/memory/MEMORY.md")]
    cands += [(p, f"agent {p.parent.name} only", 200) for p in CLAUDE.glob("agent-memory/*/MEMORY.md")]
    cands += [(p, "files matching its paths:", None) for p in CLAUDE.glob("rules/*.md")]
    rows = []
    for p, loads, max_lines in cands:
        if not p.exists():
            continue
        t = p.read_text(encoding="utf-8", errors="replace")
        lines = t.count("\n") + 1
        warn = []
        if max_lines and lines > max_lines:
            warn.append(f"> {max_lines} lines: only the first {max_lines} load" if "MEMORY" in p.name
                        else f"> {max_lines} lines: trim it")
        if "MEMORY" in p.name and len(t.encode()) > 25_000:
            warn.append("> 25KB: truncated on load")
        name = (str(p).replace(str(CLAUDE), "~/.claude").replace("\\", "/") if SHOW_PATHS
                else memory_label(str(p)))
        rows.append(dict(file=name, loads=loads, lines=lines, kb=len(t.encode()) / 1024,
                         tokens=len(t) // 3, modified=datetime.datetime.fromtimestamp(p.stat().st_mtime),
                         warn="; ".join(warn)))
    return rows


def collect(days):
    con = db()
    s0 = since(days)
    q = lambda sql, *a: con.execute(sql, a).fetchall()
    d = dict(
        days=days,
        state=read_state()[0],
        policy=read_policy(),
        agents=q("select name, model, effort, count(*), max(ts) from usage_events where kind='agent' and ts>? "
                 "group by 1,2,3 order by 4 desc", s0),
        skills=q("select name, count(*), max(ts) from usage_events where kind='skill' and ts>? "
                 "group by 1 order by 2 desc", s0),
        mem_writes=q("select name, description, count(*), max(ts) from usage_events where kind='memory' and ts>? "
                     "group by 1,2 order by 4 desc", s0),
        tasks=q("select task_type, model||'/'||effort, count(*), avg(success), avg(quality), "
                "sum(case when source='session-user' and quality<=2 then 1 else 0 end), "
                "sum(case when source='session-user' then 1 else 0 end) "
                "from runs where source like 'session%' and ts>? group by 1,2 order by 1,2", s0),
        by_model=q("select model||'/'||effort, count(*), avg(quality), avg(success) from runs "
                   "where source like 'session%' and ts>? group by 1 order by 2 desc", s0),
        dispatcher=q("select task_type, model||'/'||effort, count(*), sum(success), sum(cost_usd) from runs "
                     "where source='dispatcher' and ts>? group by 1,2 order by 1,2", s0),
        days_budget=q("select date(ts,'unixepoch','localtime'), max(five_hour_pct), max(seven_day_pct), "
                      "max(ctx_tokens), count(distinct session) from snap where ts>? group by 1 order by 1 desc", s0),
        curve=q("select ts, five_hour_pct from snap where ts>? and five_hour_pct is not null order by ts", since(2)),
        tasks_day=q("select date(ts,'unixepoch','localtime'), count(*) from runs where source like 'session%' and ts>? "
                    "group by 1 order by 1", s0),
        tasks_type=q("select task_type, count(*) from runs where source like 'session%' and ts>? group by 1", s0),
        mem_files=memory_files(),
        snaps=q("select count(*) from snap where ts>?", s0)[0][0],
        spend=q("select strftime('%Y-W%W', t, 'unixepoch', 'localtime'), model, sum(mx), count(*) from "
                "(select session, model, max(cost_usd) mx, min(ts) t from snap where cost_usd is not null and ts>? "
                "group by session, model) group by 1, 2 order by 1 desc, 3 desc", s0),
        timed=q("select model||'/'||effort, task_type, seconds, source from runs where seconds is not null and ts>?", s0),
        catalogue=read_json(pathlib.Path(__file__).with_name("models.json")),
        models_check=read_json(HOME / "models_check.json"),
        retro_log=(HOME / "retro.log").read_text(encoding="utf-8").splitlines()[-12:] if (HOME / "retro.log").exists() else [],
    )
    try:
        d["budget"] = budget(con=con)
    except Exception:
        d["budget"] = None
    d["spend_days"] = spend_by_day(days, con)
    d["task_cost"] = task_cost(con, s0)
    d["savings"] = savings.estimate(con, days)
    d["model_usage"] = savings.model_usage(con, days, sv=d["savings"])
    try:
        d["overhead"] = overhead.collect(con, days) if get("overhead_report") else None
    except Exception:
        d["overhead"] = None
    con.close()
    d["speed"] = speed(d["timed"], lambda r: r[0])
    d["speed_by_type"] = speed(d["timed"], lambda r: (r[1], r[0]))
    d["warnings"] = warnings(d)
    return d


def day_budget(b):
    """The budget's share for one day (None without a budget)."""
    if not b:
        return None
    return b["usd"] * 86400 / (b["end"] - b["start"])


def task_cost(con, s0):
    """List-price cost per successful task, per model/effort: dispatcher runs carry their own cost;
    an interactive task is costed as its session's cost increase while it was timed (needs the CLI
    status line, a session id and a duration; tasks without them are counted as not measured).
    Rows: (model/effort, kind, tasks, successes, measured, $ total, $ per success)."""
    rows = []
    for combo, n, ok, usd, measured in con.execute(
            "select model||'/'||effort, count(*), sum(success), sum(cost_usd), count(cost_usd) from runs "
            "where source='dispatcher' and ts>? group by 1 order by 1", (s0,)):
        rows.append((combo, "dispatcher", n, ok or 0, measured, usd or 0, (usd / ok) if usd and ok else None))
    agg = {}
    for ts, combo, ok, sess, secs in con.execute(
            "select ts, model||'/'||effort, success, session, seconds from runs "
            "where source like 'session%' and ts>?", (s0,)).fetchall():
        a = agg.setdefault(combo, [0, 0, 0, 0.0])
        a[0] += 1; a[1] += ok or 0
        if not sess or not secs:
            continue
        hi = con.execute("select max(cost_usd) from snap where session=? and ts<=? and cost_usd is not null",
                         (sess, ts + 60)).fetchone()[0]  # the status line refreshes every 30 s
        lo = con.execute("select max(cost_usd) from snap where session=? and ts<=? and cost_usd is not null",
                         (sess, ts - secs)).fetchone()[0]
        if hi is None:
            continue
        a[2] += 1; a[3] += max(hi - (lo or 0), 0)
    for combo, (n, ok, measured, usd) in sorted(agg.items()):
        rows.append((combo, "interactive", n, ok, measured, usd, (usd / ok) if measured and ok else None))
    return rows


def median(xs):
    xs = sorted(xs)
    n = len(xs)
    return (xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2) if n else None


def speed(rows, key):
    """Median and average seconds per group, fastest first."""
    groups = {}
    for r in rows:
        groups.setdefault(key(r), []).append(r[2])
    out = [(k, len(v), median(v), sum(v) / len(v), min(v), max(v)) for k, v in groups.items()]
    return sorted(out, key=lambda t: t[2])


def dur(s):
    if s is None:
        return "-"
    return f"{s:.0f} s" if s < 90 else f"{s / 60:.1f} min" if s < 5400 else f"{s / 3600:.1f} h"


WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def collect_detail(days):
    """Extra figures for --detailed. All plain SQL over the ledger."""
    con = db()
    s0 = since(days)
    q = lambda sql, *a: con.execute(sql, a).fetchall()
    sess = "source like 'session%'"
    d = dict(
        per_day=q(f"select date(ts,'unixepoch','localtime'), count(*), avg(quality), avg(success), "
                  f"sum(outcome='escalated'), group_concat(distinct model) from runs where {sess} and ts>? "
                  f"group by 1 order by 1", s0),
        by_level=q(f"select level, model||'/'||effort, count(*), avg(quality), avg(success) from runs "
                   f"where {sess} and ts>? and level is not null group by 1,2 order by 1,3 desc", s0),
        escalations=q(f"select task_type, model||'/'||effort, count(*) from runs where {sess} and ts>? "
                      f"and outcome in ('escalated','failed','weak') group by 1,2 order by 3 desc", s0),
        low_rated=q(f"select ts, task_type, level, model||'/'||effort, quality, source, summary from runs "
                    f"where {sess} and ts>? and quality<=2 order by ts desc limit 50", s0),
        task_log=q("select ts, task_type, level, model||'/'||effort, quality, outcome, source, summary, cost_usd "
                   "from runs where ts>? order by ts desc limit 300", s0),
        sessions=q("select s.session, min(s.ts), max(s.ts), max(s.model), max(s.ctx_tokens), max(s.cost_usd), "
                   "avg(s.cache_hit), sum(s.cache_warm=0), count(*), "
                   "(select count(*) from runs r where r.session=s.session) "
                   "from snap s where s.ts>? and s.session is not null group by s.session order by 2 desc limit 100", s0),
        hours=q("select cast(strftime('%w',ts,'unixepoch','localtime') as integer), "
                "cast(strftime('%H',ts,'unixepoch','localtime') as integer), count(*) from snap where ts>? group by 1,2", s0),
        task_hours=q(f"select cast(strftime('%H',ts,'unixepoch','localtime') as integer), count(*), avg(quality) "
                     f"from runs where {sess} and ts>? group by 1 order by 1", s0),
        cache_by_day=q("select date(ts,'unixepoch','localtime'), avg(cache_hit), sum(cache_warm=0), count(*) "
                       "from snap where ts>? and cache_hit is not null group by 1 order by 1 desc", s0),
        modes=q("select coalesce(mode,'?'), count(*) from snap where ts>? group by 1 order by 2 desc", s0),
        corrections=q("select word, count(*), max(ts) from corrections where ts>? group by 1 order by 2 desc", s0),
        corrections_by_day=q("select date(ts,'unixepoch','localtime'), count(*) from corrections where ts>? "
                             "group by 1 order by 1 desc", s0),
    )
    con.close()
    # 7x24 grid of status-line refreshes = when you actually work (Sunday is 0 in SQLite)
    grid = [[0] * 24 for _ in range(7)]
    for wd, hr, n in d["hours"]:
        grid[(wd - 1) % 7][hr] = n
    d["grid"] = grid
    return d


def export_csv(folder, days):
    folder = pathlib.Path(folder).expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    con = db()
    s0 = since(days)
    written = []
    for name, table in [("tasks", "runs"), ("snapshots", "snap"), ("usage_events", "usage_events"),
                        ("corrections", "corrections")]:
        cur = con.execute(f"select * from {table} where ts>? order by ts", (s0,))
        cols = [c[0] for c in cur.description]
        out = folder / f"token-warden-{name}.csv"
        with out.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(cols + ["time"])
            for r in cur:
                w.writerow(list(r) + [datetime.datetime.fromtimestamp(r[0]).isoformat(" ", "minutes") if r[0] else ""])
        written.append(out)
    con.close()
    return written


def warnings(d):
    """Plain-language hints when something in the setup is not working."""
    w = []
    tasks = sum(r[1] for r in d["by_model"])
    if not d["snaps"]:
        w.append("No status-line data in this period. The status line may not run where you use Claude Code "
                 "(e.g. the desktop app); start `claude` in a terminal once, or check the statusLine setting.")
    elif d["state"] and time.time() - d["state"].get("ts", 0) > 86400:
        w.append("state.json is more than a day old: budget mode and hooks are working from old data.")
    if (d["snaps"] or d["agents"]) and not tasks:
        w.append("No tasks were logged. Check that the routing lines are in ~/.claude/CLAUDE.md, "
                 "otherwise statistics and learning stay empty.")
    mc, cat = d["models_check"], d["catalogue"]
    w += [f"Model id {i} appears in your sessions but is not in models.json; it is never routed to until added."
          for i in mc.get("unknown_ids", [])]
    w += [f"New model on Anthropic's pricing page: {n}. Review it, then `models.py set` or `models.py ack`."
          for n in mc.get("new_names", [])]
    for c in mc.get("price_changes", []):
        w.append(f"Price check for {c['name']}: " + (c.get("issue") or ", ".join(
            f"{k} {o:g} -> {n:g}" for k, (o, n) in c["diff"].items())) + ". Confirm with `models.py set`.")
    if cat.get("verified"):
        age = (datetime.date.today() - datetime.date.fromisoformat(cat["verified"])).days
        if age > 90:
            w.append(f"Model prices were last verified {age} days ago: run `models.py check --fetch`.")
    rated = sum(r[6] for r in d["tasks"])
    if tasks >= 20 and not rated:
        w.append("None of your tasks has your own rating yet. Saying \"good\" or \"bad\" after a task "
                 "makes the learned routes far more reliable.")
    for m in d["mem_files"]:
        if m["warn"]:
            w.append(f"{m['file']}: {m['warn']}.")
    return w


def read_json(p):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def fmt_ts(ts):
    return datetime.datetime.fromtimestamp(ts).strftime("%d.%m. %H:%M") if ts else "-"


def text(d):
    out = [f"Governor report, last {d['days']} days"]
    s = d["state"]
    if s:
        out.append(f"now: {s.get('mode')} | 5h {s.get('five_hour_pct')}% | 7d {s.get('seven_day_pct')}%"
                   + (f" (pace {s['week_pace']:.1f})" if s.get("week_pace") else "")
                   + f" | ctx {s.get('ctx_tokens', 0)//1000}k" + (f" | {s['reason']}" if s.get("reason") else ""))
    b = d.get("budget")
    if b:
        out.append(budget_line(b))
    db_ = day_budget(b)
    out.append("list-price spend per day: " + (", ".join(
        f"{dd} ${usd:.2f}" + (" (over day budget)" if db_ and usd > db_ else "") for dd, usd in d["spend_days"][:14])
        or "none recorded") + (f" | day budget ${db_:.2f}" if db_ else ""))
    out.append("cost per successful task: " + (", ".join(
        f"{c} {k} ${per:.2f} ({ok}/{n} ok, {m} costed)" if per is not None else f"{c} {k} - ({m} of {n} costed)"
        for c, k, n, ok, m, _, per in d["task_cost"]) or "no tasks"))
    out.append("Savings: " + savings.text(d["savings"]).split("\n", 1)[0].split(": ", 1)[1])
    out += savings.text(d["savings"]).split("\n")[1:]
    out.append("usage by model: " + (", ".join(
        (f"{u['model']} not used" if not u["used"] else f"{u['model']} tasks {u['tasks']}") + (f" q={u['quality']}" if u["quality"] else "") + f", spawns {u['spawns']}"
        + (f", dispatcher {u['dispatcher_runs']} ${u['dispatcher_usd']:.2f}" if u["dispatcher_runs"] else "")
        + (f", {savings.fmt_tok(u['main_tokens'] + u['subagent_tokens'])} tokens ${u['usd']:.2f}"
           if u["main_tokens"] + u["subagent_tokens"] else "") for u in d["model_usage"]) or "none logged"))
    out.append("skills: " + (", ".join(f"{n} x{c}" for n, c, _ in d["skills"]) or "none logged"))
    if d.get("overhead"):
        out += overhead.text(d["overhead"]).split("\n")
    out.append("agents: " + (", ".join(f"{n} ({m}/{e}) x{c}" for n, m, e, c, _ in d["agents"]) or "none logged"))
    out.append("tasks by model/effort: " + (", ".join(
        f"{c} x{n} q={q:.1f}" if q else f"{c} x{n}" for c, n, q, _ in d["by_model"]) or "none logged"))
    out.append("speed (median per task): " + (", ".join(f"{c} {dur(m)} (n={n})" for c, n, m, *_ in d["speed"]) or "not measured yet"))
    routes = (d["policy"].get("route") or {})
    out.append("learned routes: " + (", ".join(f"{t}->{r['combo']}" for t, r in sorted(routes.items())) or "none yet"))
    for m in d["mem_files"]:
        out.append(f"memory: {m['file']} {m['lines']} lines ~{m['tokens']} tok ({m['loads']})" + (f" WARN {m['warn']}" if m["warn"] else ""))
    out.append("memory writes: " + (", ".join(f"{n} x{c}" for n, _, c, _ in d["mem_writes"]) or "none logged"))
    cat = d["catalogue"].get("models", {})
    out.append("models: " + ", ".join(f"{k} ${m['input']:g}/${m['output']:g}" for k, m in cat.items())
               + f" (verified {d['catalogue'].get('verified', '?')})")
    out += [f"WARNING: {x}" for x in d["warnings"]]
    if "detail" in d:
        x = d["detail"]
        q1 = lambda v: f"{v:.1f}" if v is not None else "-"
        out.append("per day: " + (", ".join(f"{dd} {n} tasks q={q1(q)}" for dd, n, q, *_ in x["per_day"][-14:]) or "none"))
        out.append("by level: " + (", ".join(f"L{lv} {c} x{n} q={q1(q)}" for lv, c, n, q, _ in x["by_level"]) or "none"))
        out.append("escalated/weak/failed: " + (", ".join(f"{t} on {c} x{n}" for t, c, n in x["escalations"]) or "none"))
        out.append("rated <= 2: " + (", ".join(f"{fmt_ts(ts)} {t} {c} q={qq}" for ts, t, _, c, qq, *_ in x["low_rated"][:10]) or "none"))
        out.append("sessions: " + (", ".join(f"{fmt_ts(a)}-{fmt_ts(b)[-5:]} ctx {(ctx or 0)//1000}k ${cost or 0:.2f} {nt} tasks"
                                            for _, a, b, _, ctx, cost, _, _, _, nt in x["sessions"][:10]) or "none"))
        tot = sum(n for _, n in x["modes"])
        out.append("time in mode: " + (", ".join(f"{m} {n / tot * 100:.0f}%" for m, n in x["modes"]) if tot else "no data"))
        out.append("corrections: " + (", ".join(f"{w} x{n}" for w, n, _ in x["corrections"]) or "none"))
        busiest = sorted(((n, WEEKDAYS[wd], hr) for wd, row in enumerate(x["grid"]) for hr, n in enumerate(row) if n), reverse=True)[:3]
        out.append("busiest hours: " + (", ".join(f"{wd} {hr:02d}:00" for _, wd, hr in busiest) or "no data"))
    return "\n".join(out)


SAVINGS_NOTE = ("Calculated by savings.py from your Claude Code transcripts (token usage per message and model), "
                "the ledger and models.json list prices; a source without data shows \"not measured\". The comparison "
                "prices the same tokens at Opus 5.5, so it assumes the same work would take as many tokens on Opus. "
                "\"Tokens\" are tokens Opus did not process; $ is list price incl. cache writes and re-reads, not your "
                "bill. The skill's own overhead and too-cheap first attempts are subtracted.")
USAGE_HEAD = ["Model", "Main-session tokens", "Subagent tokens", "List-price $", "Tasks logged", "Avg quality",
              "Subagent spawns", "Dispatcher runs"]


def usage_cells(u, qf):
    return (savings.fmt_tok(u["main_tokens"]), savings.fmt_tok(u["subagent_tokens"]), f"{u['usd']:.2f}", u["tasks"],
            qf(u["quality"]), u["spawns"], u["dispatcher_runs"])


def savings_rows(sv):
    nm = lambda s, k: savings.fmt_usd(s[k]) if s["basis"] != "not measured" else "-"
    rows = [(s["label"], s["basis"], s["count"], nm(s, "with_usd"), nm(s, "without_usd"),
             savings.fmt_tok(s["tokens"]) if s["tokens"] is not None else "-",
             savings.fmt_usd(s["usd"]) if s["basis"] != "not measured" else "not measured",
             s["method"] + (f" ({s['note']})" if s["note"] else "")) for s in sv["sources"]]
    o = sv.get("overhead") or {}
    rows.append(("Skill overhead", "file sizes and calls" if o.get("tokens") is not None else "not measured",
                 f"{o.get('sessions', 0)} sessions, {o.get('tasks', 0)} task.py calls",
                 savings.fmt_usd(-o["usd"]) if o.get("usd") is not None else "-", "$0.00" if o.get("usd") is not None else "-",
                 savings.fmt_tok(o.get("tokens")), savings.fmt_usd(o.get("usd")), o.get("method", "")))
    c = sv.get("compare") or {}
    rows.append(("Net", "calculated" if sv.get("measured") else "not measured", "",
                 savings.fmt_usd(c.get("with_usd")) if c else "-", savings.fmt_usd(c.get("without_usd")) if c else "-",
                 savings.fmt_tok(sv.get("net_tokens")), savings.fmt_usd(sv.get("net_usd")), ""))
    return rows


SAVINGS_HEAD = ["Source", "Data", "Count", "With skill $", "Without (all-Opus) $", "Tokens saved", "Saved $", "How it is calculated"]


def savings_md(sv, tbl):
    return f"_{SAVINGS_NOTE}_\n\n**{savings.compare_line(sv)}**\n\n" + tbl(SAVINGS_HEAD, savings_rows(sv))


OVERHEAD_HEAD = ["Plugin or skill", "Kind", "Skills", "~tokens per session", "Uses recorded"]


def overhead_rows(o):
    return [(r["name"], overhead.KINDS[r["kind"]] + (" + MCP servers" if r["mcp"] else ""), r["skills"], r["tokens"],
             r["uses"] or "no use recorded") for r in o["groups"]]


def overhead_intro(o):
    return (f"{len(o['skills'])} skills add ~{o['total_tokens']:,} tokens to every session (estimate). Use: "
            + overhead.period(o) + " " + " ".join(overhead.notes(o)))


def overhead_parts(o):
    return [(k, f"{v:,}" if v is not None else "not measured", r) for k, v, r in overhead.part_rows(o)]


def overhead_md(o, tbl):
    return (f"_{overhead_intro(o)}_\n\n" + tbl(OVERHEAD_HEAD, overhead_rows(o)) + "\n"
            + tbl(["Startup part", "Tokens", "Note"], overhead_parts(o)))


def markdown(d):
    """Markdown note (Obsidian-friendly: YAML frontmatter, plain tables)."""
    def tbl(head, rows):
        if not rows:
            return "_No data yet._\n"
        cell = lambda v: str(v).replace("|", "\\|")
        return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
                         + ["| " + " | ".join(cell(c) for c in r) + " |" for r in rows]) + "\n"
    s = d["state"] or {}
    pct = lambda v: f"{v:.0f}%" if v is not None else "-"
    q1 = lambda v: f"{v:.1f}" if v else "-"
    routes = d["policy"].get("route") or {}
    out = ["---", "tags: [token-warden, report]", f"generated: {datetime.datetime.now():%Y-%m-%d %H:%M}",
           f"period_days: {d['days']}", "---", "", "# Token Warden report", "",
           f"**Now:** {s.get('mode', '-')}" + (f" ({s['reason']})" if s.get("reason") else "")
           + f" · 5-hour {pct(s.get('five_hour_pct'))} · weekly {pct(s.get('seven_day_pct'))}"
           + (f" (pace {s['week_pace']:.1f})" if s.get("week_pace") else "") + " · "
           f"context {(s.get('ctx_tokens') or 0) // 1000}k", "",
           *[f"> [!warning] {x}" for x in d["warnings"]], "",
           "## Savings", savings_md(d["savings"], tbl),
           "## Usage by model", tbl(USAGE_HEAD, [(u["model"] + ("" if u["used"] else " (not used)"), *usage_cells(u, q1))
                                                 for u in d["model_usage"]]),
           "## Quality by model / effort", tbl(["Model / effort", "Tasks", "Success", "Avg quality"],
               [(c, n, pct((ok or 0) * 100), q1(q)) for c, n, q, ok in d["by_model"]]),
           "## Tasks by type", tbl(["Task type", "Model / effort", "Runs", "Success", "Avg quality", "Rated <= 2 by user"],
               [(t, c, n, pct((ok or 0) * 100), q1(q), ub) for t, c, n, ok, q, ub, ur in d["tasks"]]),
           "## Speed by model / effort", tbl(["Model / effort", "Timed tasks", "Median", "Average", "Fastest", "Slowest"],
               [(c, n, dur(m), dur(av), dur(lo), dur(hi)) for c, n, m, av, lo, hi in d["speed"]]),
           "## Learned routes", tbl(["Task type", "Model / effort", "Why"],
               [(t, r["combo"], r.get("why", "")) for t, r in sorted(routes.items())]),
           "## Agents used", tbl(["Agent", "Model", "Effort", "Times", "Last"],
               [(n, m or "-", e or "-", c, fmt_ts(ts)) for n, m, e, c, ts in d["agents"]]),
           "## Skills used", tbl(["Skill", "Times", "Last"], [(n, c, fmt_ts(ts)) for n, c, ts in d["skills"]]),
           *(["## Startup overhead", overhead_md(d["overhead"], tbl)] if d.get("overhead") else []),
           "## Memory files", tbl(["File", "Loads into", "Lines", "~tokens", "Warning"],
               [(m["file"], m["loads"], m["lines"], m["tokens"], m["warn"] or "") for m in d["mem_files"]]),
           "## Memory writes", tbl(["File", "Tool", "Times", "Last"], [(n, t, c, fmt_ts(ts)) for n, t, c, ts in d["mem_writes"]]),
           "## Model prices", tbl(["Alias", "Model", "Input $/MTok", "Output $/MTok", "Cache read", "Used for", "Last change"],
               [(k, m["name"], f"{m['input']:g}", f"{m['output']:g}", f"{m['cache_read']:g}", m.get("used_for", ""),
                 m["history"][-1]["until"] if m.get("history") else "-") for k, m in d["catalogue"].get("models", {}).items()]),
           "## List-price spend by week", tbl(["Week", "Model", "List-price $", "Sessions"],
               [(wk, m or "?", f"{usd or 0:.2f}", n) for wk, m, usd, n in d["spend"]]),
           "## Spend per day vs budget", ((budget_line(d["budget"]) + "\n\n") if d.get("budget") else "")
               + tbl(["Day", "List-price $", "Day budget $", "Over"],
                     [(dd, f"{usd:.2f}", f"{day_budget(d.get('budget')):.2f}" if d.get("budget") else "-",
                       "yes" if d.get("budget") and usd > day_budget(d["budget"]) else "") for dd, usd in d["spend_days"]]),
           "## Cost per successful task", "Interactive tasks are costed from the session's status-line cost while "
               "they were timed; tasks without a session id, duration or status line are not costed.\n\n"
               + tbl(["Model / effort", "Kind", "Tasks", "Successes", "Costed", "List-price $", "$ per success"],
                     [(c, k, n, ok, m, f"{usd:.2f}", f"{per:.2f}" if per is not None else "-")
                      for c, k, n, ok, m, usd, per in d["task_cost"]]),
           "## Budget by day", tbl(["Day", "Max 5h", "Max weekly", "Max context", "Sessions"],
               [(dd, pct(a), pct(b), f"{(c or 0) // 1000}k", n) for dd, a, b, c, n in d["days_budget"]])]
    if "detail" in d:
        x = d["detail"]
        out += ["## Trend by day", tbl(["Day", "Tasks", "Avg quality", "Success", "Escalated", "Models"],
                    [(dd, n, q1(q), pct((ok or 0) * 100), esc, m) for dd, n, q, ok, esc, m in x["per_day"]]),
                "## Quality by level", tbl(["Level", "Model / effort", "Tasks", "Avg quality", "Success"],
                    [(lv, c, n, q1(q), pct((ok or 0) * 100)) for lv, c, n, q, ok in x["by_level"]]),
                "## Speed by task type", tbl(["Task type", "Model / effort", "Timed tasks", "Median"],
                    [(t, c, n, dur(m)) for (t, c), n, m, *_ in sorted(d["speed_by_type"], key=lambda r: (r[0][0], r[2]))]),
                "## Escalated, weak or failed", tbl(["Task type", "Model / effort", "Times"], x["escalations"]),
                "## Rated 2 or lower", tbl(["When", "Type", "Level", "Model / effort", "Quality", "Rated by", "Note"],
                    [(fmt_ts(ts), t, lv, c, qq, "you" if src == "session-user" else "Claude", note or "")
                     for ts, t, lv, c, qq, src, note in x["low_rated"]]),
                "## Sessions", tbl(["Start", "End", "Model", "Max context", "List-price $", "Cache hit", "Tasks"],
                    [(fmt_ts(a), fmt_ts(b), m or "?", f"{(ctx or 0) // 1000}k", f"{cost or 0:.2f}",
                      pct((ch or 0) * 100) if ch is not None else "-", nt) for _, a, b, m, ctx, cost, ch, _, _, nt in x["sessions"]]),
                "## Time in budget mode", tbl(["Mode", "Snapshots"], x["modes"]),
                "## Corrections", tbl(["Word", "Times", "Last"], [(w, n, fmt_ts(ts)) for w, n, ts in x["corrections"]]),
                "## Task log", tbl(["When", "Type", "Level", "Model / effort", "Quality", "Outcome", "Source", "Note"],
                    [(fmt_ts(ts), t, lv or "-", c, qq or "-", o, src, (note or "")[:80])
                     for ts, t, lv, c, qq, o, src, note, _ in x["task_log"]])]
    return "\n".join(out)


def bar(frac, color):
    if frac is None:
        return "-"
    return (f'<div class="bar"><div style="width:{max(0, min(1, frac)) * 100:.0f}%;background:{color}"></div>'
            f'<span>{frac * 100:.0f}%</span></div>')


def table(head, rows):
    h = "".join(f"<th>{html.escape(x)}</th>" for x in head)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) or \
        f'<tr><td colspan="{len(head)}" class="empty">No data yet</td></tr>'
    return f"<table><thead><tr>{h}</tr></thead><tbody>{body}</tbody></table>"


def curve_svg(points):
    if len(points) < 2:
        return '<p class="empty">Not enough status-line data for the last 48 h yet.</p>'
    t0, t1 = points[0][0], points[-1][0]
    w, h = 720, 140
    xy = " ".join(f"{(t - t0) / max(1, t1 - t0) * w:.1f},{h - p / 100 * h:.1f}" for t, p in points)
    guides = "".join(f'<line x1="0" x2="{w}" y1="{h - v / 100 * h}" y2="{h - v / 100 * h}" class="g"/>'
                     f'<text x="{w + 4}" y="{h - v / 100 * h + 4}">{v}%</text>' for v in (70, 90))
    return (f'<svg viewBox="0 0 {w + 40} {h + 18}" class="curve">{guides}'
            f'<polyline points="{xy}" fill="none" stroke="var(--accent)" stroke-width="2"/>'
            f'<text x="0" y="{h + 14}">{fmt_ts(t0)}</text><text x="{w}" y="{h + 14}" text-anchor="end">{fmt_ts(t1)}</text></svg>')


def bars_svg(rows, label, value, color="var(--accent)", fmt="{:g}", maxv=None, h=120):
    """Vertical bar chart on a fixed canvas: rows -> (label(row), value(row)). Hover shows the value;
    with up to 14 bars each one is labelled."""
    if not rows:
        return '<p class="empty">No data yet</p>'
    vals = [value(r) or 0 for r in rows]
    top = maxv or max(vals) or 1
    W = 480
    slot = W / max(len(rows), 6)
    bw = max(4, min(36, slot - 4))
    out = [f'<svg viewBox="0 0 {W} {h + 34}" class="chart"><line x1="0" x2="{W}" y1="{h + 14}" y2="{h + 14}" class="axis"/>']
    for i, (r, v) in enumerate(zip(rows, vals)):
        bh = max(v / top * h, 1 if v else 0)
        x = i * slot + (slot - bw) / 2
        out.append(f'<g><title>{html.escape(str(label(r)))}: {fmt.format(v)}</title>'
                   f'<rect x="{x:.1f}" y="{h + 14 - bh:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="3" style="fill:{color}"/></g>')
        if len(rows) <= 14:
            out.append(f'<text x="{x + bw / 2:.1f}" y="{h + 10 - bh:.1f}" text-anchor="middle" class="val">{fmt.format(v)}</text>')
        if len(rows) <= 31 and (i % max(1, len(rows) // 8) == 0):
            out.append(f'<text x="{x + bw / 2:.1f}" y="{h + 28}" text-anchor="middle">{html.escape(str(label(r))[-5:])}</text>')
    out.append("</svg>")
    return "".join(out)


def heatmap(grid):
    top = max(max(r) for r in grid) or 0
    if not top:
        return '<p class="empty">No status-line data yet</p>'
    head = "<tr><th></th>" + "".join(f"<th>{h:02d}</th>" for h in range(24)) + "</tr>"
    rows = "".join(f"<tr><th>{WEEKDAYS[i]}</th>" + "".join(
        f'<td class="hm" style="background:rgba(59,111,216,{n / top:.2f})" title="{WEEKDAYS[i]} {h:02d}:00 · {n}"></td>'
        for h, n in enumerate(row)) + "</tr>" for i, row in enumerate(grid))
    return f'<table class="heat">{head}{rows}</table>'


def html_detail(d):
    e = html.escape
    x = d["detail"]
    qcol = lambda q: "#2f9e66" if q and q >= 4 else "#d08a1c" if q and q >= 3 else "#d0453a"
    qb = lambda q: f'<b style="color:{qcol(q)}">{q:.1f}</b>' if q is not None else "-"
    tot = sum(n for _, n in x["modes"])
    mcol = {"GREEN": "#2f9e66", "AMBER": "#d08a1c", "RED": "#d0453a"}
    return "".join([
        "<h1 class='sec'>Detailed report</h1>",
        "<h2>Tasks per day</h2>",
        bars_svg(x["per_day"], lambda r: r[0], lambda r: r[1], fmt="{:.0f}"),
        "<h2>Average quality per day</h2>",
        bars_svg(x["per_day"], lambda r: r[0], lambda r: r[2], color="#2f9e66", fmt="{:.1f}", maxv=5),
        table(["Day", "Tasks", "Avg quality", "Success", "Escalated", "Models"],
              [(dd, n, qb(q), bar(ok, "var(--accent)"), esc or 0, e(m or "")) for dd, n, q, ok, esc, m in reversed(x["per_day"])]),
        "<h2>Quality by level</h2><p class='sub'>Does each complexity level get good results on the model it runs on?</p>",
        table(["Level", "Model / effort", "Tasks", "Avg quality", "Success"],
              [(lv, e(c), n, qb(q), bar(ok, "var(--accent)")) for lv, c, n, q, ok in x["by_level"]]),
        "<h2>Speed by task type</h2><p class='sub'>Median time per task type and model / effort; the same task type on two models shows the speed difference directly.</p>",
        table(["Task type", "Model / effort", "Timed tasks", "Median", "Average"],
              [(e(t), e(c), n, f"<b>{dur(m)}</b>", dur(av)) for (t, c), n, m, av, _, _ in sorted(d["speed_by_type"], key=lambda r: (r[0][0], r[2]))]),
        "<h2>Escalated, weak or failed</h2><p class='sub'>Where the first choice was not enough. Many rows for one task type mean its route should start higher.</p>",
        table(["Task type", "Model / effort", "Times"], [(e(t), e(c), n) for t, c, n in x["escalations"]]),
        "<h2>Rated 2 or lower</h2>",
        table(["When", "Type", "Level", "Model / effort", "Quality", "Rated by", "Note"],
              [(fmt_ts(ts), e(t), lv or "-", e(c), f'<span class="warn">{qq}</span>', "you" if src == "session-user" else "Claude",
                e(note or "")) for ts, t, lv, c, qq, src, note in x["low_rated"]]),
        "<h2>Sessions</h2><p class='sub'>From status-line snapshots. List price is what the status line reported, not your bill.</p>",
        table(["Start", "End", "Model", "Max context", "List-price $", "Cache hit", "Cold refreshes", "Tasks"],
              [(fmt_ts(a), fmt_ts(b), e(m or "?"), f"{(ctx or 0) // 1000}k", f"{cost or 0:.2f}",
                bar(ch, "#2f9e66") if ch is not None else "-", cold or 0, nt)
               for _, a, b, m, ctx, cost, ch, cold, _, nt in x["sessions"]]),
        "<h2>When you work</h2><p class='sub'>Status-line refreshes by weekday and hour (darker = more activity). "
        "The 5-hour window drains fastest when your heavy hours overlap.</p>",
        heatmap(x["grid"]),
        "<h2>Tasks by hour</h2>",
        bars_svg(x["task_hours"], lambda r: f"{r[0]:02d}:00", lambda r: r[1], fmt="{:.0f}"),
        "<h2>Cache by day</h2><p class='sub'>A low hit ratio or many cold refreshes means context is being rebuilt (model switches, long pauses, compaction).</p>",
        table(["Day", "Avg hit ratio", "Cold refreshes", "Refreshes"],
              [(dd, bar(h, "#2f9e66"), cold or 0, n) for dd, h, cold, n in x["cache_by_day"]]),
        "<h2>Time in budget mode</h2>",
        table(["Mode", "Share", "Snapshots"],
              [(f'<b style="color:{mcol.get(m, "#888")}">{e(m)}</b>', bar(n / tot, mcol.get(m, "#888")), n) for m, n in x["modes"]]),
        "<h2>Corrections</h2><p class='sub'>Words in your prompts that signal pushback (only the word is stored).</p>",
        table(["Word", "Times", "Last"], [(e(w), n, fmt_ts(ts)) for w, n, ts in x["corrections"]]),
        "<h2>Task log</h2><p class='sub'>Newest first, up to 300.</p>",
        table(["When", "Type", "Level", "Model / effort", "Quality", "Outcome", "Source", "$", "Note"],
              [(fmt_ts(ts), e(t or ""), lv or "-", e(c or ""), qb(qq) if qq else "-", e(o or ""), e(src or ""),
                f"{usd:.2f}" if usd else "", e((note or "")[:120])) for ts, t, lv, c, qq, o, src, note, usd in x["task_log"]]),
    ])


def section(sid, title, body, sub="", folded=False):
    """One report section: open by default, or folded into <details> for tables you rarely need."""
    head = f"<h2>{html.escape(title)}</h2>" + (f"<p class='sub'>{sub}</p>" if sub else "")
    if folded:
        return (f"<details id='{sid}' class='sec'><summary>{html.escape(title)}</summary>"
                + (f"<p class='sub'>{sub}</p>" if sub else "") + body + "</details>")
    return f"<section id='{sid}'>{head}{body}</section>"


def group(gid, title, *items):
    return f"<div class='group' id='{gid}'><h1 class='grp'>{html.escape(title)}</h1>{''.join(items)}</div>"


def glance(d):
    """Plain-language summary at the top: where you stand and what to look at."""
    s = d["state"] or {}
    tasks = sum(r[1] for r in d["by_model"])
    q = [r[2] * r[1] for r in d["by_model"] if r[2]]
    avg_q = sum(q) / sum(r[1] for r in d["by_model"] if r[2]) if q else None
    sv = d["savings"]
    out = []
    if s.get("mode"):
        out.append(f"Budget mode is <b>{html.escape(s['mode'])}</b>"
                   + (f" ({html.escape(s['reason'])})" if s.get("reason") else "") + ".")
    out.append(f"In the last {d['days']} days you logged <b>{tasks}</b> task{'s' if tasks != 1 else ''}"
               + (f" with an average quality of <b>{avg_q:.1f}/5</b>" if avg_q else "") + ".")
    if sv.get("measured"):
        out.append(f"Net savings against an all-Opus setup: <b>~{html.escape(savings.fmt_usd(sv['net_usd']))}</b> "
                   f"(~{html.escape(savings.fmt_tok(sv['net_tokens']))} tokens), after the skill's own overhead.")
    else:
        out.append("Savings are not measured yet: they appear once subagents, the switch guard or the dispatcher have run.")
    if d["warnings"]:
        out.append(f"<b>{len(d['warnings'])}</b> setup note{'s' if len(d['warnings']) != 1 else ''} below need a look.")
    return "<p class='glance'>" + " ".join(out) + "</p>"


def savings_cards(sv):
    """Savings as cards (one per source, net last) plus the full table and method folded below."""
    cards = []
    for s in sv["sources"]:
        nm = s["basis"] == "not measured"
        val = "not measured" if nm else savings.fmt_usd(s["usd"])
        cls = "nm" if nm else "neg" if (s["usd"] or 0) < 0 else "pos"
        cards.append((s["label"], val, "" if nm else f"n={s['count']}"
                      + (f" · {savings.fmt_tok(s['tokens'])} tok" if s["tokens"] is not None else ""), cls))
    o = sv.get("overhead") or {}
    if o.get("usd") is not None:
        cards.append(("Skill overhead", savings.fmt_usd(o["usd"]), f"{o['sessions']} sessions · {o['tasks']} task.py calls", "neg"))
    net = sv.get("net_usd")
    cards.append(("Net", savings.fmt_usd(net),
                  f"{savings.fmt_tok(sv['net_tokens'])} tokens" if sv.get("measured") else "",
                  "nm" if net is None else "net neg" if net < 0 else "net pos"))
    e = html.escape
    grid = "<div class='kpis'>" + "".join(
        f"<div class='kpi {c}'><span>{e(k)}</span><b>{e(v)}</b><small>{e(sm)}</small></div>" for k, v, sm, c in cards) + "</div>"
    method = ("<details class='how'><summary>How each number is calculated</summary>"
              + table(SAVINGS_HEAD, [tuple(f"<b>{e(str(c))}</b>" if r[0] == "Net" else e(str(c)) for c in r)
                                     for r in savings_rows(sv)]) + "</details>")
    return grid + method


def hbars_svg(rows, fmt="{:g}", maxv=None, signed=False, label_w=150):
    """Horizontal bars: rows -> (label, value, tooltip). signed=True draws a diverging chart around a zero
    line (blue = saving, red = cost). Values are labelled at the bar end; hover shows the tooltip."""
    rows = [r for r in rows if r[1] is not None]
    f = fmt if callable(fmt) else fmt.format
    if not rows:
        return '<p class="empty">No data yet</p>'
    e = html.escape
    w, rh = 300, 26
    top = maxv or max(abs(v) for _, v, _ in rows) or 1
    neg = signed and any(v < 0 for _, v, _ in rows)
    zero = w / 2 if neg else 0
    span = w / 2 if neg else w
    h = rh * len(rows)
    out = [f'<svg viewBox="0 0 {label_w + w + 64} {h + 4}" class="hbars" role="img">']
    if neg:
        out.append(f'<line x1="{label_w + zero}" x2="{label_w + zero}" y1="0" y2="{h}" class="zero"/>')
    for i, (lab, v, tip) in enumerate(rows):
        y = i * rh + 4
        bw = max(abs(v) / top * span, 2 if v else 0)
        x = label_w + (zero - bw if v < 0 else zero)
        cls = "neg" if signed and v < 0 else "pos"
        out.append(f'<text x="{label_w - 8}" y="{y + 13}" text-anchor="end" class="lab">{e(str(lab))}</text>')
        out.append(f'<g><title>{e(str(tip or lab))}</title><rect x="{label_w - 4}" y="{y - 3}" width="{w + 64}" height="{rh}" class="hit"/>'
                   f'<rect x="{x:.1f}" y="{y}" width="{bw:.1f}" height="16" rx="4" class="{cls}"/></g>')
        tx = x - 6 if v < 0 else x + bw + 6
        out.append(f'<text x="{tx:.1f}" y="{y + 13}" text-anchor="{"end" if v < 0 else "start"}" class="val">{e(f(v))}</text>')
    out.append("</svg>")
    return "".join(out)


def charts_row(*charts):
    """Charts side by side on wide screens, stacked on narrow ones."""
    return "<div class='charts'>" + "".join(f"<figure><figcaption>{html.escape(t)}</figcaption>{c}</figure>"
                                            for t, c in charts) + "</div>"


def compare_chart(sv, whole=False):
    """With the skill vs without it (everything on Opus medium): the work the skill changed, or (whole=True)
    all usage since the skill was installed."""
    c = sv.get("spend") if whole else sv.get("compare")
    if not c:
        return '<p class="empty">Not measured yet.</p>'
    what = "All usage since install" if whole else "Work the skill changed"
    return hbars_svg([("With the skill", c["with_usd"], f"{what}, with the skill: {savings.fmt_usd(c['with_usd'])}"),
                      ("Without (all-Opus)", c["without_usd"], f"{what}, without the skill: "
                                                                f"{savings.fmt_usd(c['without_usd'])} (same tokens at Opus prices)")],
                     fmt=savings.fmt_usd, label_w=140)


def savings_chart(sv):
    short = dict(delegation="Delegation", context="Context kept out", cache="Cache protection",
                 dispatcher="Dispatcher", escalations="Escalations")
    rows = [(short.get(s["key"], s["label"]), s["usd"], f"{s['label']}: {savings.fmt_usd(s['usd'])}, n={s['count']} ({s['basis']})")
            for s in sv["sources"] if s["basis"] != "not measured"]
    o = sv.get("overhead") or {}
    if o.get("usd") is not None:
        rows.append(("Skill overhead", o["usd"], f"Skill overhead: {savings.fmt_usd(o['usd'])}"))
    if sv.get("measured"):
        rows.append(("Net", sv["net_usd"], f"Net: {savings.fmt_usd(sv['net_usd'])}"))
    if not rows:
        return '<p class="empty">Not measured yet.</p>'
    return hbars_svg(rows, fmt=savings.fmt_usd, signed=True)


def html_report(d):
    e = html.escape
    s = d["state"] or {}
    mode = s.get("mode", "-")
    mcol = {"GREEN": "#2f9e66", "AMBER": "#d08a1c", "RED": "#d0453a"}.get(mode, "#888")
    qcol = lambda q: "#2f9e66" if q and q >= 4 else "#d08a1c" if q and q >= 3 else "#d0453a"
    qfmt = lambda q: f'<b style="color:{qcol(q)}">{q:.1f}</b>' if q else "-"
    routes = d["policy"].get("route") or {}
    css = """
    :root{--fg:#191919;--mut:#666;--line:#e4e6ea;--bg:#fff;--card:#f7f8fa;--accent:#257de0;--good:#0aac23;--bad:#ec4647}
    @media(prefers-color-scheme:dark){:root{--fg:#e8e9ec;--mut:#9aa0aa;--line:#2c3038;--bg:#16181c;--card:#1e2126;--accent:#338ced;--bad:#eb6263}}
    *{box-sizing:border-box}html{scroll-behavior:smooth;scroll-padding-top:56px}
    body{font:14px/1.55 system-ui,Segoe UI,sans-serif;color:var(--fg);background:var(--bg);max-width:1040px;margin:0 auto;padding:0 20px 48px}
    nav{position:sticky;top:0;z-index:5;background:var(--bg);border-bottom:1px solid var(--line);display:flex;gap:4px;
        flex-wrap:wrap;padding:10px 0;margin-bottom:20px}
    nav a{color:var(--mut);text-decoration:none;padding:4px 10px;border-radius:14px;font-size:13px}
    nav a:hover{background:var(--card);color:var(--fg)}nav b{margin-right:10px;align-self:center}
    h1{font-size:22px;margin:0 0 4px}h2{font-size:15px;margin:28px 0 6px}p.sub{color:var(--mut);margin:0 0 12px;font-size:13px}
    h1.grp{font-size:18px;margin:44px 0 4px;padding-top:16px;border-top:2px solid var(--line)}
    .glance{background:var(--card);border-left:4px solid var(--accent);border-radius:6px;padding:12px 16px;margin:16px 0;font-size:15px}
    .kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;margin:8px 0}
    .kpi{background:var(--card);border-radius:8px;padding:12px 14px;border-top:3px solid transparent}
    .kpi b{display:block;font-size:20px;font-variant-numeric:tabular-nums}.kpi span{color:var(--mut);font-size:12px}
    .kpi small{color:var(--mut);font-size:12px}.kpi.pos b{color:var(--good)}.kpi.neg b{color:var(--bad)}.kpi.nm b{color:var(--mut);font-size:15px}
    .kpi.net{border-top-color:var(--accent)}
    table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;margin:4px 0 8px}
    th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line);vertical-align:top}
    th{color:var(--mut);font-weight:500;font-size:12px}tbody tr:hover{background:var(--card)}td.empty,p.empty{color:var(--mut)}
    .bar{position:relative;background:var(--line);border-radius:3px;height:16px;min-width:90px}.bar div{height:100%;border-radius:3px}
    .bar span{position:absolute;left:6px;top:0;font-size:11px;line-height:16px}
    .warn{color:var(--bad)}.curve{width:100%;max-width:760px}.curve text{font-size:10px;fill:var(--mut)}.curve .g{stroke:var(--line);stroke-dasharray:4 3}
    .note{background:#fff4e0;color:#7a4b00;border-radius:8px;padding:10px 14px;margin:8px 0 0}
    @media(prefers-color-scheme:dark){.note{background:#3a2a0e;color:#f3c77a}}
    details.sec,details.how{background:var(--card);border-radius:8px;padding:10px 14px;margin:10px 0}
    details summary{cursor:pointer;font-weight:600}details[open] summary{margin-bottom:8px}details.how{font-size:13px}
    pre{background:var(--card);padding:10px;border-radius:6px;overflow:auto;font-size:12px}
    .chart{width:100%;max-width:640px;display:block;margin:4px 0 12px}.chart text{font-size:11px;fill:var(--mut)}.chart .axis{stroke:var(--line)}
    h1.sec{font-size:18px;margin:44px 0 0;padding-top:16px;border-top:2px solid var(--line)}
    table.heat{width:auto;border-collapse:separate;border-spacing:2px}table.heat th{font-size:10px;padding:0 2px;border:0}
    td.hm{width:22px;height:16px;padding:0;border-radius:3px;border:1px solid var(--line)}
    .charts{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:16px;margin:8px 0 4px}
    figure{margin:0;background:var(--card);border-radius:8px;padding:10px 12px}.charts figure:only-child{max-width:620px}figcaption{font-size:12px;color:var(--mut);margin-bottom:6px}
    .hbars{width:100%;max-width:640px;display:block}.hbars text{font-size:12px}.hbars .lab{fill:var(--fg)}.hbars .val{fill:var(--mut)}
    .hbars .pos{fill:var(--accent)}.hbars .neg{fill:var(--bad)}.hbars .zero{stroke:var(--mut);stroke-width:1}
    .hbars .hit{fill:transparent}.hbars g:hover .hit{fill:var(--line)}.chart rect:hover{opacity:.75}
    @media print{nav{display:none}details{display:block}}
    """
    kpis = [("Budget mode", f'<b style="color:{mcol}">{e(mode)}</b>'),
            ("5-hour window", f"<b>{s.get('five_hour_pct', '-')}%</b>" if s.get("five_hour_pct") is not None else "<b>-</b>"),
            ("Weekly window", (f"<b>{s.get('seven_day_pct', '-')}%</b>" + (f"<small>pace {s['week_pace']:.1f}</small>" if s.get("week_pace") else ""))
             if s.get("seven_day_pct") is not None else "<b>-</b>"),
            ("Net savings", f"<b>{e(savings.fmt_usd(d['savings'].get('net_usd')))}</b>"
             + (f"<small>~{e(savings.fmt_tok(d['savings']['net_tokens']))} tokens</small>" if d["savings"].get("measured") else "")),
            ("Tasks logged", f"<b>{sum(r[1] for r in d['by_model'])}</b>"),
            ("Agent spawns", f"<b>{sum(r[3] for r in d['agents'])}</b>")]
    nav = [("overview", "Overview"), ("g-savings", "Savings"), ("g-models", "Models"), ("g-tasks", "Tasks"),
           ("g-cost", "Cost"), ("g-context", "Context"), ("g-system", "System")] + \
          ([("detail", "Detailed")] if "detail" in d else [])
    tot_use = sum(u["main_tokens"] + u["subagent_tokens"] for u in d["model_usage"]) or 1
    parts = [
        "<nav><b>Token Warden</b>" + "".join(f"<a href='#{i}'>{t}</a>" for i, t in nav) + "</nav>",
        f"<div id='overview'><h1>Token Warden report</h1><p class='sub'>Last {d['days']} days"
        f"{' · detailed' if 'detail' in d else ''} · generated {datetime.datetime.now():%d.%m.%Y %H:%M} · "
        "all $ are list prices, not your bill</p>",
        glance(d),
        '<div class="kpis">' + "".join(f'<div class="kpi"><span>{k}</span>{v}</div>' for k, v in kpis) + "</div>",
        "".join(f'<p class="note">⚠ {e(x)}</p>' for x in d["warnings"]),
        section("window", "5-hour window, last 48 h", curve_svg(d["curve"]),
                "Dashed lines: 70 % (AMBER) and 90 % (RED)."), "</div>",
        group("g-savings", "Savings",
              section("savings", "Savings vs all-Opus", savings_cards(d["savings"]) + charts_row(
                  ("Work the skill changed: with vs without, list-price $" + (f" ({d['savings']['compare']['pct']:.0f}% less)"
                   if (d["savings"].get("compare") or {}).get("pct") is not None else ""), compare_chart(d["savings"])),
                  ("All usage since install: with vs without, list-price $", compare_chart(d["savings"], whole=True)))
                  + charts_row(("Saved $ by source (blue saves, red costs)", savings_chart(d["savings"])))
                  + f"<p class='sub'>{e(savings.compare_line(d['savings']))}. Only the work the skill changed is "
                  "compared; the rest of a session costs the same either way.</p>", e(SAVINGS_NOTE))),
        group("g-models", "Models",
              charts_row(
                  ("Tokens by model (main session + subagents)",
                   hbars_svg([(u["model"], u["main_tokens"] + u["subagent_tokens"],
                               f"{u['model']}: {savings.fmt_tok(u['main_tokens'])} main, "
                               f"{savings.fmt_tok(u['subagent_tokens'])} subagents")
                              for u in d["model_usage"] if u["main_tokens"] + u["subagent_tokens"]],
                             fmt=savings.fmt_tok, label_w=110)),
                  ("List-price $ by model", hbars_svg([(u["model"], u["usd"], f"{u['model']}: ${u['usd']:.2f}")
                                                       for u in d["model_usage"] if u["usd"]],
                                                      fmt=savings.fmt_usd, label_w=110))),
              charts_row(
                  ("Average quality by model / effort (1-5)",
                   hbars_svg([(c, q, f"{c}: quality {q:.1f} over {n} tasks") for c, n, q, ok in d["by_model"] if q],
                             fmt="{:.1f}", maxv=5, label_w=110))),
              section("usage", "Usage by model", table(
                  ["Model", "Share of tokens"] + USAGE_HEAD[1:],
                  [(f"<b>{e(u['model'])}</b>" + ("" if u["used"] else " <span class='sub'>not used</span>"), bar((u["main_tokens"] + u["subagent_tokens"]) / tot_use, "var(--accent)"),
                    *usage_cells(u, qfmt)) for u in d["model_usage"]]),
                  "Every model used in the period. Tokens and $ come from your Claude Code transcripts (incl. cache "
                  "reads and writes; $ adds dispatcher runs); tasks from your task log; spawns from the usage hook "
                  "(\"inherit\" runs on the main model)."),
              section("quality", "Quality by model / effort", table(
                  ["Model / effort", "Tasks", "Success", "Avg quality (1-5)"],
                  [(e(c), n, bar(ok, "var(--accent)"), qfmt(q)) for c, n, q, ok in d["by_model"]])),
              section("speed", "Speed by model / effort", table(
                  ["Model / effort", "Timed tasks", "Median", "Average", "Fastest", "Slowest", "Median vs fastest"],
                  [(e(c), n, f"<b>{dur(m)}</b>", dur(av), dur(lo), dur(hi),
                    f"{m / d['speed'][0][2]:.1f}×" if d["speed"][0][2] else "-") for c, n, m, av, lo, hi in d["speed"]]),
                  "Time from the routing decision to the logged result (dispatcher: the run's own duration). "
                  "Includes tool calls and your replies, so compare like with like."),
              section("prices", "Model prices", table(
                  ["Alias", "Model", "Input $/MTok", "Output $/MTok", "Cache read", "vs Haiku", "Used for", "Price history"],
                  [(e(k), e(m["name"]), f"{m['input']:g}", f"{m['output']:g}", f"{m['cache_read']:g}",
                    f"{m['input'] / (d['catalogue']['models'].get('haiku', {}).get('input') or 1):.0f}×", e(m.get("used_for", "")),
                    e("; ".join(f"until {h['until']}: {h['input']:g}/{h['output']:g}" for h in m.get("history", []))) or "-")
                   for k, m in d["catalogue"].get("models", {}).items()]),
                  "From models.json (verified " + e(d["catalogue"].get("verified", "?")) + "); the nightly check compares "
                  "them with Anthropic's pricing page.", folded=True)),
        group("g-tasks", "Tasks and routing",
              charts_row(
                  ("Tasks per day", bars_svg(d["tasks_day"], lambda r: r[0], lambda r: r[1], fmt="{:.0f}")),
                  ("Tasks by type", hbars_svg(sorted(((t, n, f"{t}: {n} tasks") for t, n in d["tasks_type"]),
                                                     key=lambda r: -r[1]), fmt="{:.0f}", label_w=130))),
              section("tasks", "Tasks by type", table(
                  ["Task type", "Model / effort", "Runs", "Success", "Avg quality", "Your ratings", "Rated ≤ 2", "Learned route"],
                  [(e(t), e(c), n, bar(ok, "var(--accent)"), qfmt(q), ur, f'<span class="warn">{ub}</span>' if ub else 0,
                    "✓" if (routes.get(t) or {}).get("combo") == c else "") for t, c, n, ok, q, ub, ur in d["tasks"]])),
              section("routes", "Learned routes", table(
                  ["Task type", "Model / effort", "Why", "Evidence"],
                  [(e(t), f"<b>{e(r['combo'])}</b>", e(r.get("why", "")),
                    e(f"{r['evidence'].get('n')} runs, {r['evidence'].get('ok', 0) * 100:.0f}% ok, q {r['evidence'].get('q')}"))
                   for t, r in sorted(routes.items())]), "Routes the nightly learner proved on your own tasks."),
              section("agents", "Agents used", table(
                  ["Agent", "Model", "Effort", "Times", "Last"],
                  [(e(n), e(m or "-"), e(ef or "-"), c, fmt_ts(ts)) for n, m, ef, c, ts in d["agents"]])),
              section("skills", "Skills used", table(["Skill", "Times", "Last"],
                                                     [(e(n), c, fmt_ts(ts)) for n, c, ts in d["skills"]]), folded=True),
              *([section("overhead", "Startup overhead: skills and plugins", charts_row(
                  ("No use recorded, most expensive first (~tokens per session)",
                   hbars_svg([(r["name"], r["tokens"], f"{r['name']}: ~{r['tokens']} tokens, {r['skills']} skills")
                              for r in d["overhead"]["unused"][:10]], fmt="{:.0f}", label_w=170)))
                  + table(["Startup part", "Tokens", "Note"], [[e(str(c)) for c in r] for r in overhead_parts(d["overhead"])])
                  + table(OVERHEAD_HEAD, [[e(str(c)) for c in r] for r in overhead_rows(d["overhead"])]),
                  e(overhead_intro(d["overhead"])), folded=True)] if d.get("overhead") else []),
              section("dispatcher", "Dispatcher runs", table(
                  ["Task type", "Model / effort", "Runs", "Succeeded", "List-price $"],
                  [(e(t), e(c), n, ok, f"{usd or 0:.2f}") for t, c, n, ok, usd in d["dispatcher"]]), folded=True)),
        group("g-cost", "Cost and budget",
              charts_row(
                  ("List-price spend per day ($)", bars_svg(list(reversed(d["spend_days"])), lambda r: r[0], lambda r: r[1],
                                                           fmt="{:.2f}")),
                  ("Highest weekly window per day (%)", bars_svg(
                      [r for r in reversed(d["days_budget"]) if r[2] is not None], lambda r: r[0], lambda r: r[2],
                      fmt="{:.0f}", maxv=100))),
              section("spend-day", "Spend per day vs budget", table(
                  ["Day", "List-price $", "Day budget $", ""],
                  [(dd, f"{usd:.2f}", f"{day_budget(d['budget']):.2f}" if d.get("budget") else "-",
                    bar(usd / day_budget(d["budget"]), "#d0453a" if usd > day_budget(d["budget"]) else "var(--accent)")
                    if d.get("budget") else "") for dd, usd in d["spend_days"]]),
                  (e(budget_line(d["budget"])) if d.get("budget") else "No dollar budget set (config.py set budget_usd 50).")
                  + " Per session, the cost increase the status line reported that day, plus dispatcher runs."),
              section("task-cost", "Cost per successful task", table(
                  ["Model / effort", "Kind", "Tasks", "Successes", "Costed", "List-price $", "$ per success"],
                  [(e(c), k, n, ok, m, f"{usd:.2f}", f"<b>{per:.2f}</b>" if per is not None else "-")
                   for c, k, n, ok, m, usd, per in d["task_cost"]]),
                  "Dispatcher runs carry their own cost. Interactive tasks are costed from the session's status-line cost "
                  "while they were timed; without a session id, a duration or a status line (e.g. the desktop app) they are not costed."),
              section("spend-week", "List-price spend by week", table(
                  ["Week", "Model", "List-price $", "Sessions"],
                  [(e(wk), e(m or "?"), f"{usd or 0:.2f}", n) for wk, m, usd, n in d["spend"]]),
                  "Per session, the highest cost the status line reported.", folded=True),
              section("budget-day", "Budget by day", table(
                  ["Day", "Max 5h %", "Max weekly %", "Max context", "Sessions"],
                  [(dd, f"{a:.0f}" if a is not None else "-", f"{b:.0f}" if b is not None else "-",
                    f"{(c or 0) // 1000}k", n) for dd, a, b, c, n in d["days_budget"]]), folded=True)),
        group("g-context", "Context and memory",
              section("memory", "Memory files", table(
                  ["File", "Loads into", "Lines", "KB", "~tokens", "Modified", "Warning"],
                  [(e(m["file"]), e(m["loads"]), m["lines"], f"{m['kb']:.1f}", m["tokens"],
                    m["modified"].strftime("%d.%m.%Y %H:%M"), f'<span class="warn">{e(m["warn"])}</span>')
                   for m in d["mem_files"]]), "These load into prompts and cost tokens every time (~tokens is an estimate)."),
              section("mem-writes", "Memory writes", table(
                  ["File", "Tool", "Times", "Last"], [(e(n), e(t), c, fmt_ts(ts)) for n, t, c, ts in d["mem_writes"]]),
                  folded=True)),
        group("g-system", "System",
              section("retro", "Nightly retro log", f"<pre>{e(chr(10).join(d['retro_log'])) or 'No runs yet'}</pre>",
                      folded=True)),
    ]
    if "detail" in d:
        parts.append(f"<div id='detail'>{html_detail(d)}</div>")
    return (f"<!DOCTYPE html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>Token Warden report</title><style>{css}</style></head><body>{''.join(parts)}</body></html>")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--open", action="store_true")
    ap.add_argument("--text", action="store_true")
    ap.add_argument("--md", metavar="DIR", help="write a Markdown note into DIR (e.g. an Obsidian vault)")
    ap.add_argument("--detailed", action="store_true", help="add the detailed sections")
    ap.add_argument("--csv", metavar="DIR", help="export the raw ledger tables as CSV files into DIR")
    ap.add_argument("--json", metavar="FILE", help="export the computed report as JSON")
    ap.add_argument("--out", metavar="FILE", help="write the HTML report here instead of ~/.claude/governor/report.html")
    ap.add_argument("--show-paths", action="store_true",
                    help="show real memory-file paths (they contain project names); default: anonymous labels")
    a = ap.parse_args()
    global SHOW_PATHS
    SHOW_PATHS = a.show_paths
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if a.csv:
        for f in export_csv(a.csv, a.days):
            print(f"csv: {f}")
        return
    d = collect(a.days)
    if a.detailed or a.json:
        d["detail"] = collect_detail(a.days)
    if a.json:
        out = pathlib.Path(a.json).expanduser()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(d, default=str, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"json: {out}")
        return
    if a.md:
        out = pathlib.Path(a.md).expanduser() / "Token Warden report.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(markdown(d), encoding="utf-8")
        print(f"markdown: {out}")
        return
    if a.text:
        print(text(d)); return
    out = pathlib.Path(a.out).expanduser() if a.out else OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html_report(d), encoding="utf-8")
    print(f"report: {out}")
    if a.open:
        webbrowser.open(out.resolve().as_uri())


if __name__ == "__main__":
    main()
