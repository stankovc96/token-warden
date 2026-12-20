#!/usr/bin/env python3
"""Savings of Token Warden against a baseline of "everything on Opus 5.5 at medium" (what you would run
without the skill), calculated in Python from data on this machine only. 0 tokens.

  savings.py              short text summary, last 7 days
  savings.py --days N     another period
  savings.py --json       the full breakdown as JSON

Data used, nothing else:
  - Claude Code's session transcripts (~/.claude/projects/**.jsonl): per message only the model, the
    token usage, the time, the subagent type, and the size of task.py / Skill calls. Message text is not
    read into the result and nothing from them is stored.
  - the ledger (dispatcher runs and their cost, blocked model switches with their context size, logged
    task outcomes) and the list prices in models.json.
A source with no data shows "not measured", never zero or a guess. The one conversion used is
characters / 3 = tokens for the skill's own files (the same rule as the memory files in report.py).
The baseline prices the same tokens at Opus; that the same work would take as many tokens on Opus is
the comparison's premise, not a measurement. Net = savings minus the skill's own overhead and minus
escalations from too-cheap first attempts.

Units: "tokens" are tokens Opus did not process; "$" is list price (incl. cache writes and re-reads),
not your bill.
"""
import argparse, datetime, json, pathlib, re, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from ledger import db, rung  # noqa: E402

BASE = "opus"  # baseline model; effort medium
CHARS_PER_TOKEN = 3
PROJECTS = pathlib.Path.home() / ".claude" / "projects"
# Subagents Token Warden routes to (its subagents/ folder). Built-in agents such as web-fetch pick their own
# model with or without the skill, so they are not counted as its savings.
SKILL_AGENTS = {"explore", "quick", "builder", "architect", "deep"}
MSG_ID = re.compile(r'"id":\s*"(msg_[^"]+)"')


def catalogue():
    try:
        return json.loads(pathlib.Path(__file__).with_name("models.json").read_text(encoding="utf-8"))["models"]
    except Exception:
        return {}


def alias(model, cat):
    """'claude-haiku-5-5' / 'haiku' / 'Haiku' -> 'haiku'; 'inherit' or unknown -> None."""
    m = (model or "").lower()
    return next((k for k in cat if k in m), None)


def per_m(x):
    return x / 1_000_000


def price(u, m):
    """List-price $ of one API usage record at model prices m."""
    cc = u.get("cache_creation") or {}
    w1, w5 = cc.get("ephemeral_1h_input_tokens"), cc.get("ephemeral_5m_input_tokens")
    if w1 is None and w5 is None:
        w1, w5 = 0, u.get("cache_creation_input_tokens") or 0
    return per_m((u.get("input_tokens") or 0) * m["input"] + (w5 or 0) * m["cache_write_5m"]
                 + (w1 or 0) * m["cache_write_1h"] + (u.get("cache_read_input_tokens") or 0) * m["cache_read"]
                 + (u.get("output_tokens") or 0) * m["output"])


