#!/usr/bin/env python3
"""Startup overhead: what installed skills and plugins add to every session, and which of them were used.
Calculated on this machine, 0 tokens. It only recommends; it never disables or uninstalls anything.

  overhead.py             by plugin / skill group, plus the unused ones that cost the most
  overhead.py --all       every skill on its own line
  overhead.py --days N    usage period (default 30)
  overhead.py --json      everything as JSON

Where the numbers come from:
  - Skill descriptions: the skill list Claude Code put into your latest session, read from its transcript
    (exact text; characters / 3 = tokens is an estimate). Without one: the SKILL.md files on disk.
  - Use: Skill calls, slash commands and plugin MCP calls in your transcripts, and the ledger's
    usage_events. Both have a start date, so "no use recorded" is not "never used".
  - System parts and MCP servers: the desktop app's get_usage categories, saved by usage_import.py.
    Without them: not measured.
Skill and plugin names are printed, not stored."""
import argparse, json, pathlib, re, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from ledger import HOME, db, write_json  # noqa: E402
import savings  # noqa: E402

CLAUDE = pathlib.Path.home() / ".claude"
CATEGORIES = HOME / "startup_categories.json"
CHARS_PER_TOKEN = savings.CHARS_PER_TOKEN
SHORTENED = "This list is shortened to save room"
COMMAND = re.compile(r"<command-name>/([\w:.-]+)</command-name>")
STAMP = re.compile(rb'"timestamp":\s*"([^"]+)"')
PLUGIN_TOOL = re.compile(r"^mcp__plugin_([\w-]+?)_[\w-]+?__")
# get_usage category -> (can the user remove it?, note). Anything else (messages, unknown labels) is not stored.
PARTS = {
    "System prompt": (False, "built in"),
    "System tools": (False, "built in"),
    "Skills": (True, "the list below; built-in skills stay"),
    "MCP tools": (None, "your connectors and plugin servers can go; the app's own servers can't (split not measured)"),
    "MCP server instructions": (None, "same as MCP tools"),
    "Memory files": (True, "your CLAUDE.md and memory files"),
    "Custom agents": (True, "your agent files"),
}
KINDS = {"plugin": "plugin", "folder": "skill folder", "account": "Claude account skill", "mcp": "served by an MCP server",
         "builtin": "built in or project skill"}


def tok(chars):
    return round(chars / CHARS_PER_TOKEN)


def store_categories(ctx):
    """Keep the startup parts of a get_usage context block: known labels and token counts only."""
    got = {c["name"]: int(c["tokens"]) for c in (ctx or {}).get("categories") or []
           if isinstance(c, dict) and c.get("name") in PARTS and isinstance(c.get("tokens"), (int, float))}
    if got:
        write_json(CATEGORIES, dict(ts=int(time.time()), tokens=got))


def categories():
    try:
        d = json.loads(CATEGORIES.read_text(encoding="utf-8"))
        return dict(ts=int(d["ts"]), tokens={k: int(v) for k, v in d["tokens"].items() if k in PARTS})
    except Exception:
        return None


def split_listing(content, names):
    """{name: characters} from the text of a skill list; names give the order (descriptions can span lines)."""
    at, out = [], {}
    pos = 0
    for n in names:
        m = re.compile(r"(?:^|\n)- " + re.escape(n) + r"(?= \(|:|\n|$)").search(content, max(pos - 1, 0))
        if m:
            at.append((n, m.start()))
            pos = m.end()
    end = content.find(SHORTENED)
    end = len(content) if end < 0 else end
    for i, (n, start) in enumerate(at):
        out[n] = len(content[start:at[i + 1][1] if i + 1 < len(at) else end].strip())
    return out


