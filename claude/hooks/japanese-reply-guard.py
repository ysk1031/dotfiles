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
    if latin < MIN_LATIN or ja / (ja + latin) >= MAX_JA_RATIO:
        return
    json.dump({"decision": "block", "reason": "ユーザーは日本語で話しかけているのに、直前の返答は英語が中心でした。同じ内容を日本語で書き直してください。コード・コマンド・識別子は原文のままで構いません。"}, sys.stdout)


main()
