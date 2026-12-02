"""Gemini で文字起こしから練習記録を作る。"""

import re

from google.genai import types

from choir_minutes import gemini

SYSTEM_INSTRUCTION = """\
あなたは合唱団の練習の記録係です。
練習の音声を文字起こししたものから、日本語の練習記録を Markdown で作成してください。

文字起こしについて:
- 各行は `[時:分:秒] 発言` の形式で、時刻は録音の開始からの経過時間です。話者は区別されていません
- 歌っている区間は取り除いてあり、残っているのは指揮者・パートリーダー・団員の話し声です
- 歌の区間の取り残しから、「この曲は、私たちの人生で最も大切な曲です」のような文脈と無関係の定型文が生成されていることがあります。練習の内容と結びつかない文は無視してください
- 音声認識の結果なので、誤変換や聞き取りミスが多く含まれます。文脈から明らかな誤りは正しい語に直して解釈してください
- 曲名は、入力の「時間帯ごとの曲目」の表記を使ってください。カタカナや略称で話された外国語の曲名は、原語の表記に直してください

時間帯ごとの曲目について:
- 予定メモから作った、録音の時間帯ごとの曲目です。指示がどの曲に対するものかは、まずこの時間帯で判断してください
- 予定メモのとおりに進まないこともあるので、発言の内容と食い違うときは発言を優先してください
- 予定メモが無いときは、発言の内容から曲を判断してください

出力の形式 (この見出し構成を守る):
## 概要
練習の内容を 3 行以内で。

## 練習した曲
- 曲名

## 曲ごとの指示・注意点
### 曲名
- [時:分:秒] 指示や注意点。小節番号 (b12 など) やパート (S/A/T/B など) が分かれば添える

## 練習方法
- どのように練習したか (パート別に歌った、ユニゾンで確認した、など)。無ければ「なし」

## 全体への指示
- 曲によらない発声・姿勢・聴き方などの指示。無ければ「なし」

## 次回への課題
- 練習の中で出た課題や持ち越し事項。無ければ「なし」

制約:
- 指示・注意点にはその発言の時刻を必ず `[時:分:秒]` の形式で付ける (録音を聞き返すときの頭出しに使うため)
- 文字起こしに無い内容を推測で補わない。曲が特定できない指示は「### 曲名不明」にまとめる
- 雑談 (食事・休憩・移動・機材の話など) や練習と関係ない発言は省く
"""

_HEADING = re.compile(r"^##\s+(.+?)\s*$")


def build_prompt(transcript: str, choir: str, slots_text: str = "") -> str:
    return (
        f"合唱団: {choir}\n\n"
        f"時間帯ごとの曲目:\n{slots_text or '予定メモなし'}\n\n"
        f"文字起こし:\n{transcript}"
    )


def section(markdown: str, heading: str) -> str:
    """`## heading` の本文を返す。本文が「なし」だけなら空にする。"""
    lines: list[str] = []
    inside = False
    for line in markdown.splitlines():
        match = _HEADING.match(line)
        if match:
            inside = match.group(1) == heading
            continue
        if inside:
            lines.append(line)
    body = "\n".join(lines).strip()
    if body.lstrip("- ").strip() == "なし":
        return ""
    return body


def summarize(transcript: str, choir: str, slots_text: str = "") -> str:
    return gemini.generate(
        build_prompt(transcript, choir, slots_text),
        system_instruction=SYSTEM_INSTRUCTION,
        temperature=0.2,
        # 要約は深い推論を要しない。thinking トークンは出力単価で課金されるため抑える
        thinking=types.ThinkingLevel.LOW,
    )
