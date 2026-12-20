# Security

## Reporting a problem
Please don't open a public issue for a security problem. Use **Security → Report a vulnerability** on this repository's GitHub page. If that button isn't shown, open an issue that only asks for a private contact, without details.

Only the latest version gets fixes.

## What it does on your machine
- The installer edits `~/.claude/settings.json` and `~/.claude/CLAUDE.md`, after making a backup, and copies scripts to `~/.claude/governor/`. Preview with `--dry-run`, undo with `--uninstall`.
- Its hooks run local Python scripts during Claude Code sessions. On Windows it also registers a scheduled task.
- Data stays in `~/.claude/governor/`. The README lists what is stored and which features use the network.
- It recommends third-party skills but never installs them.
