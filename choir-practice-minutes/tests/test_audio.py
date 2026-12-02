import wave

from choir_minutes import audio


def test_to_original_maps_joined_time_back():
    chunk = audio.Chunk(
        [
            audio.Piece(start=100.0, end=110.0, offset=0.0),
            audio.Piece(start=200.0, end=205.0, offset=10.0),
        ]
    )
    assert chunk.to_original(3.0) == 103.0
    assert chunk.to_original(12.0) == 202.0
    assert chunk.to_original(99.0) == 205.0


def test_pad_and_merge_joins_close_intervals():
    merged = audio.pad_and_merge([(10.0, 12.0), (12.5, 14.0), (30.0, 31.0)], duration=31.1)
    assert merged == [(9.7, 14.3), (29.7, 31.1)]


def test_plan_chunks_splits_at_max_seconds():
    chunks = audio.plan_chunks([(0.0, 50.0), (100.0, 180.0)], max_seconds=100.0)
    assert [c.duration for c in chunks] == [100.0, 30.0]
    assert chunks[0].pieces[1] == audio.Piece(start=100.0, end=150.0, offset=50.0)
    assert chunks[1].pieces[0] == audio.Piece(start=150.0, end=180.0, offset=0.0)


def test_write_pieces_joins_only_selected_samples(tmp_path):
    src = tmp_path / "src.wav"
    with wave.open(str(src), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(10)
        w.writeframes(bytes(range(40)))  # 20 フレーム = 2 秒
    chunk = audio.Chunk(
        [audio.Piece(start=0.0, end=0.5, offset=0.0), audio.Piece(start=1.5, end=2.0, offset=0.5)]
    )
    dest = audio.write_pieces(src, chunk, tmp_path / "dest.wav")
    with wave.open(str(dest), "rb") as r:
        assert r.readframes(r.getnframes()) == bytes(range(10)) + bytes(range(30, 40))
