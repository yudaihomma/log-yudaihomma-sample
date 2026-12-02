"""練習記録の「曲ごとの指示・注意点」を、曲の楽譜メモと突き合わせて位置と表記を補う。

話し声の文字起こしだけでは、指示が楽譜のどこの話かが分からず、歌詞やパートの呼び方の誤認識も直せない。
要約とは別の段にして、楽譜メモが無い曲や照合に失敗した曲は、要約の結果をそのまま使う。
"""

import logging
import re

from google.genai import types

from choir_minutes import gemini

logger = logging.getLogger(__name__)

SONGS_HEADING = "曲ごとの指示・注意点"
# 指示の時刻の前後、この秒数ぶんの発言を照合に渡す (「じゃあ B から」のような前置きを拾うため)
WINDOW_MARGIN = 300

SYSTEM_INSTRUCTION = """\
あなたは合唱団の練習の記録係です。
練習記録のうち 1 曲ぶんの「指示・注意点」の箇条書きを、その曲の楽譜メモと突き合わせて直してください。

入力:
- 箇条書き: 文字起こしから作った指示・注意点。`- [時:分:秒] 内容` の形式
- 文字起こし: その曲を練習していた時間帯の発言。`[時:分:秒] 発言` の形式。音声認識なので誤変換が多い
- 楽譜メモ: 楽譜の構成 (区間、小節、ページ、パート、歌詞、強弱) をまとめたもの。「音取りデータ」があれば、小節ごとの各パートの音も入っている。
  原譜と小節の割り方が違う区間は、楽譜メモの「音取りデータとの対応」に従う

やること:
1. 各指示が楽譜のどこの話かを、その時刻の前後の発言と楽譜メモから特定し、時刻の直後に `【位置】` の形で入れる。
   書式は `【[B] p.2 / Tenor II】` `【b66〜70 p.13 / S1, S2】` のように、リハーサルマークか小節、ページ、パートの順で、分かるものだけを書く。
   発言に小節番号が出ている時は、区間の頭ではなくその小節を書く
2. 歌詞、発音、楽語、パートの呼び方、リハーサルマークが、音声認識の誤りで楽譜と食い違っているものを楽譜の表記に直す
3. 指示の内容が楽譜と明らかに食い違うもの (別の区間の話になっている、存在しない歌詞があるなど) は、文字起こしを読み直して直す

制約:
- 箇条書きの数、順序、時刻は変えない。新しい指示を足さない。元の文にある内容を削らない
- 位置は、発言 (小節番号、リハーサルマーク、ページ、歌詞、音名、パート名) か、楽譜上その内容が当てはまる箇所が 1 つしか無いことから決まる時だけ付ける。
  練習の流れからの推測では付けない
- 位置が特定できない指示には `【位置】` を付けず、元の文のままにする。「要確認」「おそらく」などの注記も書かない
- 指揮者が言っていないことを楽譜から補わない (音符の説明、楽譜の指示の引用を足さない)。直すのは位置と表記だけ
- 1 項目は元の長さから大きく増やさない
- 出力は箇条書きだけ。前置きや説明は書かない
"""

_TIME = re.compile(r"\[(\d{1,2}):(\d{2}):(\d{2})\]")
_H2 = re.compile(r"^##\s+(.+?)\s*$")
_H3 = re.compile(r"^###\s+(.+?)\s*$")


def seconds(match: re.Match) -> int:
    hours, minutes, secs = (int(g) for g in match.groups())
    return hours * 3600 + minutes * 60 + secs


def _walk(minutes: str):
    """(行, その行が属する曲名) を返す。曲ごとの指示の箇条書き以外は曲名が None。"""
    in_songs = False
    song = None
    for line in minutes.splitlines():
        h3 = _H3.match(line)
        h2 = _H2.match(line)
        if h3:
            song = h3.group(1)
            yield line, None
            continue
        if h2:
            in_songs = h2.group(1) == SONGS_HEADING
            song = None
            yield line, None
            continue
        if in_songs and song and line.startswith("- "):
            yield line, song
            continue
        yield line, None


