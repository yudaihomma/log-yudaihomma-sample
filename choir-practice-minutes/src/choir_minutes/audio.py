"""録音から話し声の区間だけを切り出し、文字起こし用のチャンクにまとめる。

合唱の練習は大半が歌で、歌の区間を Whisper に送ると、誰も言っていない文で埋まる。
話し声の区間だけをつないで送り、つないだ後の時刻は Chunk.to_original で元の録音の時刻に戻す。
"""

import subprocess
import wave
from dataclasses import dataclass
from pathlib import Path

SAMPLE_RATE = 16000

SPEECH_PAD_SECONDS = 0.3
MERGE_GAP_SECONDS = 1.0
# Groq の 1 リクエストあたりのファイルサイズ上限 (25MB) に対して十分小さく、失敗時の再送単位としても手頃な長さ
MAX_CHUNK_SECONDS = 600.0


@dataclass(frozen=True)
class Piece:
    start: float  # 元の録音での開始
    end: float  # 元の録音での終了
    offset: float  # つないだ後の音声での開始

    @property
    def duration(self) -> float:
        return self.end - self.start


@dataclass
class Chunk:
    pieces: list[Piece]

    @property
    def duration(self) -> float:
        if not self.pieces:
            return 0.0
        last = self.pieces[-1]
        return last.offset + last.duration

    def to_original(self, t: float) -> float:
        """つないだ後の時刻 t を、元の録音の時刻に戻す。"""
        for piece in self.pieces:
            if t < piece.offset + piece.duration:
                return piece.start + max(0.0, t - piece.offset)
        return self.pieces[-1].end


class FFmpegError(RuntimeError):
    pass


def _run(args: list[str]) -> subprocess.CompletedProcess:
    result = subprocess.run(args, capture_output=True, text=True)
    if result.returncode != 0:
        raise FFmpegError(
            f"{args[0]} が終了コード {result.returncode} で失敗しました: {result.stderr[-2000:]}"
        )
    return result


def normalize(src: Path, dest: Path) -> Path:
    """どの形式の録音でも、16kHz モノラルの WAV にする。"""
    _run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-y",
            "-i",
            str(src),
            "-ac",
            "1",
            "-ar",
            str(SAMPLE_RATE),
            "-c:a",
            "pcm_s16le",
            str(dest),
        ]
    )
    return dest


def probe_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / w.getframerate()


def pad_and_merge(
    intervals: list[tuple[float, float]], duration: float
) -> list[tuple[float, float]]:
    """区間の前後に余白を足し、間が短い区間は 1 つにまとめる (発話の頭と語尾が切れないように)。"""
    merged: list[tuple[float, float]] = []
    for start, end in sorted(intervals):
        start = max(0.0, start - SPEECH_PAD_SECONDS)
        end = min(duration, end + SPEECH_PAD_SECONDS)
        if merged and start - merged[-1][1] <= MERGE_GAP_SECONDS:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
            continue
        merged.append((start, end))
    return merged


def plan_chunks(
    intervals: list[tuple[float, float]], max_seconds: float = MAX_CHUNK_SECONDS
) -> list[Chunk]:
    chunks: list[Chunk] = []
    current: list[Piece] = []
    offset = 0.0
    for start, end in intervals:
        # 1 区間だけで上限を超える長い話は分割する
        while end - start > 0:
            room = max_seconds - offset
            if room <= 0:
                chunks.append(Chunk(current))
                current, offset = [], 0.0
                room = max_seconds
            piece_end = min(end, start + room)
            # 累積誤差で start + room == start になると、長さ 0 の Piece を追加し続けて止まらない
            if piece_end <= start:
                chunks.append(Chunk(current))
                current, offset = [], 0.0
                continue
            current.append(Piece(start=start, end=piece_end, offset=offset))
            offset += piece_end - start
            start = piece_end
    if current:
        chunks.append(Chunk(current))
    return chunks


def write_pieces(src: Path, chunk: Chunk, dest: Path) -> Path:
    """src の WAV から chunk の区間だけをサンプル単位で切り出し、つないで dest に書く。

    ffmpeg のフィルタに区間を列挙する方式は、区間が 100 近くになると式の解析に失敗するので Python で切る。
    """
    with wave.open(str(src), "rb") as reader, wave.open(str(dest), "wb") as writer:
        writer.setparams(reader.getparams())
        rate = reader.getframerate()
        total = reader.getnframes()
        for piece in chunk.pieces:
            start = min(total, round(piece.start * rate))
            end = min(total, round(piece.end * rate))
            if end <= start:
                continue
            reader.setpos(start)
            writer.writeframes(reader.readframes(end - start))
    return dest


def encode_flac(src: Path, dest: Path) -> Path:
    # WAV のままだと 10 分で約 19MB になり Groq の上限 (25MB) に近いため FLAC にして送る
    _run(["ffmpeg", "-hide_banner", "-nostdin", "-y", "-i", str(src), "-c:a", "flac", str(dest)])
    return dest


def render_chunk(src: Path, chunk: Chunk, dest: Path) -> Path:
    joined = write_pieces(src, chunk, dest.with_suffix(".wav"))
    encode_flac(joined, dest)
    joined.unlink()
    return dest
