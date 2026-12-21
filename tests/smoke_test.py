#!/usr/bin/env python3
"""Smoke test: runs every script against throwaway home folders. Touches nothing in your real ~/.claude.

  python tests/smoke_test.py                  every group, several at a time; one combined result
  python tests/smoke_test.py --jobs 1         one group after the other
  python tests/smoke_test.py --group budget   one group only (names: the GROUPS list at the end)

Each group is its own process with its own home folder, so groups can't affect each other. Checks that
build on each other's state belong in the same group.
"""
import argparse, concurrent.futures, json, os, re, pathlib, shutil, sqlite3, subprocess, sys, tempfile, time, traceback

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
HOME = pathlib.Path(tempfile.mkdtemp(prefix="token-warden-test-")) if "--child" in sys.argv else pathlib.Path("unused")
ENV = dict(os.environ, HOME=str(HOME), USERPROFILE=str(HOME), PYTHONIOENCODING="utf-8",
           TOKEN_WARDEN_NO_SCHEDULE="1")  # never register a real scheduled task from a test
GOV = HOME / ".claude" / "governor"
failures = []
passed = 0


def run(script, *args, stdin=None):
    p = subprocess.run([sys.executable, str(SCRIPTS / script), *args], input=stdin, env=ENV,
                       capture_output=True, text=True, encoding="utf-8")
    return p.returncode, p.stdout + p.stderr


def check(name, cond, detail=""):
    global passed
    print(("PASS " if cond else "FAIL ") + name, flush=True)
    if cond:
        passed += 1
    else:
        failures.append(f"{name}: {detail}")


def status_input(five, ctx, warm=True):
    now = int(time.time())
    return json.dumps({"session_id": "t", "model": {"id": "claude-opus-5-6", "display_name": "Opus"},
                       "context_window": {"total_input_tokens": ctx},
                       "rate_limits": {"five_hour": {"used_percentage": five, "resets_at": now + 3600},
                                       "seven_day": {"used_percentage": 20, "resets_at": now + 400000}},
                       "cost": {"total_cost_usd": 1.5}, "prompt_cache": {"hit_ratio": 0.9, "warm": warm}})


def insert_runs(rows):
    con = sqlite3.connect(GOV / "ledger.db")
    for t, m, e, q, ok, src in rows:
        con.execute("insert into runs(ts,run_id,task_type,model,effort,outcome,success,quality,source) "
                    "values(?,?,?,?,?,?,?,?,?)", (int(time.time()), "x", t, m, e, "success" if ok else "weak", ok, q, src))
    con.commit(); con.close()


# --- synthetic transcripts for the hold, warning and overhead groups ---
P3 = HOME / ".claude" / "projects" / "d--secret-project"
ENV3 = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}
ENV3.update(HOME=str(HOME), USERPROFILE=str(HOME), PYTHONIOENCODING="utf-8", TOKEN_WARDEN_NO_SCHEDULE="1",
            CLAUDE_CODE_ENTRYPOINT="claude-desktop", CLAUDE_CODE_SESSION_ATTENDED="1")
G3 = GOV
iso = lambda ago: time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(time.time() - ago))


def run3(script, *args, stdin=None, env=None):
    p = subprocess.run([sys.executable, str(SCRIPTS / script), *args], input=stdin, env={**ENV3, **(env or {})},
                       capture_output=True, text=True, encoding="utf-8")
    return p.returncode, p.stdout + p.stderr


def reply(ctx, ago, ttl="1h", side=False, model="claude-opus-5-6"):
    return json.dumps({"type": "assistant", "isSidechain": side, "timestamp": iso(ago), "message": {
        "id": f"msg_{ctx}_{ago}", "model": model, "role": "assistant", "content": [{"type": "text", "text": "secret words"}],
        "usage": {"input_tokens": 10, "cache_read_input_tokens": ctx - 1010, "cache_creation_input_tokens": 1000,
                  "output_tokens": 50, "cache_creation": {f"ephemeral_{ttl}_input_tokens": 1000}}}})


def compacted(post, ago):
    return json.dumps({"type": "system", "subtype": "compact_boundary", "timestamp": iso(ago), "isSidechain": False,
                       "compactMetadata": {"trigger": "manual", "preTokens": 250000, "postTokens": post}})


def transcript(sid, *lines):
    (P3 / f"{sid}.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")


def send(sid, prompt="please continue the secret plan", env=None, **extra):
    rc, out = run3("advice.py", stdin=json.dumps({"session_id": sid, "transcript_path": str(P3 / f"{sid}.jsonl"),
                                                  "prompt": prompt, "hook_event_name": "UserPromptSubmit", **extra}), env=env)
    return rc, out

held = lambda r: r[0] == 0 and r[1].startswith("{") and json.loads(r[1]).get("decision") == "block"


