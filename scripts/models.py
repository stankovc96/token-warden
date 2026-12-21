#!/usr/bin/env python3
"""Model catalogue: prices, price history and new-model detection.

  models.py list                         catalogue with prices and history
  models.py check                        model ids seen in your sessions that the catalogue doesn't know
  models.py check --fetch                also read Anthropic's public pricing page (one GET, nothing sent):
                                         new model names, and prices that no longer match
  models.py set <alias> --input X --output Y [--cache-read Z] [--cache-write-5m A] [--cache-write-1h B]
               [--name "Claude Opus 6"] [--id-prefix claude-opus-6] [--note "..."]
                                         record a confirmed change (old prices move to history) or add a model
  models.py ack <name> ...               mark model names as known (e.g. after reviewing a new release)

The check result is saved to ~/.claude/governor/models_check.json and shown in the report.
"""
import argparse, datetime, html, json, pathlib, re, sys, time, urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from ledger import HOME, db, write_json  # noqa: E402

CATALOGUE = pathlib.Path(__file__).with_name("models.json")
CHECK = HOME / "models_check.json"
PRICE_KEYS = ["input", "output", "cache_write_5m", "cache_write_1h", "cache_read"]  # order on the pricing page
NAME_RE = re.compile(r"Claude [A-Z][a-z]+ \d+(?:\.\d+)?")


def load():
    return json.loads(CATALOGUE.read_text(encoding="utf-8"))


def save(cat):
    write_json(CATALOGUE, cat)


def page_text(url):
    req = urllib.request.Request(url, headers={"User-Agent": "token-warden-model-check"})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read().decode("utf-8", errors="ignore")
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw)))


def page_prices(text, name):
    """First occurrence of `name` that is followed by prices: the 5 dollar amounts before the next model name."""
    for m in re.finditer(re.escape(name) + r"\b", text):
        tail = text[m.end(): m.end() + 600]
        nxt = NAME_RE.search(tail)
        seg = tail[: nxt.start()] if nxt else tail
        nums = [float(x) for x in re.findall(r"\$(\d+(?:\.\d+)?) / MTok", seg)]
        if len(nums) >= 5:
            return dict(zip(PRICE_KEYS, nums[:5]))
    return None


def cmd_list(a):
    cat = load()
    base = cat["models"].get("haiku", {}).get("input") or 1
    print(f"verified {cat['verified']} · {cat['unit']}")
    print(f"{'alias':<8}{'model':<20}{'input':>7}{'output':>8}{'cache rd':>9}{'vs haiku':>9}  used for")
    for k, m in cat["models"].items():
        print(f"{k:<8}{m['name']:<20}{m['input']:>7g}{m['output']:>8g}{m['cache_read']:>9g}"
              f"{m['input'] / base:>8.0f}x  {m.get('used_for', '')}")
        for h in m.get("history", []):
            print(f"{'':<8}  until {h['until']}: {h['name']} input {h['input']:g} output {h['output']:g}")


def cmd_check(a):
    cat = load()
    res = dict(ts=int(time.time()), unknown_ids=[], new_names=[], price_changes=[], fetched=False, error=None)
    # earlier versions of an alias stay known: old sessions keep their model id
    prefixes = [v["id_prefix"] for m in cat["models"].values() for v in (m, *m.get("history", [])) if v.get("id_prefix")]
    try:
        con = db()
        for (mid,) in con.execute("select distinct model from snap where model is not null"):
            if not any(str(mid).startswith(p) for p in prefixes):
                res["unknown_ids"].append(mid)
        con.close()
    except Exception as e:
        res["error"] = f"ledger: {e}"
    if a.fetch:
        try:
            text = page_text(cat["source"])
            res["fetched"] = True
            known = set(cat.get("known_names", [])) | {m["name"] for m in cat["models"].values()}
            res["new_names"] = sorted(set(NAME_RE.findall(text)) - known)
            for k, m in cat["models"].items():
                p = page_prices(text, m["name"])
                if p is None:
                    res["price_changes"].append(dict(alias=k, name=m["name"], issue="no prices found on the page"))
                    continue
                diff = {key: [m.get(key), p[key]] for key in PRICE_KEYS if m.get(key) is not None and abs(m[key] - p[key]) > 1e-9}
                if diff:
                    res["price_changes"].append(dict(alias=k, name=m["name"], diff=diff))
        except Exception as e:
            res["error"] = f"fetch: {e}"
    CHECK.parent.mkdir(parents=True, exist_ok=True)
    write_json(CHECK, res)
    if a.log:
        sys.stdout = open(a.log, "a", encoding="utf-8")
        print(f"=== {datetime.datetime.now():%Y-%m-%d %H:%M} models check")
    for i in res["unknown_ids"]:
        print(f"unknown model id in your sessions: {i}")
    for n in res["new_names"]:
        print(f"new model on the pricing page: {n}")
    for c in res["price_changes"]:
        print(f"price check {c['alias']} ({c['name']}): " + (c.get("issue") or
              ", ".join(f"{k} {old:g} -> {new:g}" for k, (old, new) in c["diff"].items())))
    if res["error"]:
        print(f"error: {res['error']}")
    if not (res["unknown_ids"] or res["new_names"] or res["price_changes"] or res["error"]):
        print("models: catalogue matches" + (" the pricing page" if res["fetched"] else " your sessions"))


def cmd_set(a):
    cat = load()
    today = datetime.date.today().isoformat()
    m = cat["models"].get(a.alias)
    if m is None:
        if not (a.name and a.id_prefix and a.input is not None and a.output is not None):
            sys.exit("new alias: give --name, --id-prefix, --input and --output")
        m = cat["models"][a.alias] = dict(name=a.name, id_prefix=a.id_prefix, history=[])
    else:
        m.setdefault("history", []).append(dict(until=today, **{k: m[k] for k in ["name", "id_prefix", *PRICE_KEYS] if k in m}))
    for key in PRICE_KEYS:
        v = getattr(a, key)
        if v is not None:
            m[key] = v
    for key in ("name", "id_prefix", "note"):
        if getattr(a, key):
            m[key] = getattr(a, key)
    cat["known_names"] = sorted(set(cat.get("known_names", [])) | {m["name"]})
    cat["verified"] = today
    save(cat)
    print(f"{a.alias}: {m['name']} input {m.get('input')} output {m.get('output')} (verified {today})")


def cmd_ack(a):
    cat = load()
    cat["known_names"] = sorted(set(cat.get("known_names", [])) | set(a.names))
    save(cat)
    print("known: " + ", ".join(a.names))


ap = argparse.ArgumentParser()
sub = ap.add_subparsers(dest="cmd", required=True)
sub.add_parser("list").set_defaults(f=cmd_list)
p = sub.add_parser("check"); p.set_defaults(f=cmd_check)
p.add_argument("--fetch", action="store_true"); p.add_argument("--log")
p = sub.add_parser("set"); p.set_defaults(f=cmd_set)
p.add_argument("alias")
for key in PRICE_KEYS:
    p.add_argument("--" + key.replace("_", "-"), dest=key, type=float)
p.add_argument("--name"); p.add_argument("--id-prefix", dest="id_prefix"); p.add_argument("--note")
p = sub.add_parser("ack"); p.set_defaults(f=cmd_ack); p.add_argument("names", nargs="+")
a = ap.parse_args()
a.f(a)
