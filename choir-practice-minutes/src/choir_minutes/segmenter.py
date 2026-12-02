"""inaSpeechSegmenter で録音を speech / music / noise / noEnergy の区間に分ける。

合唱は「声」なので、無音検出では歌も発話として残る。放送音声向けの分類モデルなら、
合唱の歌声は music に分かれる。
"""

import contextlib
import sys
from pathlib import Path

SPEECH_LABEL = "speech"
# inaSpeechSegmenter は渡した範囲の特徴量を一度にメモリに載せる。4 時間の録音を丸ごと渡すと
# メモリ 4GB では足りなかったため、この長さずつ区切って処理する
WINDOW_SECONDS = 1800.0

Label = tuple[str, float, float]


def speech_intervals(labels: list[Label]) -> list[tuple[float, float]]:
    return [(float(start), float(end)) for label, start, end in labels if label == SPEECH_LABEL]


def windows(duration: float, size: float = WINDOW_SECONDS) -> list[tuple[float, float]]:
    result = []
    start = 0.0
    while start < duration:
        end = min(duration, start + size)
        result.append((start, end))
        start = end
    return result


def segment(wav: Path, duration: float) -> list[Label]:
    # TensorFlow の読み込みに数秒かかり、テストでは使わないため、使う時だけ import する
    from inaSpeechSegmenter import Segmenter

    segmenter = Segmenter(vad_engine="smn", detect_gender=False)
    labels: list[Label] = []
    for start, end in windows(duration):
        # Keras の推論が進捗を標準出力に書くため stderr に逃がす
        with contextlib.redirect_stdout(sys.stderr):
            found = segmenter(str(wav), start_sec=start, stop_sec=end)
        labels.extend((label, float(s), float(e)) for label, s, e in found)
    return labels
