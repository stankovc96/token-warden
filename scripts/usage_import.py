#!/usr/bin/env python3
"""Desktop-app sensor: the Claude desktop app runs no custom status line, but Claude can read the
plan limits with the get_usage tool. Pipe its JSON in here; this writes state.json exactly like
statusline.py does (plus source, plan and per-model windows) and adds one ledger snapshot row.

  <get_usage JSON> | python ~/.claude/governor/usage_import.py

Never crashes: on bad input or a plan status other than "ok" it prints one line and leaves
state.json untouched. Stores numbers and labels only, never prompt text."""
import json, re, sys, time, pathlib
from datetime import datetime
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from ledger import STATE, db, write_json  # noqa: E402
from config import get  # noqa: E402
from statusline import WEEK, WEEK_FLOOR, budget_fields, decide, pace, safe_budget, week_eta  # noqa: E402

MODELS = ("fable", "opus", "sonnet", "haiku")
AVOID_PCT = 90


def epoch(iso):
    try:
        return int(datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp())
    except Exception:
        return None


def pct(w):
    v = w.get("percentUsed")
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def build(d):
    """state dict and snap tuple from a get_usage payload; raises ValueError when unusable."""
    plan = d.get("plan") if isinstance(d, dict) else None
    if not isinstance(plan, dict):
        raise ValueError("no plan block")
    if plan.get("status") != "ok":
        raise ValueError(f"plan status {plan.get('status')!r}")
    five = week = five_r = week_r = None
    models = {}
    for w in plan.get("windows") or []:
        if not isinstance(w, dict):
            continue
        label = str(w.get("label", "")).lower()
        p = pct(w)
        if p is None:
            continue
        name = next((m for m in MODELS if m in label), None)
        if "5-hour" in label or "5 hour" in label or "session" in label:
            five, five_r = p, epoch(w.get("resetsAt"))
        elif name:
            models[name] = p
        elif "week" in label:
            week, week_r = p, epoch(w.get("resetsAt"))
    if five is None and week is None:
        raise ValueError("no usage windows")

    p5 = pace(five, five_r, 5 * 3600)
    p7 = pace(week, week_r, WEEK, floor=WEEK_FLOOR)
    b = safe_budget()
    mode, reason = decide(five, week, p5, p7, b)
    avoid = sorted(m for m, v in models.items() if v >= AVOID_PCT)
    if avoid:
        note = "; ".join(f"{m} weekly {models[m]:.0f}% - avoid {m}" for m in avoid)
        reason = f"{reason}; {note}" if reason else note

    ctx = d.get("context") if isinstance(d.get("context"), dict) else {}
    tokens = ctx.get("tokensUsed") if ctx.get("status") == "ok" else None
    extra = plan.get("extraUsage") if isinstance(plan.get("extraUsage"), dict) else {}
    plan_name = re.sub(r"[^\w .+-]", "", str(plan.get("plan") or ""))[:20] or None

    state = dict(ts=int(time.time()), session=None, model=None,
                 ctx_tokens=int(tokens) if isinstance(tokens, (int, float)) else 0,
                 five_hour_pct=five, seven_day_pct=week, five_hour_reset=five_r,
                 cost_usd=None, cache_hit=None, cache_warm=None, mode=mode)
    snap = tuple(state.values())  # the ledger's 11 snap columns, in order
    state.update(reason=reason, five_hour_pace=round(p5, 2), week_pace=round(p7, 2),
                 seven_day_reset=week_r, week_limit_at=week_eta(week, week_r),
                 source="desktop", plan=plan_name, extra_usage=bool(extra.get("enabled")),
                 model_windows=models, avoid_models=avoid, **budget_fields(b))
    return state, snap


def main():
    try:
        data = json.loads(sys.stdin.read())
        state, snap = build(data)
    except Exception as e:
        print(f"usage_import: state.json unchanged ({e if isinstance(e, ValueError) else type(e).__name__})")
        return
    try:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        write_json(STATE, state)
        if get("ledger_snapshots"):
            con = db()
            con.execute("insert into snap values(?,?,?,?,?,?,?,?,?,?,?)", snap)
            con.commit(); con.close()
    except Exception as e:
        print(f"usage_import: could not write state ({type(e).__name__})")
        return
    try:
        if get("overhead_report"):  # startup parts of the context, for overhead.py: known labels and numbers only
            from overhead import store_categories
            store_categories(data.get("context"))
    except Exception:
        pass
    print(f"usage_import: {state['mode']}" + (f" ({state['reason']})" if state["reason"] else ""))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"usage_import: {type(e).__name__}")
