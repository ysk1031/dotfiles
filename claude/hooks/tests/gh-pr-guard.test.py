"""Feed synthetic commands to gh-pr-guard.sh, with and without the pr skill in the transcript.

Usage: python3 -I claude/hooks/tests/gh-pr-guard.test.py
Exits non-zero when any verdict differs.
"""
import json
import pathlib
import subprocess
import sys
import tempfile

HOOK = pathlib.Path(__file__).resolve().parent.parent / "gh-pr-guard.sh"

# (verdict while the pr skill has not been used, command)
CASES = [
    ("deny", "gh pr create --title t --body-file b.md"),
    ("deny", "gh pr create"),
    ("deny", "gh pr edit 12 --body-file b.md"),
    ("deny", "gh pr edit 12 --body 'x'"),
    ("deny", "cd repo && gh pr create --fill"),
    ("deny", "GH_REPO=a/b gh pr create --fill"),
    ("deny", "if true; then gh pr create --fill; fi"),
    ("allow", "gh pr edit 12 --title 'new title'"),
    ("allow", "gh pr edit 12 --add-label bug"),
    ("allow", "gh pr view 12"),
    ("allow", "gh pr list"),
    ("allow", "grep -n 'gh pr create' notes.md"),
    ("allow", "echo 'run gh pr create later'"),
    ("allow", "git commit -m 'gh pr create guard'"),
]

SKILL_CALL = {"message": {"content": [{"type": "tool_use", "name": "Skill", "input": {"skill": "pr"}}]}}
SLASH = {"message": {"content": "<command-message>pr</command-message>\n<command-name>/pr</command-name>"}}
OTHER = {"message": {"content": [{"type": "tool_use", "name": "Skill", "input": {"skill": "commit"}}]}}


def run(cmd, transcript):
    payload = {"tool_input": {"command": cmd}, "transcript_path": str(transcript)}
    out = subprocess.run(["bash", str(HOOK)], input=json.dumps(payload), capture_output=True, text=True).stdout
    return json.loads(out)["hookSpecificOutput"]["permissionDecision"] if out.strip() else "allow"


def main():
    bad = total = 0
    with tempfile.TemporaryDirectory() as d:
        def transcript(name, *rows):
            p = pathlib.Path(d, f"{name}.jsonl")
            p.write_text("".join(json.dumps(r) + "\n" for r in rows) + "not json\n")
            return p
        without = transcript("without", OTHER)
        arms = [(without, None), (transcript("skill", OTHER, SKILL_CALL), "allow"),
                (transcript("slash", SLASH, OTHER), "allow"),
                (pathlib.Path(d, "missing.jsonl"), None)]
        for expected, cmd in CASES:
            for path, override in arms:
                want = override or expected
                got = run(cmd, path)
                total += 1
                if got != want:
                    bad += 1
                    print(f"NG [{path.stem}] want={want} got={got} {cmd!r}")
    print(f"{total - bad}/{total} ok")
    sys.exit(1 if bad else 0)


main()
