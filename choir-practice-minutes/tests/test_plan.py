import pytest

from choir_minutes import plan

PLAN = """\
# 午前の練習
09:30 発声
10:00 曲A
11:30 曲B
12:55 -
"""


def test_parse_converts_clock_time_to_elapsed():
    slots = plan.parse(PLAN, duration=4 * 3600, recording_start=plan.parse_clock("9:28:07"))
    assert plan.describe(slots) == (
        "- [00:01:53〜00:31:53] 発声\n- [00:31:53〜02:01:53] 曲A\n- [02:01:53〜03:26:53] 曲B"
    )


def test_parse_clips_to_recording():
    slots = plan.parse("09:00 発声\n10:00 曲A\n", duration=1800, recording_start=9.5 * 3600)
    assert slots == [plan.Slot(start=0.0, end=1800.0, song="発声")]


def test_parse_reads_elapsed_time_without_start():
    slots = plan.parse("0:00 発声\n0:20:30 曲A\n", duration=3600)
    assert slots[1] == plan.Slot(start=1230.0, end=3600.0, song="曲A")


def test_parse_rejects_malformed_line():
    with pytest.raises(ValueError, match="2 行目"):
        plan.parse("09:30 発声\n曲A\n", duration=3600)


def test_songs_are_unique_in_order():
    slots = plan.parse("0:00 曲A\n0:30 曲B\n1:00 曲A\n", duration=7200)
    assert plan.songs(slots) == ["曲A", "曲B"]