def ctx_of(u):
    return (u.get("input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0) + (u.get("cache_read_input_tokens") or 0)


def tok_of(u):
    return ctx_of(u) + (u.get("output_tokens") or 0)


def _ts(s):
    try:
        return datetime.datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


USAGE_KEYS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")


def _slim(u):
    """Only the token counts of a usage record."""
    out = {k: u.get(k) or 0 for k in USAGE_KEYS}
    cc = u.get("cache_creation") or {}
    if cc:
        out["cache_creation"] = {k: cc.get(k) or 0 for k in ("ephemeral_1h_input_tokens", "ephemeral_5m_input_tokens")}
    th = (u.get("output_tokens_details") or {}).get("thinking_tokens")
    if th:
        out["output_tokens_details"] = {"thinking_tokens": th}
    return out


def parse_file(f, prev=None):
    """Numbers from one transcript, continuing at the byte offset of `prev` (transcripts only grow).
    Returns dict(offset, size, mtime, task_ids, msgs=[[id, ts, model, usage]], events=[[ts, kind, chars]],
    compacts=[ts], type, model). Holds no message text."""
    st = f.stat()
    sub = f.parent.name == "subagents"
    d = prev if prev and prev.get("offset", 0) <= st.st_size else None
    d = d or dict(offset=0, task_ids=[], msgs=[], events=[], compacts=[], type=None, model=None)
    if sub and not d.get("type"):
        try:
            meta = json.loads(f.with_name(f.stem + ".meta.json").read_text(encoding="utf-8"))
            d["type"], d["model"] = meta.get("agentType"), meta.get("model")
        except Exception:
            pass
    task_ids = set(d["task_ids"])
    seen = {m[0] for m in d["msgs"]}
    with open(f, "rb") as fh:
        fh.seek(d["offset"])
        for raw in fh:
            if not raw.endswith(b"\n"):
                break  # a line still being written: read it next time
            d["offset"] += len(raw)
            line = raw.decode("utf-8", errors="replace")
            # parse only what is needed: new assistant messages, task.py / Skill calls and their results,
            # and compaction markers (a compaction clears the context, so later turns stop re-reading it)
            tool = not sub and (('"tool_use"' in line and (("task.py" in line and "governor" in line)
                                                            or ('"Skill"' in line and "token-warden" in line)))
                                or (task_ids and '"tool_result"' in line and any(i in line for i in task_ids)))
            if not sub and '"compact_boundary"' in line:
                try:
                    t = _ts(json.loads(line).get("timestamp"))
                    if t:
                        d["compacts"].append(t)
                except ValueError:
                    pass
                continue
            usage = '"usage"' in line and '"assistant"' in line
            if usage:
                mid = MSG_ID.search(line)
                if mid and mid.group(1) in seen:
                    usage = False
            if not usage and not tool:
                continue
            try:
                j = json.loads(line)
            except ValueError:
                continue
            m = j.get("message")
            ts = _ts(j.get("timestamp"))
            if not isinstance(m, dict) or ts is None:
                continue
            u = m.get("usage")
            if usage and j.get("type") == "assistant" and isinstance(u, dict) and m.get("id") not in seen:
                seen.add(m.get("id"))  # a message is logged once per content block: count it once
                d["msgs"].append([m.get("id"), ts, m.get("model"), _slim(u)])
            if tool and isinstance(m.get("content"), list):
                for b in m["content"]:
                    if not isinstance(b, dict):
                        continue
                    if b.get("type") == "tool_use":
                        inp = b.get("input") or {}
                        cmd = str(inp.get("command") or "")
                        if b.get("name") == "Bash" and "governor" in cmd and "task.py" in cmd:
                            task_ids.add(b.get("id"))
                            d["events"].append([ts, "task", len(cmd)])
                        elif b.get("name") == "Skill" and "token-warden" in str(inp.get("skill") or ""):
                            d["events"].append([ts, "skill", 0])
                    elif b.get("type") == "tool_result" and b.get("tool_use_id") in task_ids:
                        d["events"].append([ts, "task_out", len(json.dumps(b.get("content"), ensure_ascii=False))])
    d.update(task_ids=sorted(task_ids), size=st.st_size, mtime=st.st_mtime)
    return d


def scan(days=7, now=None, root=None, cache=None):
    """Usage from the transcripts of the last `days` days. Returns dict(sessions={id: dict(turns=[ts],
    events=[(ts, kind, chars)], compacts=[ts])}, agents=[dict(session, type, model, recs=[(ts, model, usage)])],
    main=[(model, usage)]). A cache (default ~/.claude/governor/transcript_cache.json) keeps per file only these
    numbers under a hash of its path, so a later run reads just the new lines."""
    from ledger import HOME
    import hashlib
    root = PROJECTS if root is None else root
    cache = (HOME / "transcript_cache.json") if cache is None else cache
    now = time.time() if now is None else now
    s0 = now - days * 86400
    sessions, agents, main, seen = {}, [], [], set()
    if not root.exists():
        return dict(sessions=sessions, agents=agents, main=main)
    try:
        store = json.loads(cache.read_text(encoding="utf-8")) if cache else {}
    except Exception:
        store = {}
    keep = {}
    for f in root.rglob("*.jsonl"):
        try:
            st = f.stat()
        except OSError:
            continue
        if st.st_mtime < s0:
            continue
        key = hashlib.sha1(str(f).encode("utf-8", "replace")).hexdigest()[:20]
        prev = store.get(key)
        try:
            d = prev if prev and prev.get("size") == st.st_size and prev.get("mtime") == st.st_mtime \
                else parse_file(f, prev)
        except OSError:
            continue
        keep[key] = d
        sub = f.parent.name == "subagents"
        sess = f.parent.parent.name if sub else f.stem
        msgs = [m for m in d["msgs"] if m[1] >= s0 and m[0] not in seen]
        seen.update(m[0] for m in msgs)
        if sub:
            if msgs:
                agents.append(dict(session=sess, type=d.get("type") or "?", model=d.get("model") or msgs[-1][2],
                                   recs=sorted(((m[1], m[2], m[3]) for m in msgs), key=lambda r: r[0])))
            continue
        s = sessions.setdefault(sess, dict(turns=[], events=[], compacts=[]))
        s["turns"] += [m[1] for m in msgs]
        s["events"] += [tuple(e) for e in d["events"] if e[0] >= s0]
        s["compacts"] += [c for c in d["compacts"] if c >= s0]
        main += [(m[2], m[3]) for m in msgs]
    for k, v in store.items():  # keep a longer report's files cached too (35 days)
        if k not in keep and v.get("mtime", 0) >= now - 35 * 86400:
            keep[k] = v
    if cache:
        try:
            tmp = cache.with_suffix(".tmp")
            tmp.write_text(json.dumps(keep), encoding="utf-8")
            tmp.replace(cache)
        except OSError:
            pass
    return dict(sessions={k: v for k, v in sessions.items() if v["turns"]}, agents=agents, main=main)


def skill_sizes():
    """(always-loaded chars, body chars): the skill's description plus the routing block in ~/.claude/CLAUDE.md,
    and the SKILL.md body that loads on first use. None when the files are not found."""
    home = pathlib.Path.home() / ".claude"
    for p in (home / "skills" / "token-warden" / "SKILL.md", pathlib.Path(__file__).resolve().parent.parent / "SKILL.md"):
        if p.exists():
            t = p.read_text(encoding="utf-8")
            break
    else:
        return None
    parts = t.split("---", 2)
    front, body = (parts[1], parts[2]) if t.startswith("---") and len(parts) == 3 else ("", t)
    desc = next((ln.split(":", 1)[1] for ln in front.splitlines() if ln.startswith("description:")), "")
    always = len(desc.strip())
    try:
        md = (home / "CLAUDE.md").read_text(encoding="utf-8")
        if "<!-- token-warden:start -->" in md:
            always += len(md.split("<!-- token-warden:start -->", 1)[1].split("<!-- token-warden:end -->", 1)[0])
        elif "token-warden" in md:
            always += len(md)
    except Exception:
        pass
    return always, len(body)


def _src(key, label, basis, method, count=0, tokens=None, usd=None, note="", with_usd=None, without_usd=None):
    """One savings source. with_usd / without_usd: the same work with the skill and on Opus without it
    (without - with = usd)."""
    measured = count > 0 and usd is not None
    r4 = lambda x: round(x, 6) if measured and x is not None else None
    return dict(key=key, label=label, basis=basis if measured else "not measured", method=method,
                count=count, tokens=round(tokens) if measured and tokens is not None else None,
                usd=r4(usd), with_usd=r4(with_usd), without_usd=r4(without_usd), note=note)


def estimate(con, days=7, now=None, cat=None, root=None, sizes=None):
    """Savings for the last `days` days. Returns dict(sources=[...], overhead, net_tokens, net_usd, measured,
    compare, spend, models)."""
    cat = cat if cat is not None else catalogue()
    now = time.time() if now is None else now
    s0 = int(now) - days * 86400
    q = lambda sql, *a: con.execute(sql, a).fetchall()
    base = cat.get(BASE)
    out = dict(days=days, baseline=f"{BASE}/medium", sources=[])
    if not base:
        out.update(measured=False, net_tokens=None, net_usd=None, overhead=None, compare=None, spend=None, models={},
                   error="models.json has no Opus prices")
        return out
    # Only since Token Warden was installed (its first ledger entry): before that nothing was its doing.
    first = [r[0] for r in q("select min(ts) from snap union all select min(ts) from runs "
                             "union all select min(ts) from usage_events") if r[0]]
    since = max(s0, min(first)) if first else s0
    out["since"] = int(since)
    sc = scan((now - since) / 86400, now, root)
    sc["agents"] = [a for a in sc["agents"] if str(a["type"]).lower() in SKILL_AGENTS]
    def later(sess, t):
        """Main-session turns after t, up to the next compaction (which clears the context)."""
        v = sc["sessions"].get(sess) or {}
        end = min((c for c in v.get("compacts", []) if c > t), default=float("inf"))
        return sum(1 for x in v.get("turns", []) if t < x < end)

    # 1. Delegation: each subagent's real tokens at its own model's price vs the same tokens at Opus.
    dele = [a for a in sc["agents"] if alias(a["model"], cat) and alias(a["model"], cat) != BASE]
    per_agent = []
    for a in dele:
        m = cat[alias(a["model"], cat)]
        per_agent.append((alias(a["model"], cat), sum(price(u, m) for _, _, u in a["recs"]),
                          sum(price(u, base) for _, _, u in a["recs"]), sum(tok_of(u) for _, _, u in a["recs"])))
    by = {}
    for al, *_ in per_agent:
        by[al] = by.get(al, 0) + 1
    w = sum(p[1] for p in per_agent); wo = sum(p[2] for p in per_agent)
    out["sources"].append(_src(
        "delegation", "Delegation to cheaper subagents", "measured tokens",
        "each subagent's tokens from its transcript, priced at its model and at Opus (same tokens); "
        "Fable subagents count as a cost", len(dele),
        sum(p[3] for p in per_agent if cat[p[0]]["input"] < base["input"]), wo - w,
        ", ".join(f"{k} x{v}" for k, v in sorted(by.items())), w, wo))

    # 2. Context kept out of the main session: what each subagent accumulated (its context growth minus the
    # answer it returned) would otherwise sit in the main context, written once and re-read every later turn.
    kept_tok = kept_usd = 0.0
    n_kept = 0
    for a in sc["agents"]:
        if len(a["recs"]) < 2:
            continue
        u0, u1 = a["recs"][0][2], a["recs"][-1][2]
        answer = (u1.get("output_tokens") or 0) - ((u1.get("output_tokens_details") or {}).get("thinking_tokens") or 0)
        kept = max(ctx_of(u1) - ctx_of(u0) - answer, 0)
        if not kept:
            continue
        n_kept += 1
        kept_tok += kept
        kept_usd += per_m(kept * (base["cache_write_1h"] + later(a["session"], a["recs"][-1][0]) * base["cache_read"]))
    out["sources"].append(_src(
        "context", "Context kept out of the main session", "measured tokens and turns",
        "per subagent: context growth in its transcript minus the answer it returned, written once to the "
        "Opus cache and re-read on each later main-session turn until the next compaction (turns counted)", n_kept, kept_tok, kept_usd,
        "", 0.0, kept_usd))

    # 3. Cache protection: switches the switch guard blocked, minus those let through afterwards.
    allowed = {}
    for (sess,) in q("select session from usage_events where kind='switch_allowed' and ts>?", s0):
        allowed[sess] = allowed.get(sess, 0) + 1
    c_tok = c_usd = c_with = 0.0
    n_cache = 0
    for sess, to_model, ctx in q("select session, model, description from usage_events "
                                 "where kind='switch_blocked' and ts>?", s0):
        if allowed.get(sess, 0) > 0:  # the user switched anyway: that rebuild was not avoided
            allowed[sess] -= 1
            continue
        try:
            ctx = int(ctx or 0)
        except ValueError:
            continue
        m = cat.get(alias(to_model, cat)) or base
        n_cache += 1
        c_tok += ctx
        c_usd += per_m(ctx * (m["cache_write_1h"] - m["cache_read"]))
        c_with += per_m(ctx * m["cache_read"])
    out["sources"].append(_src(
        "cache", "Cache rebuilds avoided (switch guard)", "measured context size",
        "each blocked switch: context size x (new model's 1-hour cache-write price - cache-read price); "
        "a switch allowed afterwards in the same session cancels one block", n_cache, c_tok, c_usd, "",
        c_with, c_with + c_usd))

    # 4. Dispatcher: actual cost vs the same job at Opus (price ratio of the model that succeeded).
    jobs = {}
    for rid, model, cost, ok in q("select run_id, model, cost_usd, success from runs where source='dispatcher' "
                                  "and ts>? order by ts", s0):
        j = jobs.setdefault(rid, dict(cost=0.0, unknown=False, win=None))
        if cost is None:
            j["unknown"] = True
        else:
            j["cost"] += cost
        if ok and alias(model, cat):
            j["win"] = (alias(model, cat), cost)
    done = [j for j in jobs.values() if j["win"] and j["win"][1] is not None and not j["unknown"]]
    p_usd = sum(j["win"][1] * base["input"] / cat[j["win"][0]]["input"] - j["cost"] for j in done)
    skipped = len(jobs) - len(done)
    out["sources"].append(_src(
        "dispatcher", "Dispatcher runs", "measured cost",
        "Opus cost = cost of the successful attempt x (Opus price / its model's price); failed or escalated "
        "attempts before it count as cost", len(done), None, p_usd,
        f"{skipped} job(s) without a success or a cost not compared" if skipped else "",
        sum(j["cost"] for j in done), sum(j["cost"] for j in done) + p_usd))

    # Escalations from a too-cheap first attempt: that subagent's work was redone, so its Opus-priced
    # credit is taken back (average of the measured subagents on that model).
    lim = rung(BASE, "medium")
    esc = [alias(m, cat) for m, e in q("select model, effort from runs where source like 'session%' and ts>? "
                                       "and outcome in ('escalated','failed')", s0)
           if rung(m, e) is not None and rung(m, e) < lim and alias(m, cat)]
    avg = {}
    for al, _, wo_, tk in per_agent:
        a = avg.setdefault(al, [0, 0.0, 0])
        a[0] += 1; a[1] += wo_; a[2] += tk
    known = [al for al in esc if al in avg]
    e_usd = -sum(avg[al][1] / avg[al][0] for al in known)
    e_tok = -sum(avg[al][2] / avg[al][0] for al in known)
    out["sources"].append(_src(
        "escalations", "Escalations from too-cheap first attempts", "measured outcomes and tokens",
        "each escalated or failed attempt below Opus medium (from the task log) loses the delegation credit "
        "of an average measured subagent on that model, because the work is redone", len(known), e_tok, e_usd,
        f"{len(esc) - len(known)} escalation(s) without subagent data not counted" if len(esc) > len(known) else "",
        -e_usd, 0.0))

    # The skill's own overhead, from its file sizes, the real task.py/Skill calls and the turns after them.
    sz = sizes if sizes is not None else skill_sizes()
    o = dict(sessions=len(sc["sessions"]), tasks=sum(1 for v in sc["sessions"].values() for _, k, _ in v["events"]
                                                     if k == "task"), tokens=None, usd=None,
             method="always-loaded description + routing block every session, SKILL.md body from its first use, "
                    f"each task.py call and its output; characters / {CHARS_PER_TOKEN} = tokens, written once to "
                    "the Opus cache and re-read on every later turn until the next compaction")
    if sz and sc["sessions"]:
        o_tok = o_usd = 0.0
        for sess, v in sc["sessions"].items():
            t0 = min(v["turns"])
            evs = [(t0 - 1, sz[0])]
            first = min((t for t, k, _ in v["events"] if k == "skill"), default=None)
            if first is not None:
                evs.append((first, sz[1]))
            evs += [(t, c) for t, k, c in v["events"] if k in ("task", "task_out")]
            for t, chars in evs:
                tk = chars / CHARS_PER_TOKEN
                o_tok += tk
                o_usd += per_m(tk * (base["cache_write_1h"] + later(sess, t) * base["cache_read"]))
        o.update(tokens=-round(o_tok), usd=-round(o_usd, 6))
    out["overhead"] = o

    have = [s for s in out["sources"] if s["basis"] != "not measured"]
    out["measured"] = bool(have)
    if have:
        out["net_tokens"] = round(sum(s["tokens"] or 0 for s in have) + (o["tokens"] or 0))
        out["net_usd"] = round(sum(s["usd"] or 0 for s in have) + (o["usd"] or 0), 6)
        wi = sum(s["with_usd"] or 0 for s in have) - (o["usd"] or 0)
        out["compare"] = dict(with_usd=round(wi, 6), without_usd=round(wi + out["net_usd"], 6),
                              pct=round(out["net_usd"] / (wi + out["net_usd"]) * 100, 1) if wi + out["net_usd"] > 0 else None)
    else:
        out.update(net_tokens=None, net_usd=None, compare=None)

    # Every model's real usage in the period (main sessions and subagents), and the whole period with vs without.
    models = {}
    full = scan(days, now, root)  # every model and agent over the whole period, not only the skill's
    for kind, items in (("main", full["main"]), ("subagent", [(mm, u) for a in full["agents"] for _, mm, u in a["recs"]])):
        for mm, u in items:
            al = alias(mm, cat)
            if not al:
                continue
            r = models.setdefault(al, dict(main_tokens=0, subagent_tokens=0, usd=0.0, messages=0))
            r[f"{kind}_tokens"] += tok_of(u); r["usd"] += price(u, cat[al]); r["messages"] += 1
    for r in models.values():
        r["usd"] = round(r["usd"], 6)
    out["models"] = models
    disp = q("select coalesce(sum(cost_usd), 0) from runs where source='dispatcher' and ts>?", since)[0][0] or 0
    total = disp + sum(price(u, cat[alias(mm, cat)]) for mm, u in
                       sc["main"] + [(mm, u) for a in scan((now - since) / 86400, now, root)["agents"] for _, mm, u in a["recs"]]
                       if alias(mm, cat))
    out["spend"] = dict(with_usd=round(total, 6), without_usd=round(total + out["net_usd"], 6)) \
        if models and out["measured"] else None
    return out


def model_usage(con, days=7, now=None, cat=None, sv=None):
    """Usage of every model in the period. Rows: dict(model, tasks, quality, spawns, dispatcher_runs,
    dispatcher_usd, main_tokens, subagent_tokens, usd) - tokens and $ from the transcripts (sv['models'])."""
    cat = cat if cat is not None else catalogue()
    now = time.time() if now is None else now
    s0 = int(now) - days * 86400
    rows = {}
    row = lambda m: rows.setdefault(alias(m, cat) or (m or "unknown"), dict(
        tasks=0, qsum=0, qn=0, spawns=0, dispatcher_runs=0, dispatcher_usd=0.0,
        main_tokens=0, subagent_tokens=0, usd=0.0))
    for m, n, qs, qn in con.execute("select model, count(*), sum(quality), count(quality) from runs "
                                    "where source like 'session%' and ts>? group by 1", (s0,)):
        r = row(m); r["tasks"] += n; r["qsum"] += qs or 0; r["qn"] += qn
    for m, n in con.execute("select model, count(*) from usage_events where kind='agent' and ts>? group by 1", (s0,)):
        row(m if alias(m, cat) else "inherit (main)")["spawns"] += n
    for m, n, usd in con.execute("select model, count(*), sum(cost_usd) from runs where source='dispatcher' "
                                 "and ts>? group by 1", (s0,)):
        r = row(m); r["dispatcher_runs"] += n; r["dispatcher_usd"] += usd or 0
    for m, v in ((sv or {}).get("models") or {}).items():
        r = row(m); r["main_tokens"] += v["main_tokens"]; r["subagent_tokens"] += v["subagent_tokens"]; r["usd"] += v["usd"]
    for m in cat:  # every model in the price list, so an unused one shows as such
        row(m)
    out = []
    for m, r in sorted(rows.items(), key=lambda kv: -(kv[1]["main_tokens"] + kv[1]["subagent_tokens"])
                       - kv[1]["tasks"] - kv[1]["spawns"]):
        out.append(dict(model=m, tasks=r["tasks"], quality=round(r["qsum"] / r["qn"], 1) if r["qn"] else None,
                        spawns=r["spawns"], dispatcher_runs=r["dispatcher_runs"],
                        dispatcher_usd=round(r["dispatcher_usd"], 6), main_tokens=r["main_tokens"],
                        subagent_tokens=r["subagent_tokens"], usd=round(r["usd"] + r["dispatcher_usd"], 6),
                        used=bool(r["tasks"] or r["spawns"] or r["dispatcher_runs"] or r["main_tokens"] or r["subagent_tokens"])))
    return out


def fmt_tok(n):
    if n is None:
        return "not measured"
    a = abs(n)
    s = f"{a / 1e6:.1f}M" if a >= 1e6 else f"{a / 1e3:.0f}K" if a >= 1e3 else f"{a:.0f}"
    return ("-" if n < 0 else "") + s


def fmt_usd(x):
    if x is None:
        return "not measured"
    return ("-" if x < 0 else "") + f"${abs(x):.2f}"


def line(sv):
    """One line for status.py."""
    if not sv.get("measured"):
        return f"net savings, last {sv['days']} days: not measured yet"
    return (f"net savings, last {sv['days']} days: ~{fmt_tok(sv['net_tokens'])} tokens / ~{fmt_usd(sv['net_usd'])} "
            f"vs all-Opus (from transcripts and ledger; report.py for the method)")


def compare_line(sv):
    c = sv.get("compare")
    if not c:
        return "with vs without the skill: not measured yet"
    out = (f"with vs without the skill (work it changed): {fmt_usd(c['with_usd'])} with, {fmt_usd(c['without_usd'])} "
           f"on all-Opus" + (f" ({c['pct']:.0f}% less)" if c.get("pct") is not None else ""))
    if sv.get("spend"):
        out += (f"; everything since install {fmt_usd(sv['spend']['with_usd'])} with, "
                f"{fmt_usd(sv['spend']['without_usd'])} without")
    return out


def text(sv):
    out = [line(sv), "  " + compare_line(sv)]
    for s in sv["sources"]:
        out.append(f"  {s['label']}: " + ("not measured" if s["basis"] == "not measured" else
                   f"{fmt_tok(s['tokens']) if s['tokens'] is not None else '-'} tokens, {fmt_usd(s['usd'])} "
                   f"(n={s['count']}, {s['basis']})" + (f" [{s['note']}]" if s["note"] else "")))
    o = sv.get("overhead") or {}
    out.append("  Skill overhead: " + (f"{fmt_tok(o['tokens'])} tokens, {fmt_usd(o['usd'])} "
                                       f"({o['sessions']} sessions, {o['tasks']} task.py calls)"
                                       if o.get("tokens") is not None else "not measured"))
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    con = db()
    sv = estimate(con, a.days)
    con.close()
    print(json.dumps(sv, indent=1) if a.json else text(sv))


if __name__ == "__main__":
    main()
