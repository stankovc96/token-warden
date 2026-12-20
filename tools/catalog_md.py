"""Writes catalog/CATALOG.md (a readable table) from catalog/skills.json.

  python tools/catalog_md.py
"""
import json, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
cat = json.loads((ROOT / "catalog" / "skills.json").read_text(encoding="utf-8"))
out = ["# Skills catalogue", "",
       f"50 skills for design, coding and general work, verified on GitHub on {cat['generated']}. "
       "Ask for a match with `/token-warden recommend <what you need>` or `python ~/.claude/governor/recommend.py \"<need>\"`.", "",
       "**Context cost:** every installed skill's description loads into every session (bodies load only when used). "
       "low ≈ 1–3 skills, medium ≈ 4–20, high > 20. Prefer installing single skills from big bundles.", "",
       "**Before installing:** skills run with your permissions. Read a skill's SKILL.md and scripts first, and check its licence.", ""]
for c, label in cat["categories"].items():
    rows = sorted((e for e in cat["skills"] if e["category"] == c), key=lambda e: -e["stars"])
    if not rows:
        continue
    out += [f"## {c.capitalize()} — {label}", "", "| Skill | What it does | Stars | Context | Install |", "|---|---|---|---|---|"]
    for e in rows:
        inst = "<br>".join(f"`{x}`" for x in e["install"][:2])
        out.append(f"| [{e['name']}]({e['repo']}) | {e['summary']}{(' *' + e['note'] + '*') if e['note'] else ''} | "
                   f"{e['stars']:,} | {e['context_cost']} | {inst} |")
    out.append("")
(ROOT / "catalog" / "CATALOG.md").write_text("\n".join(out), encoding="utf-8")
print("wrote catalog/CATALOG.md")
