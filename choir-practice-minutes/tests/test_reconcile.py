from choir_minutes import reconcile

MINUTES = """\
## 概要
曲A と曲B を練習した。

## 曲ごとの指示・注意点
### 曲A
- [00:10:00] 入りを揃える
- [00:12:30] ここの子音を早めに
### 曲B
- [01:00:00] 和音を聴く

## 全体への指示
- [00:05:00] 姿勢
"""


def test_song_sections_collects_bullets_per_song():
    assert reconcile.song_sections(MINUTES) == {
        "曲A": ["- [00:10:00] 入りを揃える", "- [00:12:30] ここの子音を早めに"],
        "曲B": ["- [01:00:00] 和音を聴く"],
    }


def test_excerpt_takes_lines_around_bullets():
    transcript = "[00:04:00] 前\n[00:06:00] じゃあ A から\n[00:13:00] 子音\n[00:20:00] 後"
    assert reconcile.excerpt(transcript, ["- [00:10:00] x", "- [00:12:30] y"]) == (
        "[00:06:00] じゃあ A から\n[00:13:00] 子音"
    )


def test_accept_rejects_changed_count_or_time():
    original = ["- [00:10:00] 入り", "- [00:12:30] 子音"]
    assert reconcile.accept(original, original[:1]) is None
    assert reconcile.accept(original, ["- [00:10:00] 入り", "- [00:12:31] 子音"]) is None


def test_accept_reverts_bloated_item():
    original = ["- [00:10:00] 入り"]
    bloated = ["- [00:10:00]【[A] b1】入り" + "。楽譜の説明" * 30]
    assert reconcile.accept(original, bloated) == original


def test_reconcile_minutes_replaces_only_songs_with_memo(monkeypatch):
    def fake(song, bullets, transcript, memo):
        return [b.replace("] ", "]【[A] b1】", 1) for b in bullets]

    monkeypatch.setattr(reconcile, "reconcile_song", fake)
    result = reconcile.reconcile_minutes(MINUTES, "", {"曲A": "メモ"})
    assert "- [00:10:00]【[A] b1】入りを揃える" in result
    assert "- [01:00:00] 和音を聴く" in result
    assert "- [00:05:00] 姿勢" in result


def test_reconcile_minutes_keeps_original_on_error(monkeypatch):
    def broken(song, bullets, transcript, memo):
        raise RuntimeError("API error")

    monkeypatch.setattr(reconcile, "reconcile_song", broken)
    assert reconcile.reconcile_minutes(MINUTES, "", {"曲A": "メモ"}) == MINUTES
