"""話し声の区間を Groq の Whisper で文字起こしし、元の録音の時刻に戻す。"""

import logging
import os
import time
from dataclasses import dataclass
from pathlib import Path

import requests

from choir_minutes import audio

logger = logging.getLogger(__name__)

GROQ_TRANSCRIPTION_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
MAX_ATTEMPTS = 6
# 無料枠の上限 (音声秒/時) に当たると数分単位の待ちを指示されることがある
MAX_RETRY_WAIT_SECONDS = 300.0
# Whisper の prompt には上限がある (224 トークン)。日本語と曲名が混ざる前提で控えめにする
PROMPT_MAX_CHARS = 180

# 息継ぎや拍手の短い区間に対して Whisper が定型文を生成することがある
HALLUCINATION_PHRASES = (
    "ご視聴ありがとうございました",
    "チャンネル登録",
    "最後までご視聴",
    "おやすみなさい",
    "字幕",
)


@dataclass(frozen=True)
class Utterance:
    start: float
    end: float
    text: str


def build_prompt(choir: str, songs: list[str]) -> str:
    """Whisper に渡す文脈。合唱団の名前と曲名だけにする。

    人名などの用語を入れると、拍手や雑音の区間でその語だけの文が繰り返し生成される。
    """
    prompt = f"{choir} という合唱団の練習です。"
    base = prompt
    for song in songs:
        candidate = f"{prompt}{'、' if prompt != base else ' 用語: '}{song}"
        if len(candidate) > PROMPT_MAX_CHARS:
            break
        prompt = candidate
    return prompt


def is_hallucination(segment: dict) -> bool:
    text = segment.get("text", "").strip()
    if not text:
        return True
    if segment.get("no_speech_prob", 0.0) > 0.6 and segment.get("avg_logprob", 0.0) < -0.8:
        return True
    return any(phrase in text for phrase in HALLUCINATION_PHRASES) and len(text) <= 30


def _retry_wait(response: requests.Response | None, attempt: int) -> float:
    if response is not None:
        retry_after = response.headers.get("retry-after")
        if retry_after:
            try:
                return min(float(retry_after) + 1.0, MAX_RETRY_WAIT_SECONDS)
            except ValueError:
                pass
    return min(2.0**attempt, MAX_RETRY_WAIT_SECONDS)


def request_transcription(path: Path, prompt: str) -> dict:
    api_key = os.environ["GROQ_API_KEY"]
    model = os.environ.get("WHISPER_MODEL", "whisper-large-v3")
    last_error: Exception | None = None
    for attempt in range(MAX_ATTEMPTS):
        response = None
        try:
            with path.open("rb") as f:
                response = requests.post(
                    GROQ_TRANSCRIPTION_URL,
                    headers={"Authorization": f"Bearer {api_key}"},
                    files={"file": (path.name, f, "audio/flac")},
                    data={
                        "model": model,
                        "language": "ja",
                        "response_format": "verbose_json",
                        "temperature": "0",
                        "prompt": prompt,
                    },
                    timeout=300,
                )
            if response.status_code == 429 or response.status_code >= 500:
                last_error = RuntimeError(f"Groq API {response.status_code}: {response.text[:200]}")
            else:
                response.raise_for_status()
                return response.json()
        except (requests.ConnectionError, requests.Timeout) as e:
            last_error = e

        wait = _retry_wait(response, attempt)
        logger.warning(
            "Groq の呼び出しに失敗したため %.0f 秒後に再試行します: %s", wait, last_error
        )
        time.sleep(wait)
    raise RuntimeError(f"Groq の文字起こしに {MAX_ATTEMPTS} 回失敗しました") from last_error


def segments_to_utterances(chunk: audio.Chunk, segments: list[dict]) -> list[Utterance]:
    utterances = []
    for segment in segments:
        if is_hallucination(segment):
            continue
        utterances.append(
            Utterance(
                start=chunk.to_original(float(segment["start"])),
                end=chunk.to_original(float(segment["end"])),
                text=segment["text"].strip(),
            )
        )
    return utterances


def transcribe_intervals(
    wav: Path, intervals: list[tuple[float, float]], workdir: Path, prompt: str
) -> list[Utterance]:
    chunks = audio.plan_chunks(intervals)
    logger.info("話し声 %.0f 秒を %d チャンクで送信", sum(c.duration for c in chunks), len(chunks))
    utterances = []
    for index, chunk in enumerate(chunks):
        chunk_path = audio.render_chunk(wav, chunk, workdir / f"chunk-{index}.flac")
        result = request_transcription(chunk_path, prompt)
        chunk_path.unlink()
        utterances.extend(segments_to_utterances(chunk, result.get("segments", [])))
    return sorted(utterances, key=lambda u: u.start)


def format_timestamp(seconds: float) -> str:
    total = int(seconds)
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def format_transcript(utterances: list[Utterance]) -> str:
    return "\n".join(f"[{format_timestamp(u.start)}] {u.text}" for u in utterances)
