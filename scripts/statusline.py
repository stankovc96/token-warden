#!/usr/bin/env python3
"""Sensor: runs on every status-line refresh. Prints the budget line, writes state.json,
adds a snapshot row to the ledger. Never crashes the status line."""
import json, sys, time, pathlib
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from ledger import STATE, budget, db, write_json
from config import get  # noqa: E402


def pace(pct, reset, window_s, floor=0.2):  # >1 = burning faster than the window allows
    if pct is None or not reset:
        return 0
    elapsed = 1 - max(0, reset - time.time()) / window_s
    return pct / 100 / max(elapsed, floor)


WEEK = 7 * 86400
WEEK_MIN_PCT, WEEK_FLOOR = 20, 1 / 7  # weekly pace and forecast count from 20 % used, one day elapsed


def limit_eta(pct, reset, window_s, floor=0, min_pct=0):
    """When the window hits 100 % at the current average rate; None if it resets first.
    Follows the same rule as pace(): no forecast below min_pct used, and at least `floor`
    of the window counts as elapsed (weekly: 20 % and one day, so early-week noise stays quiet)."""
    if not pct or not reset or pct < min_pct:
        return None
    start = reset - window_s
    used_s = max(time.time() - start, floor * window_s, 3600)
    eta = start + used_s * 100 / pct
    return int(eta) if eta < reset else None


def week_eta(week, reset):
    return limit_eta(week, reset, WEEK, floor=WEEK_FLOOR, min_pct=WEEK_MIN_PCT)


def budget_reason(b):
    return f"budget ${b['spent']:.0f} of ${b['usd']:g}" + (f" (pace {b['pace']:.1f})" if b["pct"] >= 20 else "")


def decide(five, week, p5, p7, b=None):
    """Budget mode and the reason for it. The weekly pace counts only once 20 % is used and
    at least a day has passed (floor in pace), so a busy Monday morning doesn't raise an alarm.
    b: the dollar budget from ledger.budget() (None when unset); its pace counts from 20 % spent."""
    w = p7 if (week or 0) >= 20 else 0
    bp, bpct = ((b["pace"] if b["pct"] >= 20 else 0), b["pct"]) if b else (0, 0)
    if (five or 0) >= 90:
        return "RED", f"5-hour window {five:.0f}%"
    if (week or 0) >= 90:
        return "RED", f"weekly window {week:.0f}%"
    if p5 > 1.5:
        return "RED", f"5-hour pace {p5:.1f}"
    if w > 1.5 and week >= 50:
        return "RED", f"weekly pace {w:.1f}"
    if b and (bpct >= 90 or (bp > 1.5 and bpct >= 50)):
        return "RED", budget_reason(b)
    if (five or 0) >= 70:
        return "AMBER", f"5-hour window {five:.0f}%"
    if (week or 0) >= 70:
        return "AMBER", f"weekly window {week:.0f}%"
    if p5 > 1.1:
        return "AMBER", f"5-hour pace {p5:.1f}"
    if w > 1.1:
        return "AMBER", f"weekly pace {w:.1f}"
    if b and (bpct >= 70 or bp > 1.1):
        return "AMBER", budget_reason(b)
    return "GREEN", ""


def budget_fields(b):
    """state.json fields for the dollar budget (empty when none is set)."""
    if not b:
        return {}
    return dict(budget_usd=b["usd"], budget_spent=b["spent"], budget_period=b["period"],
                budget_pace=b["pace"], budget_at=b["at"])


def safe_budget():
    try:
        return budget()
    except Exception:
        return None


def main():
    d = json.load(sys.stdin)
    cw, rl, pc = d.get("context_window") or {}, d.get("rate_limits") or {}, d.get("prompt_cache") or {}
    fh, wk = rl.get("five_hour") or {}, rl.get("seven_day") or {}
    five, week = fh.get("used_percentage"), wk.get("used_percentage")

    p5 = pace(five, fh.get("resets_at"), 5 * 3600)
    p7 = pace(week, wk.get("resets_at"), WEEK, floor=WEEK_FLOOR)
    b = safe_budget()
    mode, reason = decide(five, week, p5, p7, b)
    state = dict(ts=int(time.time()), session=d.get("session_id"), model=(d.get("model") or {}).get("id"),
                 ctx_tokens=cw.get("total_input_tokens") or 0, five_hour_pct=five, seven_day_pct=week,
                 five_hour_reset=fh.get("resets_at"), cost_usd=(d.get("cost") or {}).get("total_cost_usd"),
                 cache_hit=pc.get("hit_ratio"), cache_warm=pc.get("warm"), mode=mode)
    snap = tuple(state.values())  # the ledger's snap columns, in order
    state.update(reason=reason, five_hour_pace=round(p5, 2), week_pace=round(p7, 2),
                 seven_day_reset=wk.get("resets_at"), week_limit_at=week_eta(week, wk.get("resets_at")),
                 source="cli", api_key=not rl, **budget_fields(b))
    try:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        write_json(STATE, state)
        if get("ledger_snapshots"):
            con = db()
            con.execute("insert into snap values(?,?,?,?,?,?,?,?,?,?,?)", snap)
            con.commit(); con.close()
    except Exception:
        pass

    out = [f"[{(d.get('model') or {}).get('display_name', '?')}]", f"ctx {state['ctx_tokens'] // 1000}k"]
    if five is not None:
        rs = fh.get("resets_at")
        out.append(f"5h {five:.0f}%" + (f" (resets {time.strftime('%H:%M', time.localtime(rs))})" if rs else ""))
    if week is not None:
        out.append(f"7d {week:.0f}%" + (f" ↑{p7:.1f}" if week >= 20 and p7 > 1.1 else ""))
    if state["cost_usd"] is not None:
        out.append(f"${state['cost_usd']:.2f}")
    if b:
        out.append(f"budget ${b['spent']:.0f}/{b['usd']:g}")
    if state["cache_hit"] is not None:
        out.append(f"cache {state['cache_hit'] * 100:.0f}%" + ("" if state["cache_warm"] else " cold"))
    print(" · ".join(out + [mode]))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"governor: {type(e).__name__}")
