"""Feed synthetic transcripts to japanese-reply-guard.py and compare its verdict with the expected one.

Usage: python3 -I claude/hooks/tests/japanese-reply-guard.test.py
Exits non-zero when any verdict differs.
"""
import json
import pathlib
import subprocess
import sys
import tempfile

HOOK = pathlib.Path(__file__).resolve().parent.parent / "japanese-reply-guard.py"
EN = "I updated the hook and the tests all pass now, so you can commit the change whenever you like."
JA = "フックを更新し、テストはすべて通りました。いつでもコミットできます。"


def run(user, reply, **extra):
    with tempfile.TemporaryDirectory() as d:
        path = pathlib.Path(d) / "t.jsonl"
        rows = [
            {"type": "user", "message": {"role": "user", "content": user}},
            {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": reply}]}},
        ]
        path.write_text("\n".join(json.dumps(r) for r in rows))
        p = subprocess.run(["python3", "-I", str(HOOK)], input=json.dumps({"transcript_path": str(path), **extra}),
                           capture_output=True, text=True)
    return ("block" if '"block"' in p.stdout else "allow"), p.stderr


CASES = [
    ("block", "これを直してください", EN, {}),
    ("allow", "これを直してください", JA, {}),
    ("allow", "Please fix this", EN, {}),
    ("allow", "これを直してください", "```\n" + EN + "\n```\n直しました。", {}),
    ("allow", "これを直してください", "OK", {}),
    ("allow", "これを直してください", EN, {"stop_hook_active": True}),
    ("allow", "これを直してください", "Edited `claude/hooks/a.sh` and ran python3 -I x.py. 結果は問題なしです。", {}),
    ("block", [{"type": "text", "text": "<system-reminder>x</system-reminder>"}, {"type": "text", "text": "直してください"}], EN, {}),
    ("block", "これを直してください", "作業ツリーに残っている変更を確認しました。", {}),
    ("block", "これを直してください", "各版の gem で定義を読めば決着します。", {}),
    ("block", "これを直してください", "BigQuery の表のカラムを足しました。".replace(" ", ""), {}),
    ("block", "これを直してください", "設定の正本は dotfiles 側です。", {}),
    ("allow", "これを直してください", "案と却下理由を2列の表にまとめました。", {}),
    ("allow", "これを直してください", "表示が崩れる原因は CSS でした。最新版の Ruby で動きます。", {}),
    ("allow", "これを直してください", "日本語版のドキュメントにも反映しました。", {}),
    ("allow", "これを直してください", "作業ツリーに残っている変更を確認しました。", {"stop_hook_active": True}),
    ("allow", "Please fix this", "作業ツリー", {}),
    ("allow", "「版」って何？", "「版」はバージョンのことでした。以後はバージョンと書きます。", {}),
]

bad = 0
for want, user, reply, extra in CASES:
    got, err = run(user, reply, **extra)
    if got != want or err:
        bad += 1
        print(f"NG want={want} got={got} user={user!r} reply={reply[:40]!r} {err.strip()}")
print(f"{len(CASES) - bad}/{len(CASES)} ok")
sys.exit(1 if bad else 0)