def core():
    """Hooks, usage tracking, learning and reports."""
    (HOME / ".claude" / "agents").mkdir(parents=True)
    shutil.copy(ROOT / "subagents" / "Explore.md", HOME / ".claude" / "agents" / "Explore.md")

    rc, out = run("statusline.py", stdin=status_input(75, 180_000))
    check("status line shows AMBER at 75 %", "AMBER" in out, out)
    rc, out = run("statusline.py", stdin=status_input(30, 20_000))
    check("status line shows GREEN at 30 %", "GREEN" in out, out)

    run("statusline.py", stdin=status_input(75, 180_000))
    rc, out = run("advice.py", stdin=json.dumps({"session_id": "t", "prompt": "no, wrong file"}))
    check("advice prints AMBER and large-context lines", "AMBER" in out and "150K" in out, out)

    rc, out = run("switch_guard.py", stdin=json.dumps({"from_model": "opus", "to_model": "sonnet"}))
    check("switch guard blocks a warm 180K switch (exit 2)", rc == 2, out)
    (GOV / "allow-switch").touch()
    rc, out = run("switch_guard.py", stdin="{}")
    check("switch guard lets one switch through with allow-switch", rc == 0 and not (GOV / "allow-switch").exists(), out)

    rc, out = run("filter_test_output.py", stdin=json.dumps({"tool_input": {"command": "pytest tests/"}}))
    check("test filter appends tail -n 100", "tail -n 100" in out, out)
    rc, out = run("filter_test_output.py", stdin=json.dumps({"tool_input": {"command": "ls"}}))
    check("test filter leaves other commands alone", out.strip() == "", out)

    run("track_usage.py", stdin=json.dumps({"session_id": "t", "tool_name": "Agent",
                                            "tool_input": {"subagent_type": "Explore", "description": "find"}}))
    run("track_usage.py", stdin=json.dumps({"session_id": "t", "tool_name": "Skill", "tool_input": {"skill": "token-warden"}}))
    run("track_usage.py", stdin=json.dumps({"session_id": "t", "tool_name": "Edit",
                                            "tool_input": {"file_path": "/home/x/.claude/projects/p/memory/MEMORY.md"}}))
    run("track_usage.py", stdin=json.dumps({"session_id": "t", "tool_name": "Edit", "tool_input": {"file_path": "/src/main.c"}}))
    con = sqlite3.connect(GOV / "ledger.db")
    ev = con.execute("select kind, name, model, effort from usage_events where kind not like 'switch_%' "
                     "order by rowid").fetchall()
    con.close()
    check("usage hook logs agent (model from frontmatter), skill and memory write only",
          ev[:2] == [("agent", "Explore", "haiku", "low"), ("skill", "token-warden", None, None)]
          and len(ev) == 3 and ev[2][0] == "memory" and ev[2][1].startswith("project memory #"), ev)

    rc, out = run("task.py", "log", "--type", "search", "--level", "1", "--model", "haiku", "--effort", "low",
                  "--quality", "5", "--outcome", "success")
    run("task.py", "log", "--type", "bugfix", "--level", "4", "--model", "opus", "--effort", "medium",
        "--quality", "4", "--outcome", "success")
    rc, out = run("task.py", "rate-last", "2", "--note", "missed a case")
    check("rate-last rates the most recent task", "bugfix on opus/medium" in out, out)
    rc, out = run("task.py", "log", "--type", "nope", "--level", "1", "--model", "haiku", "--effort", "low",
                  "--quality", "5", "--outcome", "success")
    check("task.py rejects unknown task types", rc != 0, out)

    insert_runs([("summary", "haiku", "low", 5, 1, "session")] * 12 + [("summary", "sonnet", "medium", 5, 1, "session")] * 12)
    rc, out = run("retro.py")
    check("retro learns a proven cheap route", "summary: SKILL.md default -> haiku/low" in out, out)
    insert_runs([("summary", "haiku", "low", 2, 0, "session-user")] * 5)
    rc, out = run("retro.py")
    check("retro moves up at once when quality drops", "haiku/low -> sonnet/medium (quality dropped)" in out, out)
    rc, out = run("task.py", "route", "summary")
    check("task.py route returns the learned route", '"sonnet/medium"' in out, out)

    rc, out = run("report.py", "--text")
    check("text report lists agents, skills and memory writes",
          "Explore (haiku/low)" in out and "token-warden x1" in out and "(MEMORY.md) x1" in out, out)
    rc, out = run("report.py")
    check("HTML report is written", (GOV / "report.html").exists() and "<table" in (GOV / "report.html").read_text(encoding="utf-8"), out)

    rc, out = run("report.py", "--md", str(HOME / "vault"))
    md = HOME / "vault" / "Token Warden report.md"
    check("Markdown report (Obsidian note) is written", md.exists() and "## Agents used" in md.read_text(encoding="utf-8")
          and md.read_text(encoding="utf-8").startswith("---"), out)

    # --- what-if cases ---
    rc, out = run("filter_test_output.py", stdin=json.dumps({"tool_input": {"command": "pytest"}}))
    cmd = json.loads(out)["hookSpecificOutput"]["updatedInput"]["command"]
    bash = shutil.which("bash")
    if bash:
        failing = subprocess.run([bash, "-c", cmd.replace("pytest", "exit 3")], capture_output=True)
        check("test filter keeps a failing test's exit code", failing.returncode != 0, cmd)

    run("statusline.py", stdin=status_input(40, 250_000))  # session "t", large warm context
    rc, out = run("switch_guard.py", stdin=json.dumps({"session_id": "another-session", "to_model": "sonnet"}))
    check("switch guard ignores another session's context", rc == 0, out)
    rc, out = run("switch_guard.py", stdin=json.dumps({"session_id": "t", "to_model": "sonnet"}))
    check("switch guard still blocks in its own session", rc == 2, out)

    pol = json.loads((GOV / "policy.json").read_text())
    pol["route"]["hard-bug"] = {"combo": "opus/xhigh", "why": "test", "evidence": {}}
    (GOV / "policy.json").write_text(json.dumps(pol))
    insert_runs([("hard-bug", "opus", "xhigh", 2, 0, "session")] * 5)
    rc, out = run("retro.py")
    check("retro never moves a route to Fable on its own", "not moving to Fable" in out
          and json.loads((GOV / "policy.json").read_text())["route"]["hard-bug"]["combo"] == "opus/xhigh", out)

    (GOV / "policy.json").write_text("{broken")
    rc, out = run("retro.py")
    check("retro sets a corrupt policy.json aside and relearns",
          rc == 0 and list(GOV.glob("policy.json.corrupt-*")) and json.loads((GOV / "policy.json").read_text()).get("route"), out)

    shutil.copy(SCRIPTS / "models.json", GOV / "models.json")
    shutil.copy(SCRIPTS / "models.py", GOV / "models.py")
    shutil.copy(SCRIPTS / "ledger.py", GOV / "ledger.py")
    new_model = json.loads(status_input(10, 1000)); new_model["model"]["id"] = "claude-nova-1"
    run("statusline.py", stdin=json.dumps(new_model))
    previous = ("claude-opus-5-5", "claude-sonnet-5-5")
    for mid in previous:
        old_model = json.loads(status_input(10, 1000)); old_model["model"]["id"] = mid
        run("statusline.py", stdin=json.dumps(old_model))
    p = subprocess.run([sys.executable, str(GOV / "models.py"), "check"], env=ENV, capture_output=True, text=True, encoding="utf-8")
    check("models check flags an unknown model id from your sessions", "claude-nova-1" in p.stdout, p.stdout + p.stderr)
    con = sqlite3.connect(GOV / "ledger.db")
    seen = {r[0] for r in con.execute("select distinct model from snap")}; con.close()
    check("models check still knows the previous Opus and Sonnet versions",
          all(mid in seen and mid not in p.stdout for mid in previous), f"{seen} {p.stdout}")
    shutil.copy(SCRIPTS / "report.py", GOV / "report.py")
    shutil.copy(SCRIPTS / "savings.py", GOV / "savings.py")
    shutil.copy(SCRIPTS / "overhead.py", GOV / "overhead.py")
    shutil.copy(SCRIPTS / "config.py", GOV / "config.py")
    p = subprocess.run([sys.executable, str(GOV / "report.py"), "--text"], env=ENV, capture_output=True, text=True, encoding="utf-8")
    check("report warns about the unknown model and shows prices",
          "claude-nova-1" in p.stdout and "opus $4/$20" in p.stdout, p.stdout + p.stderr)

    # --- savings in status and reports (needs the blocked switch above) ---
    con = sqlite3.connect(GOV / "ledger.db")
    blk = con.execute("select model, description from usage_events where kind='switch_blocked'").fetchall()
    con.close()
    check("switch guard records a blocked switch (model and context size only)",
          blk and all(dsc.isdigit() for _, dsc in blk), blk)
    rc, out = run("status.py")
    check("status shows the net savings line", "net savings, last 7 days:" in out, out[-400:])
    rc, out = run("report.py", "--out", str(HOME / "s.html"))
    h = (HOME / "s.html").read_text(encoding="utf-8")
    check("HTML report has the savings section, usage by model and charts",
          "Savings vs all-Opus" in h and "Usage by model" in h and 'class="hbars"' in h and "<nav>" in h, out)
    rc, out = run("report.py", "--md", str(HOME / "vault2"))
    check("Markdown report has the savings section",
          "## Savings" in (HOME / "vault2" / "Token Warden report.md").read_text(encoding="utf-8"), out)


def switches():
    """Feature switches."""
    run("statusline.py", stdin=status_input(30, 20_000))  # creates the ledger
    # --- feature switches ---
    rc, out = run("config.py", "set", "usage_tracking", "off")
    con = sqlite3.connect(GOV / "ledger.db"); before = con.execute("select count(*) from usage_events").fetchone()[0]; con.close()
    run("track_usage.py", stdin=json.dumps({"session_id": "t", "tool_name": "Skill", "tool_input": {"skill": "x"}}))
    con = sqlite3.connect(GOV / "ledger.db"); after = con.execute("select count(*) from usage_events").fetchone()[0]; con.close()
    check("usage_tracking off stops the usage hook", before == after, out)
    run("config.py", "set", "advice_hook", "off")
    run("statusline.py", stdin=status_input(95, 200_000))
    rc, out = run("advice.py", stdin=json.dumps({"session_id": "t", "prompt": "hi"}))
    check("advice_hook off keeps the prompt clean even in RED", out.strip() == "", out)
    run("config.py", "set", "test_output_filter", "off")
    rc, out = run("filter_test_output.py", stdin=json.dumps({"tool_input": {"command": "pytest"}}))
    check("test_output_filter off leaves test commands alone", out.strip() == "", out)
    run("config.py", "set", "price_check_fetch", "off"); run("config.py", "set", "markdown_report", "on")
    run("config.py", "set", "obsidian_dir", str(HOME / "vault2"))
    rc, out = run("nightly.py", "--dry-run")
    check("nightly runs only switched-on steps", "models.py check" in out and "--fetch" not in out
          and "--md" in out and "--propose" not in out, out)
    rc, out = run("config.py", "--brief")
    check("config --brief lists what is off", "usage_tracking" in out and "advice_hook" in out, out)
    run("config.py", "reset")


