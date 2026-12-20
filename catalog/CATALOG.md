# Skills catalogue

50 skills for design, coding and general work, verified on GitHub on 2026-12-17. Ask for a match with `/token-warden recommend <what you need>` or `python ~/.claude/governor/recommend.py "<need>"`.

**Context cost:** every installed skill's description loads into every session (bodies load only when used). low ≈ 1–3 skills, medium ≈ 4–20, high > 20. Prefer installing single skills from big bundles.

**Before installing:** skills run with your permissions. Read a skill's SKILL.md and scripts first, and check its licence.

## Design — UI, visuals, motion

| Skill | What it does | Stars | Context | Install |
|---|---|---|---|---|
| [Frontend Design (Anthropic)](https://github.com/anthropics/skills) | Distinctive, production-grade web UI instead of generic AI-looking pages. | 208,922 | low | `git clone --depth 1 https://github.com/anthropics/skills ~/src/skills && cp -r ~/src/skills/skills/frontend-design ~/.claude/skills/`<br>`/plugin marketplace add anthropics/skills` |
| [Canvas Design (Anthropic)](https://github.com/anthropics/skills) | Posters, art and static visuals as PNG/PDF from a design philosophy. | 208,922 | low | `git clone --depth 1 https://github.com/anthropics/skills ~/src/skills && cp -r ~/src/skills/skills/canvas-design ~/.claude/skills/`<br>`/plugin marketplace add anthropics/skills` |
| [Theme Factory (Anthropic)](https://github.com/anthropics/skills) | Apply consistent colour and font themes to slides, docs and pages. | 208,922 | low | `git clone --depth 1 https://github.com/anthropics/skills ~/src/skills && cp -r ~/src/skills/skills/theme-factory ~/.claude/skills/`<br>`/plugin marketplace add anthropics/skills` |
| [Web Artifacts Builder (Anthropic)](https://github.com/anthropics/skills) | Multi-component HTML/React artifacts with Tailwind and shadcn/ui. | 208,922 | low | `git clone --depth 1 https://github.com/anthropics/skills ~/src/skills && cp -r ~/src/skills/skills/web-artifacts-builder ~/.claude/skills/`<br>`/plugin marketplace add anthropics/skills` |
| [Algorithmic Art (Anthropic)](https://github.com/anthropics/skills) | Generative art with p5.js and seeded randomness. | 208,922 | low | `git clone --depth 1 https://github.com/anthropics/skills ~/src/skills && cp -r ~/src/skills/skills/algorithmic-art ~/.claude/skills/`<br>`/plugin marketplace add anthropics/skills` |
| [UI/UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) | Design intelligence: styles, palettes, font pairings and UX rules across web and mobile stacks. | 164,803 | medium | `/plugin marketplace add nextlevelbuilder/ui-ux-pro-max-skill`<br>`/plugin install ui-ux-pro-max@ui-ux-pro-max-skill` |
| [Unslop](https://github.com/heydamir/unslop) | Turns vibe-coded, AI-looking UI into a deliberately designed interface. *Licence CC-BY-4.0.* | 31,096 | low | `/plugin marketplace add heydamir/unslop`<br>`/plugin install unslop@heydamir` |
| [Motion Skills](https://github.com/iart-ai/motion-skills) | Motion graphics, animation and short-form video made with code. *Several plugins; install only the pack you need.* | 3,255 | medium | `/plugin marketplace add iart-ai/motion-skills`<br>`/plugin install motion-skills@motion-skills` |
| [Superdesign](https://github.com/superdesigndev/superdesign-skill) | Builds a design system from your codebase and iterates UI drafts. | 1,163 | low | `/plugin marketplace add superdesigndev/superdesign-skill`<br>`/plugin install superdesign@superdesign` |
| [Genjutsu](https://github.com/AThevon/genjutsu) | Design skills for motion, visual identity and creative coding on web and mobile. *21 skills in one plugin.* | 1,008 | high | `/plugin marketplace add AThevon/genjutsu`<br>`/plugin install genjutsu@genjutsu` |
| [Dashmotion](https://github.com/csthink/dashmotion) | Animated technical diagrams from plain English or Mermaid as one HTML file. | 213 | low | `git clone --depth 1 https://github.com/csthink/dashmotion ~/src/dashmotion  # then copy the skill folder(s) you want into ~/.claude/skills/` |

## Coding — workflow, architecture, context

| Skill | What it does | Stars | Context | Install |
|---|---|---|---|---|
| [Superpowers](https://github.com/obra/superpowers) | Development methodology: brainstorming, plans, TDD, systematic debugging, code review, verification. *Also in the official marketplace: /plugin install superpowers@claude-plugins-official* | 339,470 | medium | `/plugin marketplace add obra/superpowers`<br>`/plugin install superpowers@superpowers-dev` |
| [MCP Builder (Anthropic)](https://github.com/anthropics/skills) | Guide for building high-quality MCP servers in Python or TypeScript. | 208,922 | low | `git clone --depth 1 https://github.com/anthropics/skills ~/src/skills && cp -r ~/src/skills/skills/mcp-builder ~/.claude/skills/`<br>`/plugin marketplace add anthropics/skills` |
| [Skill Creator (Anthropic)](https://github.com/anthropics/skills) | Create, test and improve your own skills. | 208,922 | low | `git clone --depth 1 https://github.com/anthropics/skills ~/src/skills && cp -r ~/src/skills/skills/skill-creator ~/.claude/skills/`<br>`/plugin marketplace add anthropics/skills` |
| [Claude API (Anthropic)](https://github.com/anthropics/skills) | Reference for building on the Claude API and Agent SDK: models, caching, tools, streaming. | 208,922 | low | `git clone --depth 1 https://github.com/anthropics/skills ~/src/skills && cp -r ~/src/skills/skills/claude-api ~/.claude/skills/`<br>`/plugin marketplace add anthropics/skills` |
| [graphify](https://github.com/Graphify-Labs/graphify) | Turns a codebase and its docs into a queryable knowledge graph; answers with a token budget. *Building a graph costs tokens once; queries are cheap. Token Warden uses it when present.* | 161,966 | low | `/plugin marketplace add Graphify-Labs/graphify`<br>`/plugin install graphify@graphify` |
| [Vercel Agent Skills](https://github.com/vercel-labs/agent-skills) | Vercel's official React/Next.js skills: composition patterns, performance, web design guidelines. | 36,032 | medium | `git clone --depth 1 https://github.com/vercel-labs/agent-skills ~/src/agent-skills  # then copy the skill folder(s) you want into ~/.claude/skills/` |
| [Agent Skills for Context Engineering](https://github.com/muratcankoylan/Agent-Skills-for-Context-Engineering) | Context fundamentals, multi-agent patterns and memory design for agent builders. | 18,536 | high | `/plugin marketplace add muratcankoylan/Agent-Skills-for-Context-Engineering`<br>`/plugin install context-engineering@context-engineering-marketplace` |
| [Full-Stack Dev Skills](https://github.com/Jeffallan/claude-skills) | 72 specialised skills for full-stack work: React, Next, Node, Python, databases, DevOps. *Large bundle: 73 descriptions load into every session.* | 12,730 | high | `/plugin marketplace add Jeffallan/claude-skills`<br>`/plugin install fullstack-dev-skills@fullstack-dev-skills` |
| [Codebase to Course](https://github.com/zarazhangrui/codebase-to-course) | Turns a codebase into an interactive single-page HTML course. | 5,897 | low | `git clone --depth 1 https://github.com/zarazhangrui/codebase-to-course ~/.claude/skills/codebase-to-course` |
| [Context Engineering Kit](https://github.com/NeoLabHQ/context-engineering-kit) | Hand-crafted skills for agent result quality: reflexion, review, git, TDD, prompt engineering. *Very large repo (200+ skills); install single plugins only. Licence GPL-3.0.* | 1,899 | high | `/plugin marketplace add NeoLabHQ/context-engineering-kit`<br>`/plugin install reflexion@context-engineering-kit` |
| [Chisle](https://github.com/JayPokale/Chisle) | Cuts token use: terse answers, YAGNI changes, smaller diffs. *Complements Token Warden.* | 1,374 | medium | `/plugin marketplace add JayPokale/Chisle`<br>`/plugin install chisle@chisle` |
| [Engineering Workflow Skills](https://github.com/mhattingpete/claude-skills-marketplace) | Git automation, code operations, visual documentation and productivity skills. | 703 | medium | `/plugin marketplace add mhattingpete/claude-skills-marketplace`<br>`/plugin install engineering-workflow-skills@mhattingpete-claude-skills` |
| [Birdview](https://github.com/Qiuner/birdview) | Maps code architecture and scopes a change before the agent edits. | 621 | low | `git clone --depth 1 https://github.com/Qiuner/birdview ~/.claude/skills/birdview` |

## Testing — tests and security

| Skill | What it does | Stars | Context | Install |
|---|---|---|---|---|
| [Webapp Testing (Anthropic)](https://github.com/anthropics/skills) | Test local web apps with Playwright: screenshots, logs, UI checks. | 208,922 | low | `git clone --depth 1 https://github.com/anthropics/skills ~/src/skills && cp -r ~/src/skills/skills/webapp-testing ~/.claude/skills/`<br>`/plugin marketplace add anthropics/skills` |
| [Trail of Bits Security Skills](https://github.com/trailofbits/skills) | Security review: CodeQL/Semgrep static analysis, variant analysis, smart-contract audits. *100 skills across many plugins; install only what you need. Licence CC-BY-SA-4.0.* | 8,989 | high | `/plugin marketplace add trailofbits/skills`<br>`/plugin install audit-context-building@trailofbits` |
| [Playwright Skill](https://github.com/lackeyjb/playwright-skill) | General-purpose browser automation and testing with Playwright. | 3,370 | low | `/plugin marketplace add lackeyjb/playwright-skill`<br>`/plugin install playwright-skill@playwright-skill` |
| [VibeSec](https://github.com/BehiSecc/VibeSec-Skill) | Helps Claude write secure code and avoid common web vulnerabilities. | 1,461 | low | `git clone --depth 1 https://github.com/BehiSecc/VibeSec-Skill ~/.claude/skills/vibesec` |

## Platforms — mobile, cloud, databases, reverse engineering

| Skill | What it does | Stars | Context | Install |
|---|---|---|---|---|
| [Reverse Engineer Anything (REA)](https://github.com/morluto/rea) | Reverse engineering of binaries, firmware, managed code, web bundles and runtimes. *Use only on targets you may analyse.* | 502,403 | medium | `/plugin marketplace add morluto/rea`<br>`/plugin install rea@rea` |
| [Android Reverse Engineering](https://github.com/SimoneAvogadro/android-reverse-engineering-skill) | Decompile and analyse Android apps (APK): structure, APIs, network calls. *Use only on apps you may analyse.* | 8,926 | medium | `/plugin marketplace add SimoneAvogadro/android-reverse-engineering-skill`<br>`/plugin install android-reverse-engineering@android-reverse-engineering-skill` |
| [n8n Skills](https://github.com/czlonkowski/n8n-skills) | Build reliable n8n workflows: nodes, expressions, code nodes, validation. | 6,809 | medium | `/plugin marketplace add czlonkowski/n8n-skills`<br>`/plugin install n8n-mcp-skills@n8n-mcp-skills` |
| [iOS Simulator](https://github.com/conorluddy/ios-simulator-skill) | Drive Xcode and the iOS Simulator with compact, token-efficient output. | 1,364 | low | `/plugin marketplace add conorluddy/ios-simulator-skill`<br>`/plugin install ios-simulator-skill@conorluddy` |
| [AWS Skills](https://github.com/zxkane/aws-skills) | AWS development: CDK/SST infrastructure as code, cost operations, serverless. | 381 | medium | `/plugin marketplace add zxkane/aws-skills`<br>`/plugin install aws-common@aws-skills` |
| [Postgres Skills](https://github.com/postgres-ai/postgresai) | Advanced Postgres: zero-downtime migrations, lock-safe DDL, performance. | 150 | high | `/plugin marketplace add postgres-ai/postgresai`<br>`/plugin install postgres-skills@postgresai` |
| [Flutter Skills](https://github.com/Harishwarrior/flutter-claude-skills) | Flutter development skills. *Small and young project.* | 74 | low | `git clone --depth 1 https://github.com/Harishwarrior/flutter-claude-skills ~/src/flutter-claude-skills  # then copy the skill folder(s) you want into ~/.claude/skills/` |

## Docs — documents and writing

| Skill | What it does | Stars | Context | Install |
|---|---|---|---|---|
| [Word documents (Anthropic)](https://github.com/anthropics/skills) | Create and edit .docx with tracked changes, comments and formatting. | 208,922 | low | `git clone --depth 1 https://github.com/anthropics/skills ~/src/skills && cp -r ~/src/skills/skills/docx ~/.claude/skills/`<br>`/plugin marketplace add anthropics/skills` |
| [PDF (Anthropic)](https://github.com/anthropics/skills) | Read, create, merge, split and fill PDF forms. | 208,922 | low | `git clone --depth 1 https://github.com/anthropics/skills ~/src/skills && cp -r ~/src/skills/skills/pdf ~/.claude/skills/`<br>`/plugin marketplace add anthropics/skills` |
| [PowerPoint (Anthropic)](https://github.com/anthropics/skills) | Create and edit presentations. | 208,922 | low | `git clone --depth 1 https://github.com/anthropics/skills ~/src/skills && cp -r ~/src/skills/skills/pptx ~/.claude/skills/`<br>`/plugin marketplace add anthropics/skills` |
| [Excel (Anthropic)](https://github.com/anthropics/skills) | Spreadsheets with formulas, formatting and charts. | 208,922 | low | `git clone --depth 1 https://github.com/anthropics/skills ~/src/skills && cp -r ~/src/skills/skills/xlsx ~/.claude/skills/`<br>`/plugin marketplace add anthropics/skills` |
| [Doc Co-authoring (Anthropic)](https://github.com/anthropics/skills) | Structured workflow for writing specs, proposals and documentation together. | 208,922 | low | `git clone --depth 1 https://github.com/anthropics/skills ~/src/skills && cp -r ~/src/skills/skills/doc-coauthoring ~/.claude/skills/`<br>`/plugin marketplace add anthropics/skills` |
| [Prompt Master](https://github.com/nidhinjs/prompt-master) | Writes accurate prompts for other AI tools (image, video, code, chat). | 16,997 | low | `git clone --depth 1 https://github.com/nidhinjs/prompt-master ~/.claude/skills/prompt-master` |
| [Simplified Technical English (ASD-STE100)](https://github.com/danyuchn/asd-ste100-skill) | Rewrites manuals and technical text in clear, controlled English. | 7,534 | low | `/plugin marketplace add danyuchn/asd-ste100-skill`<br>`/plugin install asd-ste100@asd-ste100-skill` |
| [ZeroSlop](https://github.com/manavmishra/ZeroSlop) | Finds and removes AI-sounding phrasing while keeping names, numbers and quotes. | 196 | low | `/plugin marketplace add manavmishra/ZeroSlop`<br>`/plugin install zero-slop@zero-slop` |

## Research — research and knowledge

| Skill | What it does | Stars | Context | Install |
|---|---|---|---|---|
| [Scientific Agent Skills](https://github.com/K-Dense-AI/scientific-agent-skills) | Large library for science: bioinformatics, cheminformatics, data analysis, literature. *Very large (177 skills); copy only the folders you need.* | 60,826 | high | `git clone --depth 1 https://github.com/K-Dense-AI/scientific-agent-skills ~/src/scientific-agent-skills  # then copy the skill folder(s) you want into ~/.claude/skills/` |
| [Skill Seekers](https://github.com/yusufkaraaslan/Skill_Seekers) | Converts documentation sites, GitHub repos and PDFs into your own skills. | 15,523 | high | `git clone --depth 1 https://github.com/yusufkaraaslan/Skill_Seekers ~/src/Skill_Seekers  # then copy the skill folder(s) you want into ~/.claude/skills/` |

## Business — product and marketing

| Skill | What it does | Stars | Context | Install |
|---|---|---|---|---|
| [Marketing Skills](https://github.com/coreyhaines31/marketingskills) | CRO, copywriting, SEO, pricing and launch skills. *53 skills in one plugin.* | 66,832 | high | `/plugin marketplace add coreyhaines31/marketingskills`<br>`/plugin install marketing-skills@marketingskills` |
| [PM Skills](https://github.com/phuryn/pm-skills) | Product discovery, strategy, execution and market research for product managers. *72 skills across several plugins; install only the ones you need.* | 28,813 | high | `/plugin marketplace add phuryn/pm-skills`<br>`/plugin install pm-product-discovery@pm-skills` |
| [Product Manager Skills](https://github.com/deanpeters/Product-Manager-Skills) | PM framework: discovery, prioritisation, PRDs, roadmaps. *Very large repo; licence unclear.* | 8,403 | high | `/plugin marketplace add deanpeters/Product-Manager-Skills`<br>`/plugin install product-manager-skills@pm-skills` |

## Meta — memory and skill upkeep

| Skill | What it does | Stars | Context | Install |
|---|---|---|---|---|
| [Task Observer](https://github.com/rebelytics/one-skill-to-rule-them-all) | Meta-skill that watches your work and improves your skills over time. *Licence CC-BY-4.0.* | 4,216 | low | `/plugin marketplace add rebelytics/one-skill-to-rule-them-all`<br>`/plugin install task-observer@one-skill-to-rule-them-all` |
| [Deja Vu](https://github.com/vshulcz/deja-vu) | Local memory: searches your own past sessions across coding agents. *Local only.* | 1,938 | medium | `/plugin marketplace add vshulcz/deja-vu`<br>`/plugin install deja-vu@deja-vu` |
