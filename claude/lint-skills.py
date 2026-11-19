"""Lint the skill definitions in claude/skills/*/SKILL.md.

Usage: python3 -I claude/lint-skills.py
Exits non-zero when any skill breaks a rule.

Rules:
  - description is at most MAX_DESC characters (the skill listing cuts long ones, and a prohibition list at the end disappears).
  - the body has no `$` followed by a digit or ARGUMENTS (Claude Code replaces them with the invocation arguments, so `$1.39` changes silently).
"""
import pathlib
import re
import sys

MAX_DESC = 1400
SKILLS = pathlib.Path(__file__).with_name("skills")
SUBSTITUTED = re.compile(r"\$(\d|ARGUMENTS\b)")


def split_frontmatter(text):
    m = re.match(r"---\n(.*?)\n---\n?(.*)", text, re.S)
    return (m.group(1), m.group(2)) if m else ("", text)


def description(front):
    lines = front.split("\n")
    for i, line in enumerate(lines):
        m = re.match(r"description:\s*(.*)$", line)
        if not m:
            continue
        head = m.group(1).strip()
        if head[:1] in (">", "|"):
            block = []
            for nxt in lines[i + 1:]:
                if nxt and not nxt[0].isspace():
                    break
                block.append(nxt.strip())
            return " ".join(b for b in block if b)
        if len(head) >= 2 and head[0] == head[-1] and head[0] in "\"'":
            return head[1:-1]
        return head
    return None


bad = 0
for path in sorted(SKILLS.glob("*/SKILL.md")):
    front, body = split_frontmatter(path.read_text())
    desc = description(front)
    name = path.parent.name
    if desc is None:
        print(f"NG {name}: description がありません")
        bad += 1
    elif len(desc) > MAX_DESC:
        print(f"NG {name}: description が {len(desc)} 文字（上限 {MAX_DESC}）")
        bad += 1
    for n, line in enumerate(body.split("\n"), 1):
        for m in SUBSTITUTED.finditer(line):
            print(f"NG {name}: 本文に {m.group(0)} があり、起動時の引数に置換されます: {line.strip()[:60]}")
            bad += 1
print("lint-skills: " + (f"{bad} 件の問題" if bad else "問題なし"))
sys.exit(1 if bad else 0)
