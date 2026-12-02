from choir_minutes import segmenter


def test_windows_split_long_recording():
    assert segmenter.windows(4000.0) == [(0.0, 1800.0), (1800.0, 3600.0), (3600.0, 4000.0)]


def test_speech_intervals_keep_speech_only():
    labels = [("speech", 0.0, 2.0), ("music", 2.0, 60.0), ("speech", 60.0, 65.0)]
    assert segmenter.speech_intervals(labels) == [(0.0, 2.0), (60.0, 65.0)]
