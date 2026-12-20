#!/usr/bin/env python3
"""PreToolUse(Bash) hook. Rewrites test-runner commands to keep only the last 100 lines of
output, so long test logs stay out of context. Other commands pass through untouched.
With budget_hard_stop on and the dollar budget spent, blocks Bash calls except config.py / status.py."""
import json, re, sys

TEST = re.compile(r"\b(pytest|npm (run )?test|pnpm test|yarn test|jest|vitest|go test|cargo test|"
                  r"mvn test|gradle(w)? test|dotnet test|ctest|pio test|flutter test)\b")

try:
    p = json.load(sys.stdin)
except Exception:
    sys.exit(0)

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
try:
    from ledger import hard_stop
    stop = hard_stop("Bash", p.get("tool_input"))
except Exception:
    stop = None  # never block on an error
if stop:
    print(stop, file=sys.stderr)
    sys.exit(2)
try:
    from config import get
    if not get("test_output_filter"):
        sys.exit(0)
except ImportError:
    pass
cmd = (p.get("tool_input") or {}).get("command") or ""
if not TEST.search(cmd) or "|" in cmd or "tail" in cmd:
    sys.exit(0)

# pipefail keeps the test runner's exit code, so a failing test still reports failure
new = dict(p["tool_input"], command=f"set -o pipefail; ( {cmd} ) 2>&1 | tail -n 100")
print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "updatedInput": new}}))