def latest_listing(root):
    """dict(ts, chars={name: n}, mcp=set(names), total, shortened) from the newest session that has one."""
    files = []
    for f in root.glob("*/*.jsonl"):
        try:
            files.append((f.stat().st_mtime, f))
        except OSError:
            continue
    for _, f in sorted(files, key=lambda x: x[0], reverse=True):
        full, extra = None, []
        try:
            with open(f, "rb") as fh:
                for raw in fh:
                    if b'"skill_listing"' not in raw:
                        continue
                    try:
                        j = json.loads(raw)
                    except ValueError:
                        continue
                    a = j.get("attachment") if isinstance(j, dict) else None
                    if not isinstance(a, dict) or a.get("type") != "skill_listing" or not isinstance(a.get("content"), str):
                        continue
                    if a.get("isInitial"):
                        full, extra = (j, a), []
                    else:
                        extra.append(a)
        except OSError:
            continue
        if not full:
            continue
        j, a = full
        out = dict(ts=savings._ts(j.get("timestamp")), chars=split_listing(a["content"], a.get("names") or []), mcp=set(),
                   total=len(a["content"]), shortened=SHORTENED in a["content"])
        for x in extra:
            more = split_listing(x["content"], x.get("names") or [])
            out["total"] += sum(v for k, v in more.items() if k not in out["chars"])
            out["chars"].update({k: v for k, v in more.items() if k not in out["chars"]})
            if x.get("markedAsMcpSkillListing"):
                out["mcp"].update(more)
        if out["chars"]:
            return out
    return None


def frontmatter(path):
    """(name, description) of a SKILL.md or command file; handles folded descriptions."""
    try:
        t = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None, ""
    if not t.startswith("---"):
        return None, ""
    head = t.split("\n---", 1)[0]
    name = re.search(r"^name:\s*[\"']?(.+?)[\"']?\s*$", head, re.M)
    desc = re.search(r"^description:\s*(.*(?:\n[ \t]+.*)*)", head, re.M)
    return (name.group(1) if name else None), " ".join(desc.group(1).split()).lstrip("|>- ") if desc else ""


def installed():
    """{skill name: (kind, full description length)} and {plugin: has MCP servers} from the files on disk."""
    skills, plugins = {}, {}
    base = CLAUDE / "skills"
    for f in base.glob("*/SKILL.md"):
        skills[f.parent.name] = ("folder", len(frontmatter(f)[1]))
    for f in (base / "synced").glob("**/SKILL.md"):
        skills["anthropic-skills:" + f.parent.name] = ("account", len(frontmatter(f)[1]))
    for f in (CLAUDE / "commands").glob("**/*.md"):
        skills.setdefault(f.stem, ("folder", len(frontmatter(f)[1])))
    for man in (CLAUDE / "plugins").glob("**/.claude-plugin/plugin.json"):
        try:
            d = json.loads(man.read_text(encoding="utf-8"))
            name, root = str(d["name"]), man.parent.parent
        except Exception:
            continue
        plugins[name] = plugins.get(name, False) or bool(d.get("mcpServers")) or any(
            (root / x).exists() for x in (".mcp.json", "mcp.json"))
        for f in [*root.glob("skills/*/SKILL.md"), *root.glob("commands/*.md")]:
            key = f.parent.name if f.name == "SKILL.md" else f.stem
            skills[f"{name}:{key}"] = ("plugin", len(frontmatter(f)[1]))
    return skills, plugins