def reports():
    """Speed, privacy, detailed report and exports."""
    run("statusline.py", stdin=status_input(30, 20_000))  # creates the ledger
    # --- speed tracking ---
    run("task.py", "route", "search")
    time.sleep(1.2)
    rc, out = run("task.py", "log", "--type", "search", "--level", "1", "--model", "haiku", "--effort", "low",
                  "--quality", "5", "--outcome", "success")
    con = sqlite3.connect(GOV / "ledger.db"); secs = con.execute("select seconds from runs order by rowid desc limit 1").fetchone()[0]; con.close()
    check("route starts a timer and log stores the seconds", secs is not None and 1 <= secs < 30, (out, secs))
    run("task.py", "start", "bugfix")
    run("task.py", "log", "--type", "bugfix", "--level", "4", "--model", "opus", "--effort", "medium",
        "--quality", "2", "--outcome", "escalated")
    rc, out = run("task.py", "log", "--type", "bugfix", "--level", "5", "--model", "opus", "--effort", "high",
                  "--quality", "5", "--outcome", "success", "--seconds", "300")
    con = sqlite3.connect(GOV / "ledger.db")
    last2 = con.execute("select outcome, seconds from runs order by rowid desc limit 2").fetchall(); con.close()
    check("--seconds overrides; an escalated attempt restarts the timer", last2[0] == ("success", 300.0)
          and last2[1][0] == "escalated" and last2[1][1] is not None, last2)
    rc, out = run("task.py", "log", "--type", "docs", "--level", "3", "--model", "opus", "--effort", "medium",
                  "--quality", "4", "--outcome", "success")
    con = sqlite3.connect(GOV / "ledger.db"); secs = con.execute("select seconds from runs order by rowid desc limit 1").fetchone()[0]; con.close()
    check("no timer -> no made-up duration", secs is None, secs)
    rc, out = run("report.py", "--text")
    check("report shows speed per model/effort", "speed (median per task):" in out and "haiku/low" in out.split("speed")[1], out[-400:])

    # --- privacy ---
    sys.path.insert(0, str(SCRIPTS))
    from ledger import redact, memory_label
    leaky = ("fix login for ana@example.com in C:\\Users\\ana\\proj\\app.py and /home/ana/x.py, "
             "key sk-ant-abc123def456ghi789, password=hunter2, ghp_" + "a" * 36 + " host 192.168.1.20")
    clean = redact(leaky, 300)
    check("redact removes e-mail, paths, keys, passwords and IPs",
          not any(x in clean for x in ("ana@", "Users", "/home/ana", "sk-ant", "hunter2", "ghp_", "192.168")), clean)
    check("memory label hides the project name",
          "secret-app" not in memory_label("C:/Users/x/.claude/projects/d--acme-secret-app/memory/MEMORY.md")
          and "project memory #" in memory_label("C:/Users/x/.claude/projects/d--acme-secret-app/memory/MEMORY.md"))
    run("track_usage.py", stdin=json.dumps({"session_id": "t", "tool_name": "Agent",
        "tool_input": {"subagent_type": "Explore", "description": "find secret thing in project acme", "prompt": "x"}}))
    run("track_usage.py", stdin=json.dumps({"session_id": "t", "tool_name": "Skill",
        "tool_input": {"skill": "token-warden", "args": "recommend something private"}}))
    run("track_usage.py", stdin=json.dumps({"session_id": "t", "tool_name": "Write",
        "tool_input": {"file_path": "C:/Users/x/.claude/projects/d--secret-project/memory/MEMORY.md"}}))
    con = sqlite3.connect(GOV / "ledger.db")
    dump = json.dumps(con.execute("select * from usage_events").fetchall()); con.close()
    check("usage hook stores no task text, skill arguments or project names",
          "acme" not in dump and "private" not in dump and "secret-project" not in dump, dump[-300:])
    run("task.py", "log", "--type", "docs", "--level", "3", "--model", "opus", "--effort", "medium",
        "--quality", "4", "--outcome", "success", "--note", "edited D:\\work\\client-x\\notes.md for bob@corp.com")
    con = sqlite3.connect(GOV / "ledger.db")
    note = con.execute("select summary from runs order by rowid desc limit 1").fetchone()[0]; con.close()
    check("task notes are redacted before they are stored", "client-x" not in note and "bob@" not in note, note)
    rc, out = run("report.py", "--text")
    check("report shows memory files without project names by default", "/projects/" not in out, out[-300:])

    # --- detailed report and exports ---
    rc, out = run("report.py", "--detailed", "--text")
    check("detailed text report runs", rc == 0 and "by level:" in out and "time in mode:" in out, out[-300:])
    rc, out = run("report.py", "--detailed", "--out", str(HOME / "r.html"))
    h = (HOME / "r.html").read_text(encoding="utf-8")
    check("detailed HTML report has the extra sections", "Detailed report" in h and "When you work" in h and "Task log" in h, out)
    rc, out = run("report.py", "--csv", str(HOME / "csv"))
    check("CSV export writes four tables", len(list((HOME / "csv").glob("token-warden-*.csv"))) == 4, out)
    rc, out = run("report.py", "--json", str(HOME / "r.json"))
    j = json.loads((HOME / "r.json").read_text(encoding="utf-8"))
    check("JSON export includes the detail figures", "detail" in j and "per_day" in j["detail"], out)


def install():
    """Skill recommendations, installer, agents, catch-up, bootstrap, uninstall."""
    run("statusline.py", stdin=status_input(30, 20_000))  # creates the ledger
    (HOME / ".claude" / "agents").mkdir(parents=True)
    # --- skill recommendations ---
    rc, out = run("recommend.py", "make slides for a presentation", "--top", "2", "--json")
    rec = json.loads(out)
    check("recommend finds PowerPoint for slides", rec and rec[0]["id"] == "pptx", out[:300])
    rc, out = run("recommend.py", "debug flaky tests", "--top", "3", "--json")
    check("recommend suggests testing/debugging skills", any(r["id"] in ("webapp-testing", "superpowers", "playwright-skill")
                                                            for r in json.loads(out)), out[:300])
    cat = json.loads((ROOT / "catalog" / "skills.json").read_text(encoding="utf-8"))
    check("catalogue has 50 entries with install commands", len(cat["skills"]) == 50
          and all(e["install"] and e["repo"].startswith("https://github.com/") for e in cat["skills"]), len(cat["skills"]))

    settings = HOME / ".claude" / "settings.json"
    settings.write_text(json.dumps({"model": "opus", "permissions": {"allow": ["x"]}}))
    rc, out = run("install.py", "--phase", "all")
    s = json.loads(settings.read_text())
    check("installer merges settings and keeps existing keys",
          s.get("model") == "opus" and s["permissions"]["allow"] == ["x"] and "statusLine" in s
          and {"UserPromptSubmit", "PreModelSwitch", "PreCompact", "PreToolUse"} <= set(s["hooks"]), out)
    rc, out = run("install.py", "--phase", "all")
    s2 = json.loads(settings.read_text())
    check("installer is idempotent", s2 == s, json.dumps(s2)[:300])
    pre = [h["hooks"][0]["command"] for h in s["hooks"]["PreToolUse"]]
    check("full install adds the test filter next to the usage hook and the catch-up hook",
          any("filter_test_output" in c for c in pre) and any("track_usage" in c for c in pre)
          and "catchup.py" in json.dumps(s["hooks"].get("SessionStart")), json.dumps(s["hooks"])[:400])
    md = (HOME / ".claude" / "CLAUDE.md").read_text(encoding="utf-8")
    check("full install writes the routing block to CLAUDE.md once", md.count("<!-- token-warden:start -->") == 1
          and "routing (token-warden)" in md, md[:200])
    check("install records its version", (GOV / "VERSION").exists())

    # --- agents: one source, safe updates, read-only architect ---
    check("repo has no agents/ folder (a plugin would load it a second time)", not (ROOT / "agents").exists())
    arch = (ROOT / "subagents" / "architect.md").read_text(encoding="utf-8")
    check("architect is read-only (no memory, no write tools)", "memory:" not in arch
          and "Write" not in arch.split("---")[1] and "Edit" not in arch.split("---")[1], arch[:200])
    ag = HOME / ".claude" / "agents"
    import hashlib as _h
    (ag / "quick.md").write_bytes(b"old bundled version\n")
    (GOV / "agents_installed.json").write_text(json.dumps({"quick.md": _h.sha256(b"old bundled version\n").hexdigest()[:16]}))
    (ag / "builder.md").write_text("my own builder\n", encoding="utf-8")
    rc, out = run("install.py", "--phase", "agents", "--no-claude-md")
    check("installer updates an agent it wrote earlier", (ag / "quick.md").read_text(encoding="utf-8")
          == (ROOT / "subagents" / "quick.md").read_text(encoding="utf-8"), out)
    check("installer keeps an agent you changed", (ag / "builder.md").read_text(encoding="utf-8") == "my own builder\n", out)
    s_before = settings.read_text()
    rc, out = run("install.py", "--phase", "measure", "--set-defaults")
    sd = json.loads(settings.read_text())
    check("--set-defaults keeps Opus as the main model and doesn't push subagents to Haiku",
          sd.get("model") == "opus" and "CLAUDE_CODE_SUBAGENT_MODEL" not in sd.get("env", {}), json.dumps(sd)[:300])
    settings.write_text(s_before)

    # --- session-start catch-up and the nightly lock ---
    for f in ("last_nightly", "nightly.lock"):
        (GOV / f).unlink(missing_ok=True)
    rc, out = run("catchup.py", "--check", stdin="{}")
    check("catch-up: never run -> would run", out.strip() == "would run", out)
    (GOV / "last_nightly").write_text(str(time.time()))
    rc, out = run("catchup.py", "--check", stdin="{}")
    check("catch-up: ran recently -> nothing to do", out.strip() == "fresh", out)
    (GOV / "last_nightly").write_text(str(time.time() - 30 * 3600))
    (GOV / "nightly.lock").write_text("1")
    rc, out = run("catchup.py", "--check", stdin="{}")
    check("catch-up: a run in progress is not started twice", out.strip() == "running", out)
    rc, out = run("nightly.py")
    check("nightly refuses to run while locked", "in progress" in out, out)
    old = time.time() - 3600
    os.utime(GOV / "nightly.lock", (old, old))
    rc, out = run("catchup.py", "--check", stdin="{}")
    check("catch-up: a crashed run's stale lock is ignored", out.strip() == "would run", out)
    (GOV / "nightly.lock").unlink()
    run("config.py", "set", "nightly_on_session_start", "off")
    rc, out = run("catchup.py", "--check", stdin="{}")
    check("catch-up: switch off -> off", out.strip() == "off", out)
    run("config.py", "reset")
    rc, out = run("catchup.py", stdin="{}")
    check("catch-up hook prints nothing (0 tokens)", rc == 0 and out.strip() == "", out)

    # --- plugin bootstrap ---
    rc, out = run("bootstrap.py", stdin="{}")
    check("bootstrap stays silent when this version is installed", out.strip() == "", out)
    (GOV / "VERSION").write_text("0.0.1")
    rc, out = run("bootstrap.py", stdin="{}")
    check("bootstrap reinstalls after a plugin update and says so once",
          "updated to" in out and (GOV / "VERSION").read_text() != "0.0.1", out)

    # --- uninstall ---
    md_path = HOME / ".claude" / "CLAUDE.md"
    md_path.write_text("# my own notes\n\n" + md_path.read_text(encoding="utf-8"), encoding="utf-8")
    rc, out = run("install.py", "--uninstall")
    s3 = json.loads(settings.read_text())
    md = md_path.read_text(encoding="utf-8")
    check("uninstall removes hooks and status line but keeps your settings",
          "governor" not in json.dumps(s3) and s3.get("model") == "opus" and s3["permissions"]["allow"] == ["x"], json.dumps(s3)[:300])
    check("uninstall removes only the routing block from CLAUDE.md", "my own notes" in md and "token-warden" not in md, md)
    check("uninstall keeps your data", (GOV / "ledger.db").exists())


