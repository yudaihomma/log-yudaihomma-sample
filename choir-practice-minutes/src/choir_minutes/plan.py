"""予定メモ (何時ごろからどの曲をやるか) を読み、録音の経過時間に直す。

歌唱部分を削ると、何の曲を練習していたかの手がかりも消える。「じゃあ B から」と言われても、
何の曲の B か分からない。予定メモを経過時間に直して要約に渡し、曲を決める手がかりにする。

予定メモのファイルは 1 行に「開始時刻 曲名」を書く。各行は次の行の開始時刻まで続き、最後の行は録音の終わりまで続く。
曲名を「-」にした行は、その時刻で予定メモが終わることを表す。「#」から始まる行と空行は読み飛ばす。

    09:30 発声
    10:00 曲A
    11:30 曲B
    12:55 -
"""

import re
from dataclasses import dataclass

from choir_minutes.transcribe import format_timestamp

END_MARK = "-"
_LINE = re.compile(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?\s+(.+?)\s*$")


@dataclass(frozen=True)
class Slot:
    start: float  # 録音の経過時間 (秒)
    end: float
    song: str


def parse_time(hours: str, minutes: str, seconds: str | None) -> float:
    return int(hours) * 3600 + int(minutes) * 60 + int(seconds or 0)


def parse_clock(text: str) -> float:
    """「9:28:07」「09:28」を 0 時からの秒にする。"""
    match = re.fullmatch(r"(\d{1,2}):(\d{2})(?::(\d{2}))?", text.strip())
    if not match:
        raise ValueError(f"時刻の形式が違います (例: 9:28:07): {text}")
    return parse_time(*match.groups())


def parse(text: str, duration: float, recording_start: float = 0.0) -> list[Slot]:
    """予定メモを経過時間の Slot にする。

    recording_start は録音が始まった時刻 (0 時からの秒)。予定メモを時計の時刻で書いた時に渡す。
    0 なら、予定メモの時刻を録音の経過時間として読む。
    """
    entries: list[tuple[float, str]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = _LINE.match(line)
        if not match:
            raise ValueError(f"{number} 行目の形式が違います (例: 10:00 曲名): {line}")
        hours, minutes, seconds, song = match.groups()
        entries.append((parse_time(hours, minutes, seconds) - recording_start, song))

    slots = []
    for index, (start, song) in enumerate(entries):
        if song == END_MARK:
            continue
        end = duration
        if index + 1 < len(entries):
            end = entries[index + 1][0]
        start, end = max(0.0, start), min(duration, end)
        if end <= start:
            continue
        slots.append(Slot(start=start, end=end, song=song))
    return slots


def songs(slots: list[Slot]) -> list[str]:
    """予定メモに出てくる曲名を、出てきた順に重複なく。"""
    names: list[str] = []
    for slot in slots:
        if slot.song not in names:
            names.append(slot.song)
    return names


def describe(slots: list[Slot]) -> str:
    """要約に渡す時間帯ごとの曲目。時刻は文字起こしと同じ経過時間にそろえる。"""
    return "\n".join(
        f"- [{format_timestamp(s.start)}〜{format_timestamp(s.end)}] {s.song}" for s in slots
    )
