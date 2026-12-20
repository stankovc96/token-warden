"""Builds catalog/skills.json from verified GitHub metadata (tools/repo_meta.json).

  python tools/build_catalog.py catalog/skills.json
"""
import json, sys, pathlib

meta = json.load(open(pathlib.Path(__file__).with_name("repo_meta.json"), encoding="utf-8"))
OUT = pathlib.Path(sys.argv[1])

# id, repo, category, name, summary, use_when keywords, plugin (or None), single-skill path (or None), note
E = [
 # ---------- design ----------
 ("frontend-design", "anthropics/skills", "design", "Frontend Design (Anthropic)",
  "Distinctive, production-grade web UI instead of generic AI-looking pages.",
  ["ui", "frontend", "landing page", "web design", "css", "react", "dashboard", "component"], "example-skills", "skills/frontend-design", ""),
 ("canvas-design", "anthropics/skills", "design", "Canvas Design (Anthropic)",
  "Posters, art and static visuals as PNG/PDF from a design philosophy.",
  ["poster", "visual", "graphic", "art", "png", "pdf design", "banner"], "example-skills", "skills/canvas-design", ""),
 ("theme-factory", "anthropics/skills", "design", "Theme Factory (Anthropic)",
  "Apply consistent colour and font themes to slides, docs and pages.",
  ["theme", "colors", "fonts", "styling", "branding", "slides"], "example-skills", "skills/theme-factory", ""),
 ("web-artifacts-builder", "anthropics/skills", "design", "Web Artifacts Builder (Anthropic)",
  "Multi-component HTML/React artifacts with Tailwind and shadcn/ui.",
  ["artifact", "react", "tailwind", "shadcn", "interactive page", "html"], "example-skills", "skills/web-artifacts-builder", ""),
 ("algorithmic-art", "anthropics/skills", "design", "Algorithmic Art (Anthropic)",
  "Generative art with p5.js and seeded randomness.",
  ["generative art", "p5.js", "creative coding", "visual effects"], "example-skills", "skills/algorithmic-art", ""),
 ("ui-ux-pro-max", "nextlevelbuilder/ui-ux-pro-max-skill", "design", "UI/UX Pro Max",
  "Design intelligence: styles, palettes, font pairings and UX rules across web and mobile stacks.",
  ["ui", "ux", "design system", "mobile ui", "palette", "typography", "flutter", "react native"], "ui-ux-pro-max", None, ""),
 ("unslop", "heydamir/unslop", "design", "Unslop",
  "Turns vibe-coded, AI-looking UI into a deliberately designed interface.",
  ["ui", "polish", "redesign", "ai-looking", "vibecoded", "frontend"], "unslop", None, "Licence CC-BY-4.0."),
 ("superdesign", "superdesigndev/superdesign-skill", "design", "Superdesign",
  "Builds a design system from your codebase and iterates UI drafts.",
  ["design system", "ui drafts", "mockup", "prototype", "frontend"], "superdesign", None, ""),
 ("genjutsu", "AThevon/genjutsu", "design", "Genjutsu",
  "Design skills for motion, visual identity and creative coding on web and mobile.",
  ["motion", "animation", "visual identity", "creative coding", "mobile"], "genjutsu", None, "21 skills in one plugin."),
 ("motion-skills", "iart-ai/motion-skills", "design", "Motion Skills",
  "Motion graphics, animation and short-form video made with code.",
  ["motion graphics", "video", "animation", "tiktok", "youtube"], "motion-skills", None, "Several plugins; install only the pack you need."),
 ("dashmotion", "csthink/dashmotion", "design", "Dashmotion",
  "Animated technical diagrams from plain English or Mermaid as one HTML file.",
  ["diagram", "mermaid", "architecture diagram", "animation", "documentation"], None, None, ""),
 # ---------- coding workflow ----------
 ("superpowers", "obra/superpowers", "coding", "Superpowers",
  "Development methodology: brainstorming, plans, TDD, systematic debugging, code review, verification.",
  ["tdd", "debugging", "planning", "code review", "workflow", "refactor", "feature", "bug"], "superpowers", None,
  "Also in the official marketplace: /plugin install superpowers@claude-plugins-official"),
 ("graphify", "Graphify-Labs/graphify", "coding", "graphify",
  "Turns a codebase and its docs into a queryable knowledge graph; answers with a token budget.",
  ["codebase", "architecture", "large repo", "where is", "dependencies", "knowledge graph", "onboarding"], "graphify", None,
  "Building a graph costs tokens once; queries are cheap. Token Warden uses it when present."),
 ("vercel-agent-skills", "vercel-labs/agent-skills", "coding", "Vercel Agent Skills",
  "Vercel's official React/Next.js skills: composition patterns, performance, web design guidelines.",
  ["react", "next.js", "vercel", "frontend performance", "components"], None, None, ""),
 ("fullstack-dev-skills", "Jeffallan/claude-skills", "coding", "Full-Stack Dev Skills",
  "72 specialised skills for full-stack work: React, Next, Node, Python, databases, DevOps.",
  ["fullstack", "backend", "api", "node", "python", "database", "devops", "typescript"], "fullstack-dev-skills", None,
  "Large bundle: 73 descriptions load into every session."),
 ("context-engineering-kit", "NeoLabHQ/context-engineering-kit", "coding", "Context Engineering Kit",
  "Hand-crafted skills for agent result quality: reflexion, review, git, TDD, prompt engineering.",
  ["quality", "code review", "prompt engineering", "reflexion", "tdd", "git"], "reflexion", None,
  "Very large repo (200+ skills); install single plugins only. Licence GPL-3.0."),
 ("context-engineering", "muratcankoylan/Agent-Skills-for-Context-Engineering", "coding", "Agent Skills for Context Engineering",
  "Context fundamentals, multi-agent patterns and memory design for agent builders.",
  ["context engineering", "agents", "multi-agent", "memory", "llm app"], "context-engineering", None, ""),
 ("birdview", "Qiuner/birdview", "coding", "Birdview",
  "Maps code architecture and scopes a change before the agent edits.",
  ["architecture", "impact analysis", "refactor", "change scope", "large codebase"], None, None, ""),
 ("chisle", "JayPokale/Chisle", "coding", "Chisle",
  "Cuts token use: terse answers, YAGNI changes, smaller diffs.",
  ["token saving", "concise", "cost", "minimal changes"], "chisle", None, "Complements Token Warden."),
 ("codebase-to-course", "zarazhangrui/codebase-to-course", "coding", "Codebase to Course",
  "Turns a codebase into an interactive single-page HTML course.",
  ["learn codebase", "onboarding", "teaching", "documentation", "explain code"], None, None, ""),
 ("engineering-workflow", "mhattingpete/claude-skills-marketplace", "coding", "Engineering Workflow Skills",
  "Git automation, code operations, visual documentation and productivity skills.",
  ["git", "commits", "pull request", "code operations", "documentation diagrams"], "engineering-workflow-skills", None, ""),
 ("mcp-builder", "anthropics/skills", "coding", "MCP Builder (Anthropic)",
  "Guide for building high-quality MCP servers in Python or TypeScript.",
  ["mcp", "mcp server", "tool integration", "api wrapper"], "example-skills", "skills/mcp-builder", ""),
 ("skill-creator", "anthropics/skills", "coding", "Skill Creator (Anthropic)",
  "Create, test and improve your own skills.",
  ["create skill", "write skill", "skill", "automation", "workflow"], "example-skills", "skills/skill-creator", ""),
 ("claude-api", "anthropics/skills", "coding", "Claude API (Anthropic)",
  "Reference for building on the Claude API and Agent SDK: models, caching, tools, streaming.",
  ["claude api", "anthropic sdk", "llm app", "agent sdk", "prompt caching"], "claude-api", "skills/claude-api", ""),
 # ---------- testing & security ----------
 ("webapp-testing", "anthropics/skills", "testing", "Webapp Testing (Anthropic)",
  "Test local web apps with Playwright: screenshots, logs, UI checks.",
  ["testing", "e2e", "playwright", "web app", "ui test"], "example-skills", "skills/webapp-testing", ""),
 ("playwright-skill", "lackeyjb/playwright-skill", "testing", "Playwright Skill",
  "General-purpose browser automation and testing with Playwright.",
  ["playwright", "browser automation", "e2e", "scraping", "testing"], "playwright-skill", None, ""),
 ("vibesec", "BehiSecc/VibeSec-Skill", "testing", "VibeSec",
  "Helps Claude write secure code and avoid common web vulnerabilities.",
  ["security", "secure coding", "owasp", "auth", "web app"], None, None, ""),
 ("trailofbits", "trailofbits/skills", "testing", "Trail of Bits Security Skills",
  "Security review: CodeQL/Semgrep static analysis, variant analysis, smart-contract audits.",
  ["security audit", "codeql", "semgrep", "vulnerability", "smart contract", "code review"], "audit-context-building", None,
  "100 skills across many plugins; install only what you need. Licence CC-BY-SA-4.0."),
 # ---------- platforms ----------
 ("android-re", "SimoneAvogadro/android-reverse-engineering-skill", "platforms", "Android Reverse Engineering",
  "Decompile and analyse Android apps (APK): structure, APIs, network calls.",
  ["android", "apk", "reverse engineering", "decompile", "mobile"], "android-reverse-engineering", None, "Use only on apps you may analyse."),
 ("rea", "morluto/rea", "platforms", "Reverse Engineer Anything (REA)",
  "Reverse engineering of binaries, firmware, managed code, web bundles and runtimes.",
  ["reverse engineering", "firmware", "binary", "decompile", "esp32", "embedded"], "rea", None, "Use only on targets you may analyse."),
 ("ios-simulator", "conorluddy/ios-simulator-skill", "platforms", "iOS Simulator",
  "Drive Xcode and the iOS Simulator with compact, token-efficient output.",
  ["ios", "xcode", "simulator", "swift", "mobile testing"], "ios-simulator-skill", None, ""),
 ("flutter-skills", "Harishwarrior/flutter-claude-skills", "platforms", "Flutter Skills",
  "Flutter development skills.",
  ["flutter", "dart", "mobile app", "android", "ios"], None, None, "Small and young project."),
 ("aws-skills", "zxkane/aws-skills", "platforms", "AWS Skills",
  "AWS development: CDK/SST infrastructure as code, cost operations, serverless.",
  ["aws", "cdk", "serverless", "lambda", "infrastructure", "cloud cost"], "aws-common", None, ""),
 ("postgres-skills", "postgres-ai/postgresai", "platforms", "Postgres Skills",
  "Advanced Postgres: zero-downtime migrations, lock-safe DDL, performance.",
  ["postgres", "postgresql", "sql", "database migration", "performance"], "postgres-skills", None, ""),
 ("n8n-skills", "czlonkowski/n8n-skills", "platforms", "n8n Skills",
  "Build reliable n8n workflows: nodes, expressions, code nodes, validation.",
  ["n8n", "workflow automation", "integration", "no-code"], "n8n-mcp-skills", None, ""),
 # ---------- docs & writing ----------
 ("docx", "anthropics/skills", "docs", "Word documents (Anthropic)",
  "Create and edit .docx with tracked changes, comments and formatting.",
  ["word", "docx", "document", "report", "contract"], "document-skills", "skills/docx", ""),
 ("pdf", "anthropics/skills", "docs", "PDF (Anthropic)",
  "Read, create, merge, split and fill PDF forms.",
  ["pdf", "form", "extract text", "merge pdf"], "document-skills", "skills/pdf", ""),
 ("pptx", "anthropics/skills", "docs", "PowerPoint (Anthropic)",
  "Create and edit presentations.",
  ["presentation", "slides", "pptx", "powerpoint", "deck"], "document-skills", "skills/pptx", ""),
 ("xlsx", "anthropics/skills", "docs", "Excel (Anthropic)",
  "Spreadsheets with formulas, formatting and charts.",
  ["excel", "spreadsheet", "xlsx", "csv", "financial model"], "document-skills", "skills/xlsx", ""),
 ("doc-coauthoring", "anthropics/skills", "docs", "Doc Co-authoring (Anthropic)",
  "Structured workflow for writing specs, proposals and documentation together.",
  ["spec", "proposal", "documentation", "write doc", "rfc"], "example-skills", "skills/doc-coauthoring", ""),
 ("asd-ste100", "danyuchn/asd-ste100-skill", "docs", "Simplified Technical English (ASD-STE100)",
  "Rewrites manuals and technical text in clear, controlled English.",
  ["technical writing", "manual", "english", "readme", "documentation", "non-native"], "asd-ste100", None, ""),
 ("zero-slop", "manavmishra/ZeroSlop", "docs", "ZeroSlop",
  "Finds and removes AI-sounding phrasing while keeping names, numbers and quotes.",
  ["writing", "edit text", "ai slop", "blog", "copy"], "zero-slop", None, ""),
 ("prompt-master", "nidhinjs/prompt-master", "docs", "Prompt Master",
  "Writes accurate prompts for other AI tools (image, video, code, chat).",
  ["prompt", "prompt engineering", "midjourney", "image prompt", "ai tools"], None, None, ""),
 # ---------- research & data ----------
 ("scientific-skills", "K-Dense-AI/scientific-agent-skills", "research", "Scientific Agent Skills",
  "Large library for science: bioinformatics, cheminformatics, data analysis, literature.",
  ["science", "research", "bioinformatics", "data analysis", "papers"], None, None,
  "Very large (177 skills); copy only the folders you need."),
 ("skill-seekers", "yusufkaraaslan/Skill_Seekers", "research", "Skill Seekers",
  "Converts documentation sites, GitHub repos and PDFs into your own skills.",
  ["documentation", "library docs", "create skill", "sdk", "api reference"], None, None, ""),
 # ---------- product & business ----------
 ("pm-skills", "phuryn/pm-skills", "business", "PM Skills",
  "Product discovery, strategy, execution and market research for product managers.",
  ["product management", "prd", "roadmap", "discovery", "strategy", "market research"], "pm-product-discovery", None,
  "72 skills across several plugins; install only the ones you need."),
 ("product-manager-skills", "deanpeters/Product-Manager-Skills", "business", "Product Manager Skills",
  "PM framework: discovery, prioritisation, PRDs, roadmaps.",
  ["product management", "prioritization", "prd", "roadmap"], "product-manager-skills", None, "Very large repo; licence unclear."),
 ("marketing-skills", "coreyhaines31/marketingskills", "business", "Marketing Skills",
  "CRO, copywriting, SEO, pricing and launch skills.",
  ["marketing", "seo", "copywriting", "landing page", "pricing", "launch"], "marketing-skills", None, "53 skills in one plugin."),
 # ---------- meta & memory ----------
 ("deja-vu", "vshulcz/deja-vu", "meta", "Deja Vu",
  "Local memory: searches your own past sessions across coding agents.",
  ["memory", "past sessions", "history", "search conversations"], "deja-vu", None, "Local only."),
 ("task-observer", "rebelytics/one-skill-to-rule-them-all", "meta", "Task Observer",
  "Meta-skill that watches your work and improves your skills over time.",
  ["improve skills", "self-improving", "workflow", "skill maintenance"], "task-observer", None, "Licence CC-BY-4.0."),
]