def uses(con, days, root, now):
    """({name: times}, {plugin: MCP calls}, transcripts since, ledger since). Per name the larger of the two
    sources, because the ledger and the transcripts see the same calls."""
    s0 = now - days * 86400
    led = dict(con.execute("select name, count(*) from usage_events where kind='skill' and ts>? group by 1", (s0,)).fetchall())
    first = con.execute("select min(ts) from usage_events").fetchone()[0]
    seen, mcp, oldest, ids = {}, {}, None, set()
    for f in root.rglob("*.jsonl"):
        try:
            if f.stat().st_mtime < s0:
                continue
            with open(f, "rb") as fh:
                begun = False
                for raw in fh:
                    call = b'"tool_use"' in raw and (b'"Skill"' in raw or b'"mcp__plugin_' in raw)
                    call = call or b"<command-name>/" in raw
                    if not begun:  # the first entry inside the period dates this transcript
                        hit = STAMP.search(raw)
                        ts = savings._ts(hit.group(1).decode()) if hit else None
                        if ts and ts >= s0:
                            begun, oldest = True, min(oldest or ts, ts)
                    if not call or not begun:
                        continue
                    try:
                        j = json.loads(raw)
                    except ValueError:
                        continue
                    ts = savings._ts(j.get("timestamp")) if isinstance(j, dict) else None
                    m = j.get("message")
                    if ts is None or ts < s0 or not isinstance(m, dict):
                        continue
                    c = m.get("content")
                    if j.get("type") == "user":
                        text = c if isinstance(c, str) else " ".join(
                            b.get("text") or "" for b in c or [] if isinstance(b, dict) and b.get("type") == "text")
                        hit = COMMAND.search(text[:2000])
                        if hit and j.get("uuid") not in ids:
                            ids.add(j.get("uuid"))
                            seen[hit.group(1)] = seen.get(hit.group(1), 0) + 1
                        continue
                    for b in c if isinstance(c, list) else []:
                        if not isinstance(b, dict) or b.get("type") != "tool_use" or b.get("id") in ids:
                            continue
                        ids.add(b.get("id"))
                        if b.get("name") == "Skill":
                            n = str((b.get("input") or {}).get("skill") or "").lstrip("/")
                            seen[n] = seen.get(n, 0) + 1
                        else:
                            hit = PLUGIN_TOOL.match(str(b.get("name")))
                            if hit:
                                mcp[hit.group(1)] = mcp.get(hit.group(1), 0) + 1
        except OSError:
            continue
    return {k: max(led.get(k, 0), seen.get(k, 0)) for k in {*led, *seen} if k}, mcp, oldest, first


def collect(con=None, days=30, now=None, root=None):
    now = time.time() if now is None else now
    root = savings.PROJECTS if root is None else root
    own = con is None
    con = con or db()
    try:
        used, mcp, t_since, l_since = uses(con, days, root, now)
    finally:
        if own:
            con.close()
    files, plugins = installed()
    lst = latest_listing(root)
    chars = lst["chars"] if lst else {n: len(n) + 4 + c for n, (_, c) in files.items()}
    skills = []
    for n, c in chars.items():
        prefix = n.split(":", 1)[0] if ":" in n else None
        kind = ("mcp" if lst and n in lst["mcp"] else files[n][0] if n in files else "account" if prefix == "anthropic-skills"
                else "plugin" if prefix else "builtin")
        full = len(n) + 4 + files[n][1] if n in files else c
        skills.append(dict(name=n, group=prefix or n, kind=kind, tokens=tok(c), full_tokens=tok(max(full, c)), uses=used.get(n, 0)))
    groups = {}
    for s in skills:
        # account skills are switched on and off one by one, so each is its own group
        g = s["name"] if s["kind"] in ("account", "builtin", "folder") else s["group"]
        r = groups.setdefault((s["kind"], g), dict(name=g, kind=s["kind"], skills=0, tokens=0, uses=0, mcp=False))
        r["skills"] += 1; r["tokens"] += s["tokens"]; r["uses"] += s["uses"]
    for (kind, g), r in groups.items():
        if kind == "plugin":
            r["mcp"] = plugins.get(g, False)
            r["uses"] += mcp.get(g, 0)
    rows = sorted(groups.values(), key=lambda r: (-r["tokens"], r["name"]))
    cat = savings.catalogue().get("opus") or {}
    total = tok(lst["total"]) if lst else sum(s["tokens"] for s in skills)
    starts = [t for t in (t_since, l_since) if t]
    return dict(days=days, source="listing" if lst else "files" if skills else "none", listing_ts=lst and lst["ts"],
                shortened=bool(lst and lst["shortened"]), total_tokens=total,
                full_tokens=sum(s["full_tokens"] for s in skills),
                usd_per_request=round(total * cat["cache_read"] / 1e6, 5) if cat else None,
                since=int(max(min(starts), now - days * 86400)) if starts else None,
                transcripts_since=t_since and int(t_since), ledger_since=l_since and int(l_since),
                groups=rows, skills=sorted(skills, key=lambda s: (-s["tokens"], s["name"])),
                unused=[r for r in rows if not r["uses"] and r["kind"] in ("plugin", "folder", "account")],
                categories=categories())