def song_sections(minutes: str) -> dict[str, list[str]]:
    """{曲名: 箇条書きの行}。"""
    sections: dict[str, list[str]] = {}
    for line, song in _walk(minutes):
        if song:
            sections.setdefault(song, []).append(line)
    return sections


def excerpt(transcript: str, bullets: list[str]) -> str:
    """箇条書きの時刻の範囲 (前後に余白を足す) の発言を抜き出す。"""
    times = [seconds(m) for bullet in bullets if (m := _TIME.search(bullet))]
    if not times:
        return ""
    start, end = min(times) - WINDOW_MARGIN, max(times) + WINDOW_MARGIN
    lines = []
    for line in transcript.splitlines():
        match = _TIME.match(line)
        if match and start <= seconds(match) <= end:
            lines.append(line)
    return "\n".join(lines)


def _timestamp(bullet: str) -> str:
    match = _TIME.search(bullet)
    if not match:
        return ""
    return match.group(0)


def accept(original: list[str], revised: list[str]) -> list[str] | None:
    """照合の結果を採るか決める。数か時刻が変わっていたら全体を捨てる。"""
    if len(revised) != len(original):
        return None
    if [_timestamp(b) for b in revised] != [_timestamp(b) for b in original]:
        return None
    accepted = []
    for old, new in zip(original, revised):
        # 楽譜の説明を書き足して膨らんだ項目は、指揮者の発言から離れているので元に戻す
        if len(new) > len(old) * 2 + 60:
            accepted.append(old)
            continue
        accepted.append(new)
    return accepted


def reconcile_song(song: str, bullets: list[str], transcript: str, memo: str) -> list[str] | None:
    text = gemini.generate(
        (
            f"曲名: {song}\n\n楽譜メモ:\n{memo}\n\n"
            f"箇条書き:\n{chr(10).join(bullets)}\n\n"
            f"文字起こし:\n{excerpt(transcript, bullets)}"
        ),
        system_instruction=SYSTEM_INSTRUCTION,
        temperature=0.2,
        thinking=types.ThinkingLevel.MEDIUM,
    )
    revised = [line for line in text.splitlines() if line.startswith("- ")]
    return accept(bullets, revised)


def apply(minutes: str, revised: dict[str, list[str]]) -> str:
    """曲ごとの箇条書きを、照合後のものに差し替える。"""
    remaining = {song: list(bullets) for song, bullets in revised.items()}
    lines = []
    for line, song in _walk(minutes):
        if song in remaining and remaining[song]:
            lines.append(remaining[song].pop(0))
            continue
        lines.append(line)
    result = "\n".join(lines)
    if minutes.endswith("\n"):
        result += "\n"
    return result


def reconcile_minutes(minutes: str, transcript: str, memos: dict[str, str]) -> str:
    """memos は {曲名: 楽譜メモ}。練習記録の曲名と一致する曲だけ照合する。"""
    revised: dict[str, list[str]] = {}
    for song, bullets in song_sections(minutes).items():
        memo = memos.get(song)
        if memo is None:
            logger.info("楽譜メモが無いので照合しません: %s", song)
            continue
        try:
            result = reconcile_song(song, bullets, transcript, memo)
        except Exception:
            # 照合は上乗せ。失敗しても要約の結果で練習記録は作る
            logger.warning("楽譜との照合に失敗したため、元のまま使います: %s", song, exc_info=True)
            continue
        if result is None:
            logger.warning(
                "照合の結果が箇条書きの数か時刻を変えていたため、元のまま使います: %s", song
            )
            continue
        logger.info("楽譜と照合: %s (%d 項目)", song, len(result))
        revised[song] = result
    if not revised:
        return minutes
    return apply(minutes, revised)