def modes():
    """Dispatcher, weekly burn rate, desktop import."""
    run("statusline.py", stdin=status_input(30, 20_000))  # creates the ledger
    # --- dispatcher: CLI lookup and error handling, with the claude call stubbed ---
    stub = r"""
import json, sys, types
sys.path.insert(0, sys.argv[1])
import dispatch
calls = []
def fake(cmd, **kw):
    calls.append(cmd[cmd.index("--model") + 1])
    out = {"ok": '{"type":"result","subtype":"success","is_error":false,"result":"3","total_cost_usd":0.01}',
           "err": '{"type":"result","subtype":"success","is_error":true,"result":"Failed to authenticate","total_cost_usd":0}',
           "junk": ""}[sys.argv[2]]
    return types.SimpleNamespace(stdout=out, stderr="boom: not signed in", returncode=0 if out else 1)
dispatch.find_claude = lambda: "claude"
dispatch.subprocess.run = fake
print(json.dumps([dispatch.run("q", ".", "search"), calls]))
"""
    res = {}
    for mode in ("ok", "err", "junk"):
        p = subprocess.run([sys.executable, "-c", stub, str(SCRIPTS), mode], env=ENV, capture_output=True,
                           text=True, encoding="utf-8")
        try:
            res[mode] = json.loads(p.stdout.strip().splitlines()[-1])
        except Exception:
            res[mode] = [{}, p.stdout + p.stderr]
    check("dispatcher: a good result is a success on the first rung",
          res["ok"][0].get("status") == "success" and res["ok"][1] == ["haiku"], res["ok"])
    check("dispatcher: is_error (e.g. not signed in) is an error, not a success, and doesn't escalate",
          res["err"][0].get("status") == "error" and res["err"][1] == ["haiku"], res["err"])
    check("dispatcher: a CLI failure stops instead of paying for every stronger model",
          res["junk"][0].get("status") == "error" and res["junk"][1] == ["haiku"], res["junk"])
    fb = HOME / ".local" / "bin"; fb.mkdir(parents=True, exist_ok=True)
    (fb / ("claude.exe" if os.name == "nt" else "claude")).write_text("x")
    p = subprocess.run([sys.executable, "-c", "import sys;sys.path.insert(0,sys.argv[1]);import dispatch,shutil;"
                        "shutil.which=lambda n:None;print(dispatch.find_claude())", str(SCRIPTS)],
                       env=ENV, capture_output=True, text=True, encoding="utf-8")
    check("dispatcher finds claude in ~/.local/bin when it isn't on PATH", ".local" in p.stdout, p.stdout + p.stderr)

    # --- weekly burn rate ---
    def week_case(week_pct, days_elapsed, five=10):
        now = int(time.time())
        d = json.loads(status_input(five, 50_000))
        d["rate_limits"]["five_hour"]["resets_at"] = now + 4 * 3600  # 5h window barely used
        d["rate_limits"]["seven_day"] = {"used_percentage": week_pct, "resets_at": now + int((7 - days_elapsed) * 86400)}
        rc, out = run("statusline.py", stdin=json.dumps(d))
        return json.loads((GOV / "state.json").read_text()), out
    con = sqlite3.connect(GOV / "ledger.db"); n0 = con.execute("select count(*) from snap").fetchone()[0]; con.close()
    st, out = week_case(10, 0.1)
    check("weekly: 10% in the first hours stays GREEN", st["mode"] == "GREEN", st)
    st, out = week_case(30, 4)
    check("weekly: 30% after 4 days (pace 0.5) stays GREEN", st["mode"] == "GREEN" and st["week_pace"] < 1, st)
    st, out = week_case(25, 0.25)
    check("weekly: 25% within the first day is AMBER (pace floored at one day)",
          st["mode"] == "AMBER" and st["reason"].startswith("weekly pace"), st)
    st, out = week_case(45, 2)
    check("weekly: 45% after 2 days is AMBER with a forecast before the reset",
          st["mode"] == "AMBER" and "weekly pace" in st["reason"] and st["week_limit_at"], st)
    check("status line shows the weekly pace arrow", "↑" in out, out)
    st, out = week_case(60, 2)
    check("weekly: 60% after 2 days is RED", st["mode"] == "RED" and "weekly pace" in st["reason"], st)
    st, out = week_case(95, 6)
    check("weekly: 95% is RED by threshold", st["mode"] == "RED" and st["reason"] == "weekly window 95%", st)
    st, out = week_case(50, 3.5)
    check("weekly: no limit forecast when it resets first", st["week_limit_at"] is None and st["mode"] == "GREEN", st)
    st, out = week_case(19, 1.2)
    check("weekly: 19% after 1.2 days gives no forecast (forecast follows the 20% rule)",
          st["week_limit_at"] is None and st["mode"] == "GREEN", st)
    con = sqlite3.connect(GOV / "ledger.db"); n1 = con.execute("select count(*) from snap").fetchone()[0]; con.close()
    check("snapshots still written with the extra state fields", n1 - n0 == 8, (n0, n1))
    sys.path.insert(0, str(SCRIPTS))
    from statusline import week_eta  # pure function
    t = int(time.time())
    check("weekly forecast: elapsed floored at one day, like the pace (25% after 6 h -> day 4)",
          abs(week_eta(25, t + int(6.75 * 86400)) - (t - 6 * 3600 + 4 * 86400)) < 5, week_eta(25, t + int(6.75 * 86400)))
    week_case(45, 2)
    rc, out = run("status.py")
    check("status explains the mode and forecasts the weekly limit", "Mode reason: weekly pace" in out
          and "weekly limit is reached" in out, out)
    rc, out = run("advice.py", stdin=json.dumps({"session_id": "t", "prompt": "hi"}))
    check("advice line names the reason", "AMBER (weekly pace" in out, out)

    # --- desktop app: get_usage import ---
    def usage_payload(five, five_left_s, week=19, status="ok", extra=None, plan="Pro"):
        now = time.time()
        iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(t))
        wins = [{"label": "5-hour limit", "percentUsed": five, "resetsAt": iso(now + five_left_s), "resetsIn": "x"},
                {"label": "Weekly · all models", "percentUsed": week, "resetsAt": iso(now + 5.9 * 86400), "resetsIn": "x"}]
        wins += extra or []
        return json.dumps({"plan": {"status": status, "plan": plan, "windows": wins,
                                    "extraUsage": {"enabled": False, "currency": "USD"}},
                           "context": {"session": "self", "status": "ok", "tokensUsed": 191322,
                                       "contextWindow": 400000, "percentUsed": 48, "categories": []}})
    con = sqlite3.connect(GOV / "ledger.db"); n0 = con.execute("select count(*) from snap").fetchone()[0]; con.close()
    rc, out = run("usage_import.py", stdin=usage_payload(88, 2 * 3600 + 360))
    st = json.loads((GOV / "state.json").read_text())
    check("desktop import: 88% with 2h06m left is RED by 5-hour pace",
          st["mode"] == "RED" and st["reason"].startswith("5-hour pace") and st["five_hour_pace"] > 1.5, st)
    check("desktop import maps windows, context, plan and source",
          st["five_hour_pct"] == 88 and st["seven_day_pct"] == 19 and st["ctx_tokens"] == 191322
          and st["source"] == "desktop" and st["plan"] == "Pro" and st["extra_usage"] is False
          and abs(st["five_hour_reset"] - (time.time() + 7560)) < 120, st)
    con = sqlite3.connect(GOV / "ledger.db"); n1 = con.execute("select count(*) from snap").fetchone()[0]
    row = con.execute("select * from snap order by rowid desc limit 1").fetchone(); con.close()
    check("desktop import writes one 11-column snap row", n1 - n0 == 1 and len(row) == 11 and row[-1] == "RED", (n0, n1, row))
    before = (GOV / "state.json").read_text()
    for name, payload in [("not_applicable", usage_payload(10, 3600, status="not_applicable")),
                          ("unavailable", usage_payload(10, 3600, status="unavailable")),
                          ("garbage", "not json {"), ("empty object", "{}"),
                          ("no windows", json.dumps({"plan": {"status": "ok", "windows": []}}))]:
        rc, out = run("usage_import.py", stdin=payload)
        check(f"desktop import: {name} leaves state.json unchanged",
              rc == 0 and (GOV / "state.json").read_text() == before and out.count("\n") <= 1 and "unchanged" in out, out)
    rc, out = run("usage_import.py", stdin=usage_payload(20, 4 * 3600, extra=[
        {"label": "Weekly · Fable", "percentUsed": 95, "resetsAt": "2026-12-23T12:00:00.000Z"},
        {"label": "Weekly · Opus", "percentUsed": 40, "resetsAt": "2026-12-23T12:00:00.000Z"}]))
    st = json.loads((GOV / "state.json").read_text())
    check("desktop import: a per-model window at 95% is avoided and named in the reason",
          st["model_windows"] == {"fable": 95, "opus": 40} and st["avoid_models"] == ["fable"]
          and "avoid fable" in st["reason"] and st["mode"] == "GREEN", st)
    rc, out = run("status.py")
    check("status shows the desktop source, plan and per-model windows",
          "desktop app" in out and "plan: Pro" in out and "fable 95% (avoid)" in out and "Fable: not available" in out, out)
    check("desktop state holds no prompt text or session id",
          "self" not in (GOV / "state.json").read_text() and st["session"] is None, st)
    run("statusline.py", stdin=status_input(30, 20_000))
    rc, out = run("status.py")
    check("status shows the CLI status line as source", "source: CLI status line" in out, out)