def day(ts):
    return time.strftime("%Y-%m-%d", time.localtime(ts)) if ts else "no data"


def period(o):
    return (f"last {o['days']} days; transcripts since {day(o['transcripts_since'])}, ledger since {day(o['ledger_since'])}. "
            "No use recorded is not the same as never used.")


def notes(o):
    out = []
    if o["source"] == "listing":
        out.append(f"Sizes: the skill list loaded on {day(o['listing_ts'])}, characters / {CHARS_PER_TOKEN} (estimate).")
    elif o["source"] == "files":
        out.append("Sizes: SKILL.md descriptions on disk, characters / 3 (estimate, upper bound: Claude Code may shorten them).")
    if o["shortened"]:
        out.append(f"Claude Code already shortens this list to fit a limit: in full it would be at least ~{o['full_tokens']:,} "
                   "tokens. Removing a few skills therefore mostly gives the others fuller descriptions; the total falls "
                   "once the rest fits.")
    out.append("Make plugin, skill and MCP changes before starting a new session: changing MCP servers in a running one "
               "rebuilds its prompt cache. Nothing is ever disabled for you.")
    return out


def part_rows(o):
    """[(part, tokens or None, removable text)]"""
    c = o["categories"]
    if not c:
        return [("MCP servers, system prompt and tools", None, "not measured (desktop app: pipe get_usage into usage_import.py)")]
    return [(k, v, {True: "removable: ", False: "not removable: ", None: "partly removable: "}[PARTS[k][0]] + PARTS[k][1])
            for k, v in sorted(c["tokens"].items(), key=lambda x: -x[1])]


def text(o, top=5, every=False):
    if o["source"] == "none":
        return "Startup overhead: no skills found and no session transcript with a skill list yet.\n" + "\n".join(
            f"  {k}: {v if v is not None else r}" for k, v, r in part_rows(o))
    usd = f", about ${o['usd_per_request']:.4f} list price per request from cache on Opus" if o["usd_per_request"] else ""
    out = [f"Startup overhead: {len(o['skills'])} skills add ~{o['total_tokens']:,} tokens to every session (estimate){usd}",
           "use: " + period(o)]
    if every:
        out += [f"  {s['name']:<58}{s['tokens']:>6} tok  {('used x' + str(s['uses'])) if s['uses'] else 'no use recorded':<17}{KINDS[s['kind']]}"
                for s in o["skills"]]
    else:
        used = [r for r in o["groups"] if r["uses"]]
        out.append("used: " + (", ".join(f"{r['name']} ~{r['tokens']} tok x{r['uses']}" for r in used) or "none recorded"))
        out.append(f"no use recorded, most expensive first ({len(o['unused'])} plugins and skills, "
                   f"~{sum(r['tokens'] for r in o['unused']):,} tok):")
        out += [f"  {r['name']:<32}~{r['tokens']:>5} tok  {r['skills']} skill{'s' if r['skills'] > 1 else ''}, {KINDS[r['kind']]}"
                + (", also brings MCP servers (extra, not in this figure)" if r["mcp"] else "") for r in o["unused"][:top]]
        b = [r for r in o["groups"] if r["kind"] == "builtin"]
        if b:
            out.append(f"built in or project skills, not removable here: {len(b)}, ~{sum(r['tokens'] for r in b):,} tok")
    c = o["categories"]
    out.append("other startup parts" + (f" (measured by the desktop app on {day(c['ts'])})" if c else "") + ":")
    out += [f"  {k}: " + (f"{v:,} tok, {r}" if v is not None else r) for k, v, r in part_rows(o)]
    return "\n".join(out + notes(o))


def main():
    ap = argparse.ArgumentParser(description="What skills and plugins add to every session, and which were used.")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    o = collect(days=a.days)
    print(json.dumps(o, indent=1, ensure_ascii=False) if a.json else text(o, a.top, a.all))


if __name__ == "__main__":
    main()
