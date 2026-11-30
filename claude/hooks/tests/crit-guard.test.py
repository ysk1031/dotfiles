"""Feed synthetic tool calls to crit-guard.sh, with and without crit-sessions.md read in the transcript.

Usage: python3 -I claude/hooks/tests/crit-guard.test.py
Exits non-zero when any verdict differs.
"""
import json
import pathlib
import subprocess
import sys
import tempfile

HOOK = pathlib.Path(__file__).resolve().parent.parent / "crit-guard.sh"

# (verdict before the reference is read, tool, tool_input)
CASES = [
    ("deny", "Bash", {"command": "crit"}),
    ("deny", "Bash", {"command": "crit --pr 123"}),
    ("deny", "Bash", {"command": "crit --range main..HEAD"}),
    ("deny", "Bash", {"command": "crit --session abc123 -o /tmp/x"}),
    ("deny", "Bash", {"command": "crit stop --all"}),
    ("deny", "Bash", {"command": "crit resume --list"}),
    ("deny", "Bash", {"command": "crit cleanup --days 3"}),
    ("deny", "Bash", {"command": "crit app/models/user.rb"}),
    ("deny", "Bash", {"command": "cd repo && crit --pr 5"}),
    ("deny", "Bash", {"command": "crit stop --all; crit --pr 5"}),
    ("deny", "Bash", {"command": "cp ~/.crit/reviews/a/review.json ~/.crit/reviews/b/review.json"}),
    ("deny", "Bash", {"command": "jq '.x = 1' r.json > ~/.crit/reviews/b/review.json"}),
    ("deny", "Edit", {"file_path": "/Users/u/.crit/reviews/b/review.json", "old_string": "a", "new_string": "b"}),
    ("deny", "Write", {"file_path": "/tmp/sp/reviews/b/review.json", "content": "{}"}),
    ("allow", "Bash", {"command": "crit comment --json --file /tmp/sp/c.json"}),
    ("allow", "Bash", {"command": "crit comment --session abc -o /tmp/sp app.rb:3 'looks fine'"}),
    ("allow", "Bash", {"command": "crit comments --json"}),
    ("allow", "Bash", {"command": "crit status --json"}),
    ("allow", "Bash", {"command": "crit -o /tmp/sp comment --json --file c.json"}),
    ("allow", "Bash", {"command": "crit --version"}),
    ("allow", "Bash", {"command": "crit --help"}),
    ("allow", "Bash", {"command": "jq '.review_comments | length' ~/.crit/reviews/a/review.json"}),
    ("allow", "Bash", {"command": "grep -n 'crit stop' notes.md"}),
    ("allow", "Bash", {"command": "critic --run"}),
    ("allow", "Bash", {"command": "git commit -F - <<'EOF'\nfix: crit stop handling\n\ncrit --pr 5\nEOF"}),
    ("allow", "Edit", {"file_path": "/repo/app/review.jsonl", "old_string": "a", "new_string": "b"}),
]


def run(tool, tool_input, transcript):
    payload = {"tool_name": tool, "tool_input": tool_input, "transcript_path": str(transcript)}
    out = subprocess.run(["bash", str(HOOK)], input=json.dumps(payload), capture_output=True, text=True).stdout
    if not out.strip():
        return "allow"
    return json.loads(out)["hookSpecificOutput"]["permissionDecision"]


def main():
    failures = 0
    with tempfile.TemporaryDirectory() as d:
        empty = pathlib.Path(d, "empty.jsonl")
        empty.write_text(json.dumps({"message": {"content": [{"type": "tool_use", "name": "Read", "input": {"file_path": "/x/other.md"}}]}}) + "\n")
        read = pathlib.Path(d, "read.jsonl")
        read.write_text(json.dumps({"message": {"content": [{"type": "tool_use", "name": "Read", "input": {"file_path": "/Users/u/.claude/references/crit-sessions.md"}}]}}) + "\n")
        for expected, tool, tool_input in CASES:
            for transcript, want in ((empty, expected), (read, "allow")):
                got = run(tool, tool_input, transcript)
                if got != want:
                    failures += 1
                    print(f"FAIL [{transcript.stem}] want {want}, got {got}: {tool} {tool_input}")
    total = len(CASES) * 2
    print(f"{total - failures}/{total} passed")
    sys.exit(1 if failures else 0)


main()
