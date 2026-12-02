import io
import zipfile

from choir_minutes import mscz


def chord(pitch: int, tpc: int, lyric: str = "") -> str:
    lyrics = f"<Lyrics><text>{lyric}</text></Lyrics>" if lyric else ""
    return f"<Chord>{lyrics}<Note><pitch>{pitch}</pitch><tpc>{tpc}</tpc></Note></Chord>"


def build_mscz() -> bytes:
    """2 パート 3 小節の小さな楽譜。1 小節目に拍子とテンポ、2 小節目にリハーサルマーク。"""
    soprano = [
        "<TimeSig><sigN>4</sigN><sigD>4</sigD></TimeSig>"
        "<Tempo><tempo>2</tempo></Tempo>" + chord(72, 14, "A"),
        "<RehearsalMark><text>A</text></RehearsalMark>" + chord(74, 16, "ve"),
        chord(70, 12, "Ma"),
    ]
    alto = [chord(67, 15, "A"), "<Rest/>", chord(66, 20, "ri")]

    def staff(measures: list[str]) -> str:
        body = "".join(f"<Measure><voice>{m}</voice></Measure>" for m in measures)
        return f"<Staff>{body}</Staff>"

    score = (
        "<museScore><Score>"
        "<Part><Staff/><Instrument><shortName>S</shortName></Instrument></Part>"
        "<Part><Staff/><Instrument><shortName>A</shortName></Instrument></Part>"
        f"{staff(soprano)}{staff(alto)}"
        "</Score></museScore>"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("sample.mscx", score)
    return buffer.getvalue()


def test_extract_lists_measures_marks_and_pitches():
    text = mscz.extract(build_mscz(), "sample.mscz")
    assert "小節数: 3" in text
    assert "パート (譜表の順): S、A" in text
    assert "- b1: 拍子 4/4" in text
    assert "- b1: テンポ 4分音符=120" in text
    assert "- b2: リハーサルマーク [A]" in text
    assert "- A: b1、b3" in text
    assert "b1 | S: C5 「A」 | A: G4 「A」" in text
    assert "b2 | S: D5 「ve」 | A: 休" in text
    assert "b3 | S: Bb4 「Ma」 | A: F#4 「ri」" in text


def test_ranges_joins_consecutive_measures():
    assert mscz.ranges([1, 2, 3, 7]) == "b1〜3、b7"
    assert mscz.ranges([]) == "なし"
