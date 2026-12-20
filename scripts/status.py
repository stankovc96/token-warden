#!/usr/bin/env python3
"""Human-readable budget report for /token-warden status."""
import pathlib, sys, time
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from ledger import DB, STALE_S, budget, budget_line, read_policy, read_state, db  # noqa: E402

s, age = read_state()
if s is None:
    print("Governor not installed or no status-line refresh yet (no ~/.claude/governor/state.json).\n"
          "In the desktop app: pipe get_usage JSON into usage_import.py first.")
    sys.exit(0)

print(f"mode: {s['mode']}" + (f"   (STALE: {int(age // 60)} min old)" if age > STALE_S else ""))
src = "desktop app (get_usage)" if s.get("source") == "desktop" else "CLI status line"
plan = s.get("plan")
print(f"source: {src}" + (f"   plan: {plan}" if plan else "")
      + (f"   extra usage: {'on' if s['extra_usage'] else 'off'}" if "extra_usage" in s else ""))
print(f"model: {s.get('model') or 'n/a'}   context: {(s.get('ctx_tokens') or 0) // 1000}k tokens")
if s.get("five_hour_pct") is not None:
    rs = s.get("five_hour_reset")
    print(f"5h window: {s['five_hour_pct']:.0f}%" + (f", resets {time.strftime('%H:%M', time.localtime(rs))}" if rs else ""))
if s.get("seven_day_pct") is not None:
    wr, eta, wp = s.get("seven_day_reset"), s.get("week_limit_at"), s.get("week_pace") or 0
    line = f"7d window: {s['seven_day_pct']:.0f}%"
    if wr:
        line += f", resets {time.strftime('%a %H:%M', time.localtime(wr))}"
    if s["seven_day_pct"] >= 20 and wp:
        line += f", pace {wp:.1f}"
    print(line)
    if eta:
        print(f"  at this pace the weekly limit is reached {time.strftime('%a %H:%M', time.localtime(eta))}, before the reset")
mw = s.get("model_windows") or {}
if mw:
    print("per-model weekly: " + ", ".join(f"{m} {v:.0f}%" + (" (avoid)" if m in (s.get("avoid_models") or []) else "")
                                         for m, v in sorted(mw.items())))
if plan == "Pro" and s.get("extra_usage") is False:
    print("Fable: not available (Pro without extra usage) - level 6 runs on Opus xhigh")
try:
    b = budget()
except Exception:
    b = None
if b:
    print(budget_line(b))
    if b["hard_stop"]:
        print("  hard stop on: tool calls are blocked once the budget is reached")
if s.get("api_key"):
    print("API key session (no plan limits): the prompt cache lasts 5 minutes; after a longer break, "
          "/clear with a short handoff note beats re-reading a large context")
if s.get("reason"):
    print(f"Mode reason: {s['reason']}")
if s.get("cost_usd") is not None:
    print(f"session list-price cost: ${s['cost_usd']:.2f}")
if s.get("cache_hit") is not None:
    print(f"cache hit: {s['cache_hit'] * 100:.0f}%  warm: {s.get('cache_warm')}")

if DB.exists():
    con = db()
    t = con.execute("select count(*), avg(quality) from runs where source like 'session%' "
                    "and ts > cast(strftime('%s','now','-7 days') as integer)").fetchone()
    if t[0]:
        print(f"tasks logged, last 7 days: {t[0]}, average quality {t[1]:.1f}/5" if t[1] else f"tasks logged: {t[0]}")
    n, ok, cost = con.execute("select count(*), sum(success), sum(cost_usd) from runs where source='dispatcher' and "
                              "ts > cast(strftime('%s','now','-7 days') as integer)").fetchone()
    if n:
        print(f"dispatcher, last 7 days: {n} runs, {ok or 0} succeeded, ${cost or 0:.2f}")
    c = con.execute("select count(*) from corrections where ts > cast(strftime('%s','now','-7 days') as integer)").fetchone()[0]
    if c:
        print(f"user corrections flagged, last 7 days: {c}")
    try:
        import savings
        print(savings.line(savings.estimate(con, 7)))
    except Exception:
        pass
    con.close()
try:
    from config import FEATURES, get
    off = [k for k in FEATURES if not get(k)]
    print("switched off: " + (", ".join(off) if off else "nothing") + "   (config.py to change)")
except Exception:
    pass
p = read_policy()
if p.get("route"):
    print("learned routes: " + ", ".join(f"{k}->{v['combo']}" for k, v in sorted(p["route"].items())))
