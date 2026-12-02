"""MuseScore の .mscz から、楽譜メモの裏付けに使う構造をテキストにする。

音取り用に打ち込んだデータから、小節番号とリハーサルマークの位置、各パートの音と歌詞が取れる。
Gemini は楽譜の画像から小節を数えると 1 小節ずれることがあるので、数えなくて済むようにこのデータを渡す。
.mscz は zip で、中の .mscx (XML) を読む。
"""

import io
import xml.etree.ElementTree as ET
import zipfile

# tpc (五度圏上の位置) の並び。13=F, 14=C, ... 19=B で、7 ごとに ♯ / ♭ が 1 つ付く
_STEPS = "FCGDAEB"


def pitch_name(note: ET.Element) -> str:
    tpc = int(note.findtext("tpc"))
    accidental = (tpc + 1) // 7 - 2
    mark = "#" * accidental
    if accidental < 0:
        mark = "b" * -accidental
    octave = int(note.findtext("pitch")) // 12 - 1
    return f"{_STEPS[(tpc + 1) % 7]}{mark}{octave}"


def continues_tie(note: ET.Element) -> bool:
    for spanner in note.findall("Spanner"):
        if spanner.get("type") == "Tie" and spanner.find("prev") is not None:
            return True
    return False


def ranges(numbers: list[int]) -> str:
    """[1, 2, 3, 7] → "b1〜3、b7"。"""
    if not numbers:
        return "なし"
    spans = []
    start = prev = numbers[0]
    for number in numbers[1:]:
        if number != prev + 1:
            spans.append((start, prev))
            start = number
        prev = number
    spans.append((start, prev))
    parts = []
    for first, last in spans:
        if first == last:
            parts.append(f"b{first}")
            continue
        parts.append(f"b{first}〜{last}")
    return "、".join(parts)


def measure_labels(measures: list[ET.Element]) -> list[str]:
    """小節ごとの呼び名。印刷される小節番号に合わせる。

    弱起の小節や途中で分けた小節は「小節数から除外」(`<irregular>`) になっていて番号が付かない。これを数えると、
    それ以降の番号が印刷譜より 1 つずつ大きくなる。`<noOffset>` は「小節番号に加算」の設定。
    """
    labels = []
    number = 0
    for measure in measures:
        number += int(measure.findtext("noOffset") or 0)
        if measure.find("irregular") is not None:
            label = f"b{number}の次 (番号なし)"
            if number == 0:
                label = "弱起 (番号なし)"
            labels.append(label)
            continue
        number += 1
        labels.append(f"b{number}")
    return labels


def numbered(labels: list[str], flags: list[bool]) -> list[int]:
    """flags が立っている小節のうち、番号の付いた小節の番号。"""
    return [int(label[1:]) for label, on in zip(labels, flags) if on and label[1:].isdigit()]


def load_score(data: bytes) -> ET.Element:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        name = next(n for n in archive.namelist() if n.endswith(".mscx"))
        score = ET.fromstring(archive.read(name)).find("Score")
    if score is None:
        raise ValueError(".mscx に Score がありません")
    return score


def staff_names(score: ET.Element) -> list[str]:
    names = []
    for part in score.findall("Part"):
        label = part.findtext("Instrument/shortName") or part.findtext("Instrument/longName")
        staves = part.findall("Staff")
        for index in range(len(staves)):
            # 音源用のデータではパート名が空のことがある。段の順で呼ぶ
            name = label or f"譜表{len(names) + 1}"
            if label and len(staves) > 1:
                name = f"{label} ({index + 1})"
            names.append(name)
    return names


def _measure_content(measure: ET.Element) -> tuple[list[str], bool, list[str]]:
    """(音名の並び, 音が鳴っているか, 歌詞)。"""
    pitches: list[str] = []
    lyrics: list[str] = []
    sounding = False
    for chord in measure.iter("Chord"):
        if chord.find("acciaccatura") is not None or chord.find("appoggiatura") is not None:
            continue
        sounding = True
        started = "+".join(pitch_name(n) for n in chord.findall("Note") if not continues_tie(n))
        if started and (not pitches or pitches[-1] != started):
            pitches.append(started)
        lyrics.extend(text for lyric in chord.findall("Lyrics") if (text := lyric.findtext("text")))
    return pitches, sounding, lyrics


def _cell(content: tuple[list[str], bool, list[str]]) -> str:
    pitches, sounding, lyrics = content
    text = "休"
    if sounding:
        text = "〃"
    if pitches:
        text = " ".join(pitches)
    if lyrics:
        text += f" 「{' '.join(lyrics)}」"
    return text


def extract(data: bytes, filename: str = "") -> str:
    score = load_score(data)
    names = staff_names(score)
    staves = score.findall("Staff")
    if not staves:
        raise ValueError(".mscx に譜表がありません")
    first = staves[0].findall("Measure")
    labels = measure_labels(first)
    counted = sum(1 for label in labels if label[1:].isdigit())

    lines = []
    if filename:
        lines.append(f"ファイル: {filename}")
    size = f"小節数: {counted}"
    if counted != len(labels):
        size += f" (ほかに番号の付かない小節が {len(labels) - counted} つ)"
    lines += [size, f"パート (譜表の順): {'、'.join(names)}", ""]
    lines.append("拍子・テンポ・リハーサルマーク:")
    for label, measure in zip(labels, first):
        for sig in measure.iter("TimeSig"):
            lines.append(f"- {label}: 拍子 {sig.findtext('sigN')}/{sig.findtext('sigD')}")
        for tempo in measure.iter("Tempo"):
            lines.append(f"- {label}: テンポ 4分音符={float(tempo.findtext('tempo')) * 60:.0f}")
        for mark in measure.iter("RehearsalMark"):
            lines.append(f"- {label}: リハーサルマーク [{mark.findtext('text')}]")

    contents = [[_measure_content(m) for m in staff.findall("Measure")] for staff in staves]
    lines += ["", "各パートが音を出している小節:"]
    for name, per_measure in zip(names, contents):
        sounding = numbered(labels, [on for _, on, _ in per_measure])
        lines.append(f"- {name}: {ranges(sounding)}")

    lines += [
        "",
        "小節ごとの音 (音名は英語式。同じ音の繰り返しとタイの続きは省略。"
        "「〃」は前の小節から伸ばしたまま、「休」は休み):",
    ]
    for index, label in enumerate(labels):
        cells = [
            f"{name}: {_cell(per_measure[index])}"
            for name, per_measure in zip(names, contents)
            if index < len(per_measure)
        ]
        lines.append(f"{label} | " + " | ".join(cells))
    return "\n".join(lines) + "\n"
