from choir_minutes import audio, transcribe


def test_build_prompt_has_choir_and_songs_only():
    prompt = transcribe.build_prompt("サンプル合唱団", ["曲A", "曲B"])
    assert prompt == "サンプル合唱団 という合唱団の練習です。 用語: 曲A、曲B"


def test_build_prompt_stops_at_limit():
    prompt = transcribe.build_prompt("合唱団", [f"曲{i:03d}" for i in range(100)])
    assert len(prompt) <= transcribe.PROMPT_MAX_CHARS


def test_is_hallucination():
    assert transcribe.is_hallucination({"text": "ご視聴ありがとうございました"})
    assert transcribe.is_hallucination({"text": "  "})
    assert not transcribe.is_hallucination({"text": "B から歌います"})


def test_segments_to_utterances_restores_time_and_drops_stock_phrases():
    chunk = audio.Chunk([audio.Piece(start=600.0, end=610.0, offset=0.0)])
    segments = [
        {"start": 1.0, "end": 3.0, "text": " B から "},
        {"start": 4.0, "end": 5.0, "text": "ご視聴ありがとうございました"},
    ]
    utterances = transcribe.segments_to_utterances(chunk, segments)
    assert utterances == [transcribe.Utterance(start=601.0, end=603.0, text="B から")]
    assert transcribe.format_transcript(utterances) == "[00:10:01] B から"