entries = []
for (id_, repo, cat, name, summary, use_when, plugin, single, note) in E:
    m = meta[repo]
    mp = m["marketplace"]
    n_repo = len(m["skills"])
    if single:  # one skill out of a bigger repo
        n_install = {"document-skills": 4, "example-skills": 11}.get(plugin, 1)
    else:
        n_install = n_repo
    install = []
    if mp and plugin in (mp.get("plugins") or []):
        install += [f"/plugin marketplace add {repo}", f"/plugin install {plugin}@{mp['name']}"]
    if single:  # copying one folder keeps the context cost to one description; the plugin brings the whole bundle
        install.insert(0, f"git clone --depth 1 https://github.com/{repo} ~/src/{repo.split('/')[1]} && "
                       f"cp -r ~/src/{repo.split('/')[1]}/{single} ~/.claude/skills/")
    elif not install:
        root_skill = "SKILL.md" in m["skills"]
        if root_skill:
            install.append(f"git clone --depth 1 https://github.com/{repo} ~/.claude/skills/{id_}")
        else:
            install.append(f"git clone --depth 1 https://github.com/{repo} ~/src/{repo.split('/')[1]}  "
                           f"# then copy the skill folder(s) you want into ~/.claude/skills/")
    est = n_install if not single else 1
    entries.append(dict(
        id=id_, name=name, repo=f"https://github.com/{repo}", category=cat, summary=summary, use_when=use_when,
        skills_in_install=n_install, single_skill_install=bool(single),
        context_cost="low" if est <= 3 else "medium" if est <= 20 else "high",
        est_tokens_per_session=est * 100, stars=m["stars"], last_push=m["pushed"], license=m["license"] or "see repo",
        install=install, note=note,
        skill_dirs=sorted({(pathlib.PurePosixPath(x).parent.name or repo.split("/")[1]).lower() for x in m["skills"]})[:40]))

cat = dict(
    generated=__import__("datetime").date.today().isoformat(),
    method="GitHub search + four curated lists (travisvn, ComposioHQ, BehiSecc awesome-claude-skills; VoltAgent), "
           "each repo verified with the GitHub API (exists, not archived, recent push, SKILL.md count, plugin manifest).",
    token_note="Every installed skill's description (up to 1,536 characters) loads into every session; bodies load only "
               "when used. est_tokens_per_session assumes ~100 tokens per description.",
    categories={"design": "UI, visuals, motion", "coding": "workflow, architecture, context", "testing": "tests and security",
                "platforms": "mobile, cloud, databases, reverse engineering", "docs": "documents and writing",
                "research": "research and knowledge", "business": "product and marketing", "meta": "memory and skill upkeep"},
    skills=entries)
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(cat, indent=1, ensure_ascii=False), encoding="utf-8")
print(len(entries), "entries")
from collections import Counter
print(Counter(e["category"] for e in entries))
