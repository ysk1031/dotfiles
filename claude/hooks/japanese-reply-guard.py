"""Stop hook: when the user's latest message is Japanese but the reply is mostly English, block the stop
once and ask Claude to answer again in Japanese. An English message gets no check.
"""
import json
import re
import sys

KANA = re.compile(r"[぀-ヿ]")
JA = re.compile(r"[぀-ヿ一-鿿]")
LATIN = re.compile(r"[A-Za-z]")
MIN_LATIN = 40
MAX_JA_RATIO = 0.3
CALQUES = [
    (re.compile(r"作業ツリー"), "worktree"),
    (re.compile(r"正本"), "「正式な置き場所」など、何の元データかを書く"),
    (re.compile(r"(?:どの|各|この|その|新しい|古い|前の|次の|同じ|別の|最新の)版(?![権画])|版(?:を|が)(?:上げ|下げ|更新|固定)"), "バージョン"),
    (re.compile(r"(?:DB|データベース|BigQuery|BQ|MySQL|PostgreSQL|Spanner)の表|表(?:の(?:カラム|列|スキーマ|定義)|名)"), "テーブル"),
]


def blocks(content):
    if isinstance(content, str):
        return [content]
    return [b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text"]


def last_texts(path):
    user = assistant = ""
    try:
        lines = open(path, encoding="utf-8").read().splitlines()
    except OSError:
        return "", ""
    for line in lines:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("isSidechain") or e.get("isMeta"):
            continue
        content = (e.get("message") or {}).get("content")
        if e.get("type") == "user" and content:
            texts = [t for t in blocks(content) if t.strip() and not t.lstrip().startswith("<")]
            if texts:
                user = "\n".join(texts)
        elif e.get("type") == "assistant" and content:
            texts = blocks(content)
            if any(t.strip() for t in texts):
                assistant = "\n".join(texts)
    return user, assistant


def prose(text):
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    text = re.sub(r"`[^`]*`", "", text)
    return re.sub(r"https?://\S+|[\w./~-]*/[\w./~-]+", "", text)


def main():
    data = json.load(sys.stdin)
    if data.get("stop_hook_active"):
        return
    user, assistant = last_texts(data.get("transcript_path", ""))
    if data.get("last_assistant_message"):
        assistant = data["last_assistant_message"]
    if not KANA.search(user):
        return
    text = prose(assistant)
    latin, ja = len(LATIN.findall(text)), len(JA.findall(text))
    if latin >= MIN_LATIN and ja / (ja + latin) < MAX_JA_RATIO:
        json.dump({"decision": "block", "reason": "ユーザーは日本語で話しかけているのに、直前の返答は英語が中心でした。同じ内容を日本語で書き直してください。コード・コマンド・識別子は原文のままで構いません。"}, sys.stdout)
        return
    unquoted = re.sub(r"「[^」\n]{1,12}」", "", text)
    found = [f"「{m.group(0)}」→ {fix}" for pat, fix in CALQUES for m in [pat.search(unquoted)] if m]
    if found:
        json.dump({"decision": "block", "reason": "直前の返答に、ユーザーが分かりにくいと指摘した直訳語があります。言い換えて書き直してください: " + "、".join(found)}, sys.stdout)


main()
