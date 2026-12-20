#!/usr/bin/env python3
"""Per-task statistics for model/effort routing.

  task.py route <task_type>                       learned model/effort for this task type (if any);
                                                  also starts the task's timer
  task.py start <task_type>                       start the timer only (when route lookup is switched off)
  task.py log --type T --level N --model M --effort E --quality Q --outcome O [--note "..."] [--seconds S]
                                                  seconds are measured from route/start unless given
  task.py rate-last Q [--note "..."]              user verdict overrides the quality of the last task

quality 1-5: 5 = right first time, 4 = small fixes, 3 = needed rework, 2 = mostly wrong, 1 = unusable
outcome: success | weak | escalated | failed
"""
import argparse, json, pathlib, sys, time, uuid

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from ledger import HOME, LADDER, TASK_TYPES, db, read_policy, read_state, redact, write_json  # noqa: E402

TIMERS = HOME / "timers.json"
MAX_TASK_S = 8 * 3600  # an older timer was left over from an unlogged task: ignore it


def timers():
    try:
        return json.loads(TIMERS.read_text(encoding="utf-8"))
    except Exception:
        return {}


def start_timer(task_type):
    t = timers()
    t[task_type] = time.time()
    write_json(TIMERS, t)


def start(a):
    start_timer(a.task_type)
    print(f"timer started for {a.task_type}")


def route(a):
    start_timer(a.task_type)
    r = (read_policy().get("route") or {}).get(a.task_type)
    if r:
        print(json.dumps(r))
    else:
        print(json.dumps({"route": None, "note": "no learned route yet; use the SKILL.md table"}))


def log(a):
    if a.type not in TASK_TYPES:
        sys.exit(f"unknown task type {a.type!r}; use one of: {', '.join(TASK_TYPES)}")
    if f"{a.model}/{a.effort}" not in LADDER:
        sys.exit(f"unknown model/effort {a.model}/{a.effort}")
    s, _ = read_state()
    now = time.time()
    secs = a.seconds
    t = timers()
    if secs is None and a.type in t and 0 < now - t[a.type] < MAX_TASK_S:
        secs = round(now - t[a.type], 1)
    if a.outcome == "escalated":
        t[a.type] = now  # the next attempt is timed from here
    else:
        t.pop(a.type, None)
    write_json(TIMERS, t)
    con = db()
    run_id = "task-" + uuid.uuid4().hex[:8]
    con.execute("insert into runs(ts,run_id,task_type,model,effort,cost_usd,turns,outcome,success,"
                "summary,level,quality,source,session,seconds) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (int(now), run_id, a.type, a.model, a.effort, None, None, a.outcome,
                 1 if a.outcome == "success" else 0, redact(a.note or ""), a.level, a.quality,
                 "session", (s or {}).get("session"), secs))
    con.commit(); con.close()
    print(run_id + (f" ({secs:.0f} s)" if secs is not None else ""))


def rate_last(a):
    con = db()
    row = con.execute("select rowid, run_id, task_type, model, effort from runs "
                      "where source='session' order by ts desc, rowid desc limit 1").fetchone()
    if not row:
        sys.exit("no logged task to rate")
    con.execute("update runs set quality=?, success=?, outcome=?, source='session-user', "
                "summary=coalesce(summary,'') || ? where rowid=?",
                (a.quality, 1 if a.quality >= 4 else 0, "success" if a.quality >= 4 else "weak",
                 f" | user: {redact(a.note)}" if a.note else "", row[0]))
    con.commit(); con.close()
    print(f"rated {row[1]} ({row[2]} on {row[3]}/{row[4]}) = {a.quality}")


ap = argparse.ArgumentParser()
sub = ap.add_subparsers(dest="cmd", required=True)
p = sub.add_parser("route"); p.add_argument("task_type"); p.set_defaults(f=route)
p = sub.add_parser("start"); p.add_argument("task_type"); p.set_defaults(f=start)
p = sub.add_parser("log"); p.set_defaults(f=log)
p.add_argument("--type", required=True); p.add_argument("--level", type=int, required=True)
p.add_argument("--model", required=True); p.add_argument("--effort", required=True)
p.add_argument("--quality", type=int, choices=range(1, 6), required=True)
p.add_argument("--outcome", choices=["success", "weak", "escalated", "failed"], required=True)
p.add_argument("--note"); p.add_argument("--seconds", type=float, help="task duration; default: since route/start")
p = sub.add_parser("rate-last"); p.set_defaults(f=rate_last)
p.add_argument("quality", type=int, choices=range(1, 6)); p.add_argument("--note")
a = ap.parse_args()
a.f(a)
