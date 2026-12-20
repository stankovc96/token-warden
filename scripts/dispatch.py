#!/usr/bin/env python3
"""Run jobs through `claude -p` on a cost ladder with hard budgets, logging to the ledger.

  dispatch.py --type docs --cwd <repo> "prompt"
  dispatch.py --queue queue.jsonl        # one {"type":..,"cwd":..,"prompt":..,"bare":false} per line
"""
import argparse, json, pathlib, shutil, subprocess, sys, time, uuid

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from ledger import budget_mode, db, read_policy, redact, rung  # noqa: E402

LADDER = [  # model, effort, max USD (list-price estimate), max turns
    ("haiku", "low", 0.05, 15),
    ("sonnet", "medium", 0.50, 30),
    ("opus", "medium", 1.50, 40),
    ("opus", "high", 2.50, 40),
    ("fable", "high", 5.00, 40),   # Fable: 2x Opus; on Max at most half the weekly limit
]
DEFAULT_START = {"search": "haiku/low", "summary": "haiku/low", "format": "haiku/low", "docs": "haiku/low",
                 "triage": "haiku/low", "extract": "haiku/low", "simple-edit": "haiku/low",
                 "tests": "opus/medium", "implement": "opus/medium", "refactor": "opus/medium",
                 "bugfix": "opus/medium", "hard-bug": "opus/high", "design": "opus/high",
                 "deep-reasoning": "fable/high"}
SUFFIX = "\n\nIf you cannot finish this reliably, stop and reply with ESCALATE and the reason."


def start_rung(task_type):
    """Learned route first (policy.json), else the default for the task type; the closest
    ladder rung at or above it, so a learned route is never undercut."""
    combo = ((read_policy().get("route") or {}).get(task_type) or {}).get("combo") \
        or DEFAULT_START.get(task_type, "opus/medium")
    want = rung(*combo.split("/"))
    for i, (m, e, *_) in enumerate(LADDER):
        r = rung(m, e)
        if want is None or (r is not None and r >= want):
            return i
    return len(LADDER) - 1


def log(run_id, task_type, model, effort, r, outcome, wall_s=None):
    secs = r.get("duration_ms") / 1000 if r.get("duration_ms") else wall_s
    con = db()
    con.execute("insert into runs(ts,run_id,task_type,model,effort,cost_usd,turns,outcome,success,summary,source,seconds) "
                "values(?,?,?,?,?,?,?,?,?,?,?,?)", (
        int(time.time()), run_id, task_type, model, effort, r.get("total_cost_usd"), r.get("num_turns"),
        outcome, 1 if outcome == "success" else 0, redact(r.get("result") or ""), "dispatcher", secs))
    con.commit(); con.close()


def find_claude():
    """PATH first; then the native installer's and npm's folders, which processes started
    before the install (the scheduler, an open terminal) don't have on their PATH yet."""
    exe = shutil.which("claude")
    if exe:
        return exe
    home = pathlib.Path.home()
    for c in (home / ".local" / "bin" / "claude.exe", home / ".local" / "bin" / "claude",
              home / "AppData" / "Roaming" / "npm" / "claude.cmd", home / ".npm-global" / "bin" / "claude"):
        if c.is_file():
            return str(c)
    return None


def run(prompt, cwd, task_type="implement", bare=False):
    exe = find_claude()
    if not exe:
        return {"status": "error", "reason": "claude CLI not found (PATH or ~/.local/bin)"}
    run_id = "run-" + uuid.uuid4().hex[:8]
    for model, effort, usd, turns in LADDER[start_rung(task_type):]:
        mode = budget_mode()
        if (mode == "RED" and model != "haiku") or (mode != "GREEN" and model == "fable"):
            return {"status": "deferred", "run_id": run_id}  # wait for the 5-hour reset
        cmd = [exe, "-p", prompt + SUFFIX, "--model", model, "--effort", effort,
               "--max-budget-usd", str(usd), "--max-turns", str(turns), "--autocompact", "150k",
               "--output-format", "json", "--no-session-persistence"] + (["--bare"] if bare else [])
        t0 = time.time()
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8")
        try:
            r = json.loads(p.stdout)
        except Exception:
            # the CLI itself failed (not signed in, bad flag): a stronger model won't fix that
            return {"status": "error", "run_id": run_id, "reason": (p.stderr or p.stdout or "")[-300:]}
        if r.get("is_error"):
            # sign-in, API or CLI error (subtype can still say "success"): a stronger model won't fix it
            log(run_id, task_type, model, effort, r, "failed", round(time.time() - t0, 1))
            return {"status": "error", "run_id": run_id, "reason": (r.get("result") or "")[:300]}  # printed, not stored
        ok = r.get("subtype") == "success" and "ESCALATE" not in (r.get("result") or "")
        log(run_id, task_type, model, effort, r, "success" if ok else "escalated", round(time.time() - t0, 1))
        if ok:
            return {"status": "success", "run_id": run_id, "model": model,
                    "cost_usd": r.get("total_cost_usd"), "result": r.get("result")}
    return {"status": "failed", "run_id": run_id}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("prompt", nargs="?")
    ap.add_argument("--type", default="implement")
    ap.add_argument("--cwd", default=".")
    ap.add_argument("--bare", action="store_true", help="skip CLAUDE.md, skills, hooks, MCP (cheapest)")
    ap.add_argument("--queue", help="JSONL file of jobs")
    a = ap.parse_args()
    jobs = ([json.loads(l) for l in pathlib.Path(a.queue).read_text().splitlines() if l.strip()]
            if a.queue else [{"type": a.type, "cwd": a.cwd, "prompt": a.prompt, "bare": a.bare}])
    for j in jobs:
        if not j.get("prompt"):
            ap.error("no prompt")
        res = run(j["prompt"], j.get("cwd", "."), j.get("type", "implement"), j.get("bare", False))
        print(json.dumps(res))
        if res["status"] == "deferred":
            break


if __name__ == "__main__":
    main()
