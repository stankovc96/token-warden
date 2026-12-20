"""Refresh tools/repo_meta.json from the GitHub API (needs the gh CLI, logged in).

  python tools/fetch_meta.py && python tools/build_catalog.py catalog/skills.json
"""
import base64, json, pathlib, subprocess

HERE = pathlib.Path(__file__).resolve().parent
META = HERE / "repo_meta.json"


def api(path):
    p = subprocess.run(["gh", "api", path], capture_output=True, text=True, encoding="utf-8")
    return json.loads(p.stdout) if p.returncode == 0 else None


out = {}
for repo in json.loads(META.read_text(encoding="utf-8")):
    meta = api(f"repos/{repo}")
    if not meta:
        print("missing:", repo); continue
    tree = api(f"repos/{repo}/git/trees/{meta['default_branch']}?recursive=1") or {"tree": []}
    mk = api(f"repos/{repo}/contents/.claude-plugin/marketplace.json")
    mp = None
    if mk:
        try:
            j = json.loads(base64.b64decode(mk["content"]))
            mp = {"name": j.get("name"), "plugins": [p.get("name") for p in j.get("plugins", [])]}
        except Exception:
            pass
    out[repo] = dict(stars=meta["stargazers_count"], pushed=meta["pushed_at"][:10],
                     license=(meta.get("license") or {}).get("spdx_id"), branch=meta["default_branch"],
                     archived=meta.get("archived", False),
                     skills=[t["path"] for t in tree["tree"] if t["path"].endswith("SKILL.md")], marketplace=mp)
    print(f"{repo}: {out[repo]['stars']} stars, {len(out[repo]['skills'])} skills")
META.write_text(json.dumps(out, indent=1), encoding="utf-8")