def budget():
    """Dollar budget and hard stop."""
    run("statusline.py", stdin=status_input(30, 20_000))  # creates the ledger
    # --- dollar budget (pay-per-token) ---
    sys.path.insert(0, str(SCRIPTS))
    from statusline import decide  # pure function: safe to import here

    def pyrun(code):
        p = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {str(SCRIPTS)!r}); " + code],
                           env=ENV, capture_output=True, text=True, encoding="utf-8")
        return p.stdout.strip() + p.stderr.strip()

    run("config.py", "reset")
    run("statusline.py", stdin=status_input(30, 20_000))
    st = json.loads((GOV / "state.json").read_text())
    rc, out = run("status.py")
    check("no budget: mode, state and status unchanged", st["mode"] == "GREEN" and "budget_usd" not in st
          and "budget:" not in out, (st, out))

    import datetime as _dt
    at = lambda *a: int(_dt.datetime(*a).timestamp())
    now = at(2025, 3, 12, 12)  # a Wednesday: week from Mon 10 March, month from 1 March
    con = sqlite3.connect(GOV / "ledger.db")
    for sess, ts, cost in [("bA", at(2025, 3, 9, 10), 2), ("bA", at(2025, 3, 10, 10), 5),
                           ("bB", at(2025, 3, 12, 9), 1), ("bB", at(2025, 3, 12, 11), 4),
                           ("bC", at(2025, 2, 20), 9),
                           ("bE", at(2025, 3, 11), 1), ("bE", at(2025, 3, 12, 8), 3)]:
        con.execute("insert into snap(ts,session,cost_usd) values(?,?,?)", (ts, sess, cost))
    for ts, usd in [(at(2025, 3, 12, 10), 0.5), (at(2025, 3, 5, 10), 10)]:
        con.execute("insert into runs(ts,run_id,task_type,model,effort,cost_usd,success,source) "
                    "values(?,?,?,?,?,?,?,?)", (ts, "d", "search", "haiku", "low", usd, 1, "dispatcher"))
    con.commit(); con.close()
    out = pyrun(f"from ledger import spend; print([spend(p, {now}) for p in ('day', 'week', 'month')])")
    check("spend: sessions spanning the period start count only their increase; dispatcher runs added",
          out == "[6.5, 10.5, 22.5]", out)
    run("config.py", "set", "budget_usd", "100")  # week spend 10.5 = 10.5 % on Wednesday: no forecast
    out = pyrun(f"from ledger import budget; print(budget(now={now})['at'])")
    check("budget forecast: none below 20 % spent (same rule as the pace)", out == "None", out)
    run("config.py", "set", "budget_usd", "40")  # 26 %, 2.5 days in: reached on day 9.5 -> after the week
    out = pyrun(f"from ledger import budget; print(budget(now={now})['at'])")
    check("budget forecast: none when the period ends first", out == "None", out)
    run("config.py", "set", "budget_usd", "20")  # 52 %, 2.5 days in: reached on day 4.8
    out = pyrun(f"from ledger import budget; b = budget(now={now}); print(b['start'] < b['at'] < b['end'])")
    check("budget forecast: given at 52 % after 2.5 days", out == "True", out)
    run("config.py", "set", "budget_usd", "off")

    B = lambda spent, usd, pace: dict(spent=spent, usd=usd, pct=spent / usd * 100, pace=pace)
    cases = [(B(15, 50, 0.8), "GREEN", ""), (B(5, 50, 3.0), "GREEN", ""),
             (B(36, 50, 1.0), "AMBER", "budget $36 of $50 (pace 1.0)"), (B(20, 50, 1.4), "AMBER", "budget $20 of $50 (pace 1.4)"),
             (B(22.5, 50, 1.8), "AMBER", "budget $22 of $50 (pace 1.8)"), (B(28, 50, 1.6), "RED", "budget $28 of $50 (pace 1.6)"),
             (B(46, 50, 1.0), "RED", "budget $46 of $50 (pace 1.0)")]
    got = [decide(10, 10, 0, 0, b) for b, _, _ in cases]
    check("budget pace: GREEN / AMBER / RED thresholds with reasons",
          got == [(m, r) for _, m, r in cases], got)
    check("budget: plan limits still win the reason when they are worse",
          decide(95, 10, 0, 0, B(46, 50, 1.0)) == ("RED", "5-hour window 95%"))

    spent0 = float(pyrun("from ledger import spend; print(spend('week'))"))
    con = sqlite3.connect(GOV / "ledger.db")
    con.execute("insert into snap(ts,session,cost_usd) values(?,?,?)", (int(time.time()) - 60, "bNow", 8))
    con.commit(); con.close()
    run("config.py", "set", "budget_usd", f"{(spent0 + 8) / 0.8:.4f}")
    api_in = json.dumps({"session_id": "k", "model": {"id": "claude-opus-5-6", "display_name": "Opus"},
                         "context_window": {"total_input_tokens": 80_000}, "cost": {"total_cost_usd": 0},
                         "prompt_cache": {"hit_ratio": 0.5, "warm": False}})
    rc, out = run("statusline.py", stdin=api_in)
    st = json.loads((GOV / "state.json").read_text())
    check("budget at 80 % of the week: AMBER or RED with a budget reason, shown in the status line",
          st["mode"] in ("AMBER", "RED") and st["reason"].startswith("budget $") and st["budget_usd"] > 0
          and "budget $" in out and st["api_key"] is True, (st, out))
    rc, out = run("status.py")
    check("status shows the budget line with the list-price caveat",
          "budget: $" in out and "this week" in out and "list-price estimate" in out and "API key session" in out, out)
    rc, out = run("advice.py", stdin=json.dumps({"session_id": "k", "prompt": "go on"}))
    check("advice: API-key session with a cold cache gets the 5-minute cache line", "5-minute cache" in out, out)
    rc, out = run("report.py", "--text")
    check("text report shows spend per day and cost per successful task",
          "list-price spend per day:" in out and "cost per successful task:" in out and "budget: $" in out, out[-600:])

    agent = json.dumps({"session_id": "k", "tool_name": "Agent", "tool_input": {"subagent_type": "Explore"}})
    bash = lambda c: json.dumps({"session_id": "k", "tool_name": "Bash", "tool_input": {"command": c}})
    run("config.py", "set", "budget_usd", "1")
    rc, out = run("track_usage.py", stdin=agent)
    check("hard stop is off by default, even over budget", rc == 0, out)
    run("config.py", "set", "budget_hard_stop", "on")
    rc, out = run("track_usage.py", stdin=agent)
    rc2, out2 = run("filter_test_output.py", stdin=bash("ls"))
    check("hard stop blocks tool calls once the budget is spent, saying how to lift it",
          rc == 2 and rc2 == 2 and "set budget_usd" in out and "budget_hard_stop off" in out, (rc, out, rc2, out2))
    rc, out = run("filter_test_output.py", stdin=bash("python ~/.claude/governor/config.py set budget_hard_stop off"))
    check("hard stop still allows config.py", rc == 0, out)
    run("config.py", "set", "budget_usd", "off")
    rc, out = run("track_usage.py", stdin=agent)
    check("hard stop never blocks without a budget", rc == 0, out)
    run("config.py", "reset")


