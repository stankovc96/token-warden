# Contributing

Bug reports, ideas and pull requests are welcome.

## Reporting a bug
Open an issue with your operating system, Python version, Claude Code version, and whether you use the CLI or the desktop app. Remove private data first: don't attach `ledger.db`, `settings.json` or transcripts.

## Making a change
1. Run the tests: `python tests/smoke_test.py`. They use throwaway home folders and never touch your real `~/.claude`.
2. Add a check for anything you fix or add.
3. Open a pull request. CI runs the same tests on Windows, Linux and macOS.

## Principles
- **Quality first.** A change must not save tokens by lowering output quality.
- **Standard library only.** No Python dependencies, Python 3.8 or later.
- **Private by default.** Store no prompts, project names, paths or secrets.
- **Keep `SKILL.md` short.** It costs tokens every time it is used; details belong in `reference/`.
- **Every feature that costs tokens, network or disk gets a switch** in `scripts/config.py`.
