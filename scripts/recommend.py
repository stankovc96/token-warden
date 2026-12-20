#!/usr/bin/env python3
"""Skill recommendations from the bundled catalogue of 50 verified skills.

  recommend.py "build a landing page for my app"     top matches for a need (default 5)
  recommend.py "debug flaky tests" --top 3 --json   compact JSON (cheap for Claude to read)
  recommend.py --list [--category design]            whole catalogue
  recommend.py --refresh                             update stars / last push from the GitHub API (network)

Matches are by keywords; Claude then judges which ones really fit. Nothing is installed automatically.
Each installed skill's description loads into every session, so smaller installs are ranked slightly higher.
"""
import argparse, json, math, pathlib, re, sys, urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from ledger import HOME, write_json  # noqa: E402
from config import get  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
CANDIDATES = [HERE / "skills_catalog.json", HERE.parent / "catalog" / "skills.json"]
SKILLS_DIR = pathlib.Path.home() / ".claude" / "skills"
COST_PENALTY = {"low": 0, "medium": 0.5, "high": 1.5}


def catalog_path():
    for p in CANDIDATES:
        if p.exists():
            return p
    sys.exit("skills catalogue not found")


def load():
    return json.loads(catalog_path().read_text(encoding="utf-8"))


STOP = set("a an and the for to of in on with my your our is are be it this that from into by as or at "
           "i we you want need make get use using do help how can".split())


def stem(w):
    for suf in ("ing", "ed", "es", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def words(text):
    return {stem(w) for w in re.findall(r"[a-z0-9.+#-]+", text.lower()) if w not in STOP}


def installed_names():
    if not SKILLS_DIR.exists():
        return set()
    return {p.name.lower() for p in SKILLS_DIR.iterdir() if p.is_dir()}


def score(entry, need):
    need_l, need_w = need.lower(), words(need)
    s = 0.0
    for kw in entry["use_when"]:
        if " " in kw:
            s += 3 if kw in need_l else 0
        elif stem(kw) in need_w:
            s += 3
    s += 1.0 * len(need_w & words(entry["summary"])) / 2
    s += 2 if entry["category"] in need_w else 0
    if s <= 0:
        return 0
    return s + math.log10(max(entry["stars"], 10)) / 4 - COST_PENALTY.get(entry["context_cost"], 0)


def is_installed(e, have):
    names = {e["id"].lower(), e["repo"].rsplit("/", 1)[1].lower(), *e.get("skill_dirs", [])}
    if e.get("single_skill_install"):
        names = {e["id"].lower()}
    return bool(names & have)


def line(e, have):
    flag = " [installed]" if is_installed(e, have) else ""
    return (f"{e['name']}{flag} — {e['summary']}\n"
            f"    {e['category']} · {e['stars']:,}★ · updated {e['last_push']} · context {e['context_cost']} "
            f"(~{e['est_tokens_per_session']} tok/session) · {e['repo']}\n"
            + "".join(f"    $ {c}\n" for c in e["install"])
            + (f"    note: {e['note']}\n" if e["note"] else ""))


def refresh():
    if not get("catalog_refresh"):
        print("catalog_refresh is off (config.py set catalog_refresh on)"); return
    cat, p = load(), catalog_path()
    seen = {}
    for e in cat["skills"]:
        repo = e["repo"].split("github.com/")[1]
        if repo not in seen:
            req = urllib.request.Request(f"https://api.github.com/repos/{repo}",
                                         headers={"User-Agent": "token-warden-catalog", "Accept": "application/vnd.github+json"})
            try:
                with urllib.request.urlopen(req, timeout=20) as r:
                    seen[repo] = json.load(r)
            except Exception as ex:
                seen[repo] = {"error": str(ex)}
        m = seen[repo]
        if "error" in m:
            e["note"] = (e["note"] + " " if e["note"] else "") + "(refresh failed)"
            continue
        e["stars"], e["last_push"] = m.get("stargazers_count", e["stars"]), (m.get("pushed_at") or "")[:10] or e["last_push"]
        if m.get("archived"):
            e["note"] = "ARCHIVED upstream. " + e["note"]
    write_json(p, cat)
    print(f"refreshed {len(seen)} repositories")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("need", nargs="?")
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--category")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if a.refresh:
        return refresh()
    cat, have = load(), installed_names()
    items = [e for e in cat["skills"] if not a.category or e["category"] == a.category]
    if a.list or not a.need:
        for c in sorted({e["category"] for e in items}):
            print(f"## {c} — {cat['categories'].get(c, '')}")
            for e in sorted((x for x in items if x["category"] == c), key=lambda x: -x["stars"]):
                print(line(e, have))
        return
    ranked = sorted(((score(e, a.need), e) for e in items), key=lambda t: -t[0])
    best = ranked[0][0] if ranked else 0
    ranked = [(s, e) for s, e in ranked if s > 0 and s >= 0.4 * best][: a.top]  # drop weak tail matches
    if a.json:
        print(json.dumps([dict(id=e["id"], name=e["name"], summary=e["summary"], repo=e["repo"], stars=e["stars"],
                               context_cost=e["context_cost"], install=e["install"], note=e["note"],
                               installed=is_installed(e, have), score=round(s, 1)) for s, e in ranked],
                         ensure_ascii=False))
        return
    if not ranked:
        print("No catalogue skill matches; try other words or --list.")
    for s, e in ranked:
        print(line(e, have))
    print(cat["token_note"])


if __name__ == "__main__":
    main()