def savings():
    """Savings calculated from transcripts and the ledger."""
    H2 = HOME / "savings"
    E2 = dict(ENV, HOME=str(H2), USERPROFILE=str(H2))
    sv = lambda: json.loads(subprocess.run([sys.executable, str(SCRIPTS / "savings.py"), "--json"], env=E2,
                                           capture_output=True, text=True, encoding="utf-8").stdout)
    z = sv()
    check("savings with zero data: not measured, no fake numbers",
          z["measured"] is False and z["net_usd"] is None and z["net_tokens"] is None
          and all(x["basis"] == "not measured" and x["usd"] is None for x in z["sources"]), z)
    p2 = subprocess.run([sys.executable, str(SCRIPTS / "report.py"), "--text"], env=E2, capture_output=True, text=True, encoding="utf-8")
    check("report with zero data says savings are not measured", p2.returncode == 0 and "not measured yet" in p2.stdout,
          p2.stdout[-300:] + p2.stderr[-300:])
    check("usage by model lists unused price-list models as not used",
          all(f"{m} not used" in p2.stdout for m in ("haiku", "sonnet", "opus", "fable")), p2.stdout[-400:])
    # synthetic transcripts in Claude Code's format: a main session and two subagents
    now = int(time.time())
    t0 = now - 3000
    iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(t))
    asst = lambda mid, t, model, u, content=None: json.dumps({"type": "assistant", "timestamp": iso(t), "message": {
        "id": mid, "model": model, "usage": u, "content": content or [{"type": "text", "text": "secret project text"}]}})
    cmd = "python ~/.claude/governor/task.py route bugfix"
    opus_u = {"input_tokens": 0, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 1000, "output_tokens": 10}
    proj = H2 / ".claude" / "projects" / "p"
    (proj / "s1" / "subagents").mkdir(parents=True)
    (proj / "s1.jsonl").write_text("\n".join([
        asst("m1", t0, "claude-opus-5-6", dict(opus_u, cache_read_input_tokens=0, cache_creation_input_tokens=1000,
                                                cache_creation={"ephemeral_1h_input_tokens": 1000, "ephemeral_5m_input_tokens": 0})),
        asst("m1", t0, "claude-opus-5-6", opus_u),  # the same message again (one line per content block)
        asst("m2", t0 + 10, "claude-opus-5-6", opus_u, [{"type": "tool_use", "id": "tu1", "name": "Skill",
                                                         "input": {"skill": "token-warden"}}]),
        asst("m3", t0 + 20, "claude-opus-5-6", opus_u, [{"type": "tool_use", "id": "tu2", "name": "Bash", "input": {"command": cmd}}]),
        json.dumps({"type": "user", "timestamp": iso(t0 + 21), "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "tu2", "content": "ok"}]}}),
        asst("m4", t0 + 300, "claude-opus-5-6", opus_u), asst("m5", t0 + 400, "claude-opus-5-6", opus_u),
        json.dumps({"type": "system", "subtype": "compact_boundary", "timestamp": iso(t0 + 450)}),
        asst("m6", t0 + 500, "claude-opus-5-6", opus_u)]) + "\n", encoding="utf-8")
    sub = proj / "s1" / "subagents"
    for name, typ in (("agent-a", "Explore"), ("agent-b", "web-fetch")):
        (sub / f"{name}.meta.json").write_text(json.dumps({"agentType": typ, "model": "claude-haiku-5-5"}), encoding="utf-8")
        (sub / f"{name}.jsonl").write_text("\n".join([
            asst(f"{name}1", t0 + 100, "claude-haiku-5-5", {"input_tokens": 0, "cache_creation_input_tokens": 5000,
                                                            "cache_read_input_tokens": 0, "output_tokens": 200}),
            asst(f"{name}2", t0 + 200, "claude-haiku-5-5", {"input_tokens": 0, "cache_creation_input_tokens": 0,
                                                            "cache_read_input_tokens": 25000, "output_tokens": 1000})]) + "\n",
            encoding="utf-8")
    sk = H2 / ".claude" / "skills" / "token-warden"
    sk.mkdir(parents=True)
    (sk / "SKILL.md").write_text("---\nname: token-warden\ndescription: " + "d" * 300 + "\n---" + "b" * 3000, encoding="utf-8")
    c2 = sqlite3.connect(H2 / ".claude" / "governor" / "ledger.db")
    c2.executemany("insert into usage_events values(?,?,?,?,?,?,?)", [
        (t0 - 600, "s1", "agent", "Explore", "haiku", "low", ""),
        (t0 - 500, "s1", "switch_blocked", "switch", "sonnet", None, "200000")])
    c2.execute("insert into runs(ts,run_id,task_type,model,effort,cost_usd,outcome,success,source) "
               "values(?,?,?,?,?,?,?,?,?)", (now, "j1", "summary", "haiku", "low", 0.01, "success", 1, "dispatcher"))
    c2.commit()
    a = sv()
    src = {x["key"]: x for x in a["sources"]}
    # delegation, Explore only: haiku 5000 5m-write + 200 out, then 25000 read + 1000 out; the same tokens at Opus
    d_with = (5000 * 0.125 + 200 * 0.5 + 25000 * 0.01 + 1000 * 0.5) / 1e6
    d_without = (5000 * 5 + 200 * 20 + 25000 * 0.2 + 1000 * 20) / 1e6
    kept = 25000 - 5000 - 1000  # context growth minus the answer; 2 main turns follow before the compaction
    ctx_usd = kept * (8 + 2 * 0.2) / 1e6
    check("savings: delegation and context come from the transcripts, built-in agents are not counted",
          abs(src["delegation"]["usd"] - (d_without - d_with)) < 1e-6 and src["delegation"]["count"] == 1
          and src["delegation"]["tokens"] == 31200 and src["context"]["tokens"] == kept
          and abs(src["context"]["usd"] - ctx_usd) < 1e-6, src)
    check("savings: blocked switch and dispatcher are calculated from the ledger",
          abs(src["cache"]["usd"] - 0.78) < 1e-6 and src["cache"]["tokens"] == 200000
          and abs(src["dispatcher"]["usd"] - 0.39) < 1e-6 and src["escalations"]["basis"] == "not measured", src)
    o_tok = 100 + 1000 + len(cmd) / 3 + len(json.dumps("ok")) / 3
    o_usd = (100 * (8 + 5 * 0.2) + 1000 * (8 + 3 * 0.2) + (len(cmd) + len(json.dumps("ok"))) / 3 * (8 + 2 * 0.2)) / 1e6
    net = (d_without - d_with) + ctx_usd + 0.78 + 0.39 - o_usd
    check("savings: the skill's overhead (file sizes, task.py calls, later turns) is subtracted",
          a["overhead"]["tokens"] == -round(o_tok) and abs(a["overhead"]["usd"] + o_usd) < 1e-4
          and a["overhead"]["tasks"] == 1 and abs(a["net_usd"] - net) < 1e-4
          and a["net_tokens"] == 31200 + kept + 200000 - round(o_tok), (a["overhead"], a["net_usd"], net))
    check("savings: with vs without adds up and every model's usage is listed",
          abs(a["compare"]["without_usd"] - a["compare"]["with_usd"] - a["net_usd"]) < 1e-3
          and a["models"]["haiku"]["subagent_tokens"] == 2 * 31200 and a["models"]["opus"]["main_tokens"] > 0, a["compare"])
    cache_t = (H2 / ".claude" / "governor" / "transcript_cache.json").read_text(encoding="utf-8")
    check("transcript cache holds numbers only, no text or paths", "secret project" not in cache_t
          and "projects" not in cache_t and "governor" not in cache_t, cache_t[:200])
    c2.execute("insert into runs(ts,run_id,task_type,model,effort,outcome,success,quality,source,session) "
               "values(?,?,?,?,?,?,?,?,?,?)", (now, "", "search", "haiku", "low", "escalated", 0, 2, "session", "s1"))
    c2.execute("insert into usage_events values(?,?,?,?,?,?,?)", (now, "s1", "switch_allowed", "switch", "sonnet", None, ""))
    c2.commit(); c2.close()
    b = sv()
    srcb = {x["key"]: x for x in b["sources"]}
    check("savings: an escalation reduces savings; an allowed switch cancels its block",
          abs(srcb["escalations"]["usd"] + d_without) < 1e-6 and srcb["escalations"]["tokens"] == -31200
          and srcb["cache"]["basis"] == "not measured" and abs(b["net_usd"] - (net - 0.78 - d_without)) < 1e-4,
          (srcb["escalations"], b["net_usd"]))


def hold():
    """Cold-session hold."""
    P3.mkdir(parents=True)
    tools = json.dumps({"type": "api-request-blob", "tools": [{"name": "CronCreate", "description": "x"}, {"name": "ScheduleWakeup"}]})
    transcript("cold", tools, reply(251_000, 3 * 86400))  # real transcripts also hold the tool definitions
    first, second = send("cold"), send("cold")
    check("cold and large session: held once with cost and choice, then let through",
          held(first) and all(x in json.loads(first[1])["reason"] for x in ("251K", "$2.01", "$0.05", "/clear", "send the same"))
          and "secret" not in first[1] and not held(second) and second[0] == 0, (first, second))
    transcript("cold", reply(251_000, 3 * 86400), reply(252_000, 7200))
    check("a new idle period is held again", held(send("cold")))
    transcript("warm", reply(251_000, 1800))
    transcript("small", reply(90_000, 3 * 86400))
    transcript("side", reply(90_000, 7300), reply(400_000, 7200, side=True))
    check("warm, small and subagent-only large contexts are never held",
          not any(held(send(s)) for s in ("warm", "small", "side")))
    transcript("api", reply(251_000, 600, ttl="5m"))
    r = send("api")
    check("the 5-minute cache (API key) is cold after 10 minutes, at its own write price; the 1-hour cache is not",
          held(r) and "$1.25" in r[1], r)

    for i, (prompt, env, extra) in enumerate([
            ("<task-notification>\n<task-id>x</task-id></task-notification>", None, {}),
            ("<system-reminder>\nnote</system-reminder>\n<side-sessions-event>x</side-sessions-event>", None, {}),
            ("<scheduled-task name='x'>go</scheduled-task>", None, {}),
            ("Another Claude session sent a message:\n<cross-session-message from='x'>hi</cross-session-message>", None, {}),
            ("<agent-message from='x'>done</agent-message>", None, {}),
            ("Permission granted for this exact command only, as one whole string: x", None, {}),
            ("/deploy staging", None, {}),
            ("hello", {"CLAUDE_CODE_SESSION_ATTENDED": "0"}, {}),
            ("hello", {"CLAUDE_CODE_SESSION_ATTENDED": "", "CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}, {}),
            ("hello", {"CLAUDE_CODE_SESSION_ATTENDED": "", "CLAUDE_CODE_ENTRYPOINT": ""}, {}),
            ("hello", None, {"agent_id": "a1"}),
            ("look", None, {"attachments": [{"type": "image"}]}), ("", None, {}), (None, None, {})]):
        transcript(f"auto{i}", reply(251_000, 86400))
        r = send(f"auto{i}", prompt, env, **extra)
        check(f"never held: {(prompt or 'no text').split()[0][:24]} {env or ''} {','.join(extra)}".rstrip(), r[0] == 0 and not held(r), r)
    transcript("loop", json.dumps({"type": "assistant", "timestamp": iso(90000), "message": {
        "content": [{"type": "tool_use", "id": "toolu_1", "name": "CronCreate", "input": {}}]}}), reply(251_000, 86400))
    check("never held: a session with a loop or schedule (its prompts look typed)", not held(send("loop")))
    check("pasted text is still a typed message", (transcript("paste", reply(251_000, 86400)),
                                                   held(send("paste", "<pasted_content id='1'>x</pasted_content> fix this")))[1])

    broken = [run3("advice.py", stdin=x) for x in ("", "{broken", "[]", "null")]
    (P3 / "junk.jsonl").write_bytes(b'\xff\xfe{"usage" "assistant"\n{"type":"assistant","usage":1,"message":[]}\n\n')
    (P3 / "empty.jsonl").write_bytes(b"")
    broken += [send(s) for s in ("junk", "empty", "missing")]
    G3.mkdir(parents=True, exist_ok=True)
    (G3 / "context_notes.json").write_text("{broken")
    transcript("cold2", reply(251_000, 86400))
    check("broken input, transcripts or notes never stop a message", all(r == (0, "") for r in broken), broken)
    check("a damaged notes file is replaced and the hold still happens only once", held(send("cold2")) and not held(send("cold2")))
    (G3 / "context_notes.json").unlink(); (G3 / "context_notes.json").mkdir()  # can't be written
    transcript("cold3", reply(251_000, 86400))
    check("when the hold can't be recorded the message goes through", not held(send("cold3")))
    (G3 / "context_notes.json").rmdir()
    run3("config.py", "set", "cold_session_hold", "off")
    check("cold_session_hold off never holds", not held(send("cold3")))
    run3("config.py", "reset")


def warnings():
    """Context warnings at 150K and 200K."""
    P3.mkdir(parents=True)

    def at(ctx, *more):
        transcript("grow", *more, reply(ctx, 60))
        return send("grow")[1].strip()
    seq = [at(x) for x in (149_000, 151_000, 160_000, 199_000, 201_000, 230_000, 252_000)]
    check("context lines: light at 150K, stronger at 200K, repeated only after 50K growth",
          [bool(x) for x in seq] == [False, True, False, False, True, False, True]
          and "150K" in seq[1] and "handoff note" not in seq[1]
          and all(x in seq[4] for x in ("201K", "$0.04", "handoff note", "/clear")), seq)
    transcript("grow", reply(252_000, 60), compacted(30_000, 30))
    small = send("grow")[1].strip()
    transcript("grow", reply(252_000, 60), compacted(30_000, 30), reply(251_900, 70))  # kept reply, older than the boundary
    kept = send("grow")[1].strip()
    check("a compaction lowers the size, also when older replies are kept after it, and starts the warnings over",
          small == kept == "" and "150K" in at(155_000), (small, kept))
    transcript("comp", reply(251_000, 90000), compacted(30_000, 86400))
    check("a compacted cold session is not held", not held(send("comp")))
    run3("config.py", "set", "context_warnings", "off")
    check("context_warnings off prints nothing", at(290_000) == "")
    run3("config.py", "reset")
    transcript("big", reply(210_000, 60), json.dumps({"type": "user", "timestamp": iso(50), "message": {"content": "x" * 3_000_000}}))
    check("a reply behind a very long entry is still found", "210K" in send("big")[1])

    transcript("gone", reply(251_000, 86400))
    send("gone")  # so the notes also hold a "held" entry
    notes = (G3 / "context_notes.json").read_text(encoding="utf-8")
    check("context notes hold numbers under hashed session ids only", re.fullmatch(r'[\s{}",:0-9a-f]*',
          re.sub(r'"(held|shown|t)"', "", notes)) and "grow" not in notes and "secret" not in notes, notes[:300])


def overhead():
    """Startup overhead of skills and plugins."""
    # overhead: no data, then a skill list with a used, an unused and a built-in skill
    rc, out = run3("overhead.py")
    check("overhead handles no data", rc == 0 and "no skills found" in out and "not measured" in out, out)
    P3.mkdir(parents=True)
    (HOME / ".claude" / "skills" / "mine").mkdir(parents=True)
    (HOME / ".claude" / "skills" / "mine" / "SKILL.md").write_text("---\nname: mine\ndescription: " + "m" * 290 + "\n---\nx", encoding="utf-8")
    rc, out = run3("overhead.py", "--json")
    o = json.loads(out)
    check("overhead without a transcript falls back to SKILL.md files", o["source"] == "files" and o["skills"][0]["tokens"] == 99, o)
    plug = HOME / ".claude" / "plugins" / "x" / "acme"
    (plug / ".claude-plugin").mkdir(parents=True)
    (plug / ".claude-plugin" / "plugin.json").write_text('{"name": "acme"}'); (plug / ".mcp.json").write_text("{}")
    listing = {"mine": "m" * 290, "acme:one": "a" * 600, "acme:two": "b\n- not a skill: " + "b" * 300, "used-plug:go": "g" * 50,
               "quiet-plug:srv": "s" * 80, "dataviz": "d" * 90}
    entry = {"type": "attachment", "timestamp": iso(3600), "attachment": {"type": "skill_listing", "isInitial": True,
             "names": list(listing), "content": "\n".join(f"- {k}: {v}" for k, v in listing.items())}}
    call = lambda i, name, inp, ago: json.dumps({"type": "assistant", "timestamp": iso(ago), "message": {"role": "assistant",
        "content": [{"type": "tool_use", "id": i, "name": name, "input": inp}]}})
    (P3 / "s.jsonl").write_text("\n".join([
        call("t0", "Skill", {"skill": "mine"}, 40 * 86400), json.dumps(entry), call("t1", "Skill", {"skill": "used-plug:go"}, 3000),
        call("t2", "mcp__plugin_quiet-plug_srv__find", {"q": "secret"}, 2900),
        json.dumps({"type": "user", "uuid": "u1", "timestamp": iso(2800), "message": {"content":
                    "<command-name>/dataviz</command-name> secret"}})]) + "\n", encoding="utf-8")
    run3("track_usage.py", stdin=json.dumps({"session_id": "t", "tool_name": "Skill", "tool_input": {"skill": "used-plug:go"}}))
    rc, out = run3("overhead.py", "--json")
    o = json.loads(out)
    g = {r["name"]: r for r in o["groups"]}
    check("overhead lists used and unused skills with their cost; a use before the period does not count",
          [r["name"] for r in o["unused"]] == ["acme", "mine"] and g["acme"]["skills"] == 2 and g["acme"]["mcp"]
          and abs(g["acme"]["tokens"] - (610 + 327) / 3) < 3 and g["used-plug"]["uses"] == 1 and g["quiet-plug"]["uses"] == 1
          and g["dataviz"]["uses"] == 1 and g["dataviz"]["kind"] == "builtin", o["groups"])
    rc, out = run3("overhead.py")
    check("overhead states the period, estimates and that it only recommends",
          all(x in out for x in ("No use recorded is not the same as never used", "estimate", "transcripts since", "ledger since",
                                 "before starting a new session", "Nothing is ever disabled")), out)
    usage = {"plan": {"status": "ok", "plan": "Pro", "windows": [{"label": "5-hour limit", "percentUsed": 10, "resetsAt": None}]},
             "context": {"status": "ok", "tokensUsed": 1000, "categories": [{"name": "MCP tools", "tokens": 23651},
                         {"name": "System prompt", "tokens": 11790}, {"name": "Messages", "tokens": 5}, {"name": "secret-project", "tokens": 7}]}}
    run3("usage_import.py", stdin=json.dumps(usage))
    rc, out = run3("overhead.py")
    stored = (G3 / "startup_categories.json").read_text(encoding="utf-8")
    check("startup parts come from get_usage; only known labels are stored", "MCP tools: 23,651" in out and "not removable" in out
          and "secret" not in stored and "Messages" not in stored, (out, stored))
    reports = [run3("report.py", "--text")[1]]
    run3("report.py"); run3("report.py", "--md", str(HOME / "v"))
    reports += [(G3 / "report.html").read_text(encoding="utf-8"), (HOME / "v" / "Token Warden report.md").read_text(encoding="utf-8")]
    run3("config.py", "set", "overhead_report", "off")
    off = run3("report.py", "--text")[1]
    check("every report format has the startup overhead; overhead_report off removes it",
          all("tartup overhead" in r and "acme" in r for r in reports) and "tartup overhead" not in off,
          [("tartup overhead" in r, "acme" in r) for r in reports + [off]])
    state = "".join(f.read_text(encoding="utf-8", errors="replace") for f in G3.iterdir() if f.suffix in (".json", ".db"))
    check("no prompt text, project name or path in any stored file", "secret" not in state and "acme" not in state
          and str(P3) not in state)


def repository():
    """The repository itself must hold nothing personal (it is meant to be public)."""
    # --- ready for the public ---
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    check("README has no placeholder URL", "<you>" not in readme)
    ver = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    market = (ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    check("version matches in plugin, marketplace, README and changelog",
          f'"{ver}"' in market and f"Version {ver}" in readme and f"## {ver} " in changelog, ver)
    png = (ROOT / ".claude-plugin" / "icon.png").read_bytes()
    size = (int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big"))
    check("plugin icon is a square PNG, 512-2048 px, under 2 MB", png[:8] == b"\x89PNG\r\n\x1a\n"
          and size[0] == size[1] and 512 <= size[0] <= 2048 and len(png) < 2_000_000, size)
    import ast
    old = []
    for f in [*SCRIPTS.glob("*.py"), *(ROOT / "tools").glob("*.py")]:
        try:
            ast.parse(f.read_text(encoding="utf-8"), feature_version=(3, 8))
        except SyntaxError as e:
            old.append(f"{f.name}: {e}")
    check("scripts parse as Python 3.8", not old, old)

    PRIVATE = re.compile(r"[A-Za-z]:\\\\Users\\\\(?!x\\\\|ana\\\\)\w+|[A-Za-z]:/Users/(?!x/|ana/)\w+|/home/(?!ana/|x/)\w+/|/Users/(?!x/|ana/)\w+/"
                         r"|[\w.+-]+@(?!example\.com|corp\.com|anthropic\.com)[\w-]+\.(?:com|net|org|io|rs)"
                         r"|sk-ant-(?!abc123)[\w-]{10,}|ghp_[A-Za-z0-9]{30,}|github_pat_\w{20,}")
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    hits = []
    for f in files:
        try:
            t = (ROOT / f).read_text(encoding="utf-8")
        except Exception:
            continue
        hits += [f"{f}: {m.group(0)}" for m in PRIVATE.finditer(t)]
    check("repository has no personal paths, e-mail addresses or tokens", not hits, hits[:5])


GROUPS = [core, hold, reports, modes, budget, install, warnings, overhead, switches, savings, repository]  # slowest first
RESULT = "##result "


def run_group(fn):
    """Child process: run one group and end with a machine-readable result line."""
    try:
        fn()
    except Exception:  # the rest of the group didn't run: that is a failure, not a smaller total
        failures.append(f"{fn.__name__} stopped early: {traceback.format_exc()}")
    finally:
        shutil.rmtree(HOME, ignore_errors=True)
    print(RESULT + json.dumps({"passed": passed, "failures": failures}), flush=True)
    return 1 if failures else 0


def start_group(fn):
    """Parent: run one group in its own process. Returns (name, output, passed, failures, seconds)."""
    t0 = time.time()
    try:
        p = subprocess.run([sys.executable, str(pathlib.Path(__file__).resolve()), "--child", fn.__name__],
                           env=dict(os.environ, PYTHONIOENCODING="utf-8"), stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", timeout=600)
        out, code = p.stdout, p.returncode
    except subprocess.TimeoutExpired as ex:
        out, code = str(ex.stdout or ""), "timeout"
    body, _, res = out.rpartition(RESULT)
    try:
        r = json.loads(res)
        ok, bad = r["passed"], r["failures"]
    except Exception:
        body, ok, bad, code = out, 0, [], f"{code}, no result line"
    if code != 0 and not bad:
        bad = [f"{fn.__name__} ended without a result (exit {code}): {out[-600:]}"]
    return fn.__name__, body.rstrip(), ok, bad, time.time() - t0


def main():
    names = {g.__name__: g for g in GROUPS}
    ap = argparse.ArgumentParser(description="Token Warden smoke test")
    ap.add_argument("--group", choices=names, help="run only this group")
    ap.add_argument("--jobs", type=int, default=max(2, min(os.cpu_count() or 2, 8)), help="groups at a time")
    ap.add_argument("--child", choices=names, help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a.child:
        return run_group(names[a.child])
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    t0, total, bad = time.time(), 0, []
    todo = [names[a.group]] if a.group else GROUPS
    with concurrent.futures.ThreadPoolExecutor(max(1, a.jobs)) as pool:
        for name, out, ok, fails, secs in pool.map(start_group, todo):
            print(f"== {name}: {ok} passed, {len(fails)} failed ({secs:.1f} s)\n{out}\n", flush=True)
            total += ok + len(fails)
            bad += [f"[{name}] {f}" for f in fails]
    print(f"{f'All {total} checks passed' if not bad else f'{len(bad)} of {total} checks failed'} "
          f"in {time.time() - t0:.1f} s ({len(todo)} groups, up to {a.jobs} at a time)")
    for f in bad:
        print(" - " + f)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
