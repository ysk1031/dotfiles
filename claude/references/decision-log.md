# 判断ログの書き方

CLAUDE.md の「戻しにくい判断は、推奨を出す前にユーザーの答えを先に聞く」で、判断の場面が終わったとき（止まらなかった場合も）に読む。

## 書く場面と mode

| 場面 | mode | 止まるか |
|---|---|---|
| ユーザーが自分で選んだ | 自分で判断 | 止まる |
| ユーザーが「任せる: <理由>」と返した。Claude は推奨を出して進める | 任せる | 止まる |
| ユーザーがタスクの初めに「全部任せる」と言った | 任せる | そのタスクの間は止まらない |
| ユーザーが答えられない実行（`claude -p` などの非対話実行、定期実行のタスク）。戻しやすい案で進める | 未判断 | 止まらない |

subagent は止まらず、判断の場面を親に返す。ログは親が書く。

## 置き場所

`~/.claude/decisions/YYYY/MM/YYYY-MM-DDTHHMM_<project>_<slug>.md` に1判断1ファイルで、Write ツールで書く。複数のセッションが並行して書いても衝突しないように、1つのファイルに追記しない。

## 書き方

- reason と prediction はユーザーの言葉のまま書き、言い換えない。
- outcome は空のまま書く。振り返りでユーザーが判定する。Claude は判定しない。

```markdown
---
date: 2026-11-10T14:30
project: dotfiles
decision: キャッシュの置き場所
options: [Redis, プロセス内メモリ]
choice: Redis
mode: 自分で判断        # 自分で判断 / 任せる / 未判断
delegate_reason:        # 任せるときだけ: どうでもいい / 時間がない / 分からない
reason: インスタンスが2台あって整合性が要る
prediction: 不整合の問い合わせが1か月出ない
confidence: 70
check_by: 2026-12-10
claude_view: 一致       # 一致 / 不一致
outcome:                # 振り返りでユーザーが判定する: 当たり / 外れ
---
```

振り返りの通知は `claude/hooks/decision-review-reminder.sh` が出す。この hook は mode・delegate_reason・check_by・outcome の値で集計するので、値は上の選択肢の語のまま書く。
