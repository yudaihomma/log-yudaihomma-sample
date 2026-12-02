"""コマンドラインの入り口。

choir-minutes transcribe practice.m4a --workdir out/ --plan plan.txt --start 9:28:07
choir-minutes memo --title 曲A --pdf scores/曲A.pdf --mscz scores/曲A.mscz --out memos/曲A.md
choir-minutes minutes --workdir out/ --plan plan.txt --start 9:28:07 --memos memos/
"""

import argparse
import json
import logging
import sys
from pathlib import Path

from dotenv import load_dotenv

from choir_minutes import audio, plan, segmenter, transcribe

logger = logging.getLogger("choir_minutes")

DEFAULT_CHOIR = "合唱団"


def load_slots(args: argparse.Namespace, duration: float) -> list[plan.Slot]:
    if not args.plan:
        return []
    start = 0.0
    if args.start:
        start = plan.parse_clock(args.start)
    return plan.parse(Path(args.plan).read_text(), duration, start)


def cmd_transcribe(args: argparse.Namespace) -> None:
    workdir = Path(args.workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    wav = audio.normalize(Path(args.audio), workdir / "audio.wav")
    duration = audio.probe_duration(wav)
    logger.info("録音 %.0f 秒", duration)

    labels = segmenter.segment(wav, duration)
    (workdir / "labels.json").write_text(json.dumps(labels))
    intervals = audio.pad_and_merge(segmenter.speech_intervals(labels), duration)
    logger.info("話し声の区間 %d 個", len(intervals))

    slots = load_slots(args, duration)
    prompt = transcribe.build_prompt(args.choir, plan.songs(slots) + args.song)
    utterances = transcribe.transcribe_intervals(wav, intervals, workdir, prompt)
    (workdir / "transcript.txt").write_text(transcribe.format_transcript(utterances) + "\n")
    (workdir / "meta.json").write_text(json.dumps({"duration": duration, "prompt": prompt}))
    logger.info("文字起こし %d 行: %s", len(utterances), workdir / "transcript.txt")


def load_memos(directory: str | None) -> dict[str, str]:
    """memos/曲名.md を {曲名: 楽譜メモ} にする。"""
    if not directory:
        return {}
    return {path.stem: path.read_text() for path in sorted(Path(directory).glob("*.md"))}


def cmd_minutes(args: argparse.Namespace) -> None:
    # 要約と照合で Gemini を使う。google-genai の読み込みに時間がかかるので、使うコマンドでだけ import する
    from choir_minutes import reconcile, summarize

    workdir = Path(args.workdir)
    transcript = (workdir / "transcript.txt").read_text()
    duration = json.loads((workdir / "meta.json").read_text())["duration"]
    slots_text = plan.describe(load_slots(args, duration))

    minutes = summarize.summarize(transcript, args.choir, slots_text)
    (workdir / "minutes_summarized.md").write_text(minutes + "\n")
    memos = load_memos(args.memos)
    if memos:
        minutes = reconcile.reconcile_minutes(minutes, transcript, memos)
    out = workdir / "minutes.md"
    out.write_text(minutes + "\n")
    logger.info("練習記録: %s", out)


def cmd_memo(args: argparse.Namespace) -> None:
    from choir_minutes import mscz, score_memo

    mscz_text = ""
    if args.mscz:
        path = Path(args.mscz)
        mscz_text = mscz.extract(path.read_bytes(), path.name)
    memo = score_memo.generate(Path(args.pdf).read_bytes(), args.title, mscz_text)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(memo)
    logger.info("楽譜メモ: %s (誤りがあれば、このファイルを直してください)", out)


def add_plan_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--plan", help="予定メモのファイル (1 行に「開始時刻 曲名」)")
    parser.add_argument(
        "--start",
        help="録音が始まった時刻 (例: 9:28:07)。予定メモを時計の時刻で書いた時に渡す",
    )
    parser.add_argument("--choir", default=DEFAULT_CHOIR, help="合唱団の名前")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="choir-minutes")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("transcribe", help="歌唱部分を削って文字起こしする")
    p.add_argument("audio", help="練習の録音 (ffmpeg が読める形式)")
    p.add_argument("--workdir", required=True, help="途中のファイルと結果を置くディレクトリ")
    p.add_argument(
        "--song", action="append", default=[], help="Whisper の prompt に足す曲名 (複数指定可)"
    )
    add_plan_options(p)
    p.set_defaults(func=cmd_transcribe)

    p = sub.add_parser("minutes", help="文字起こしから練習記録を作り、楽譜メモと照合する")
    p.add_argument("--workdir", required=True, help="transcribe と同じディレクトリ")
    p.add_argument("--memos", help="楽譜メモのディレクトリ (曲名.md)。無ければ照合しない")
    add_plan_options(p)
    p.set_defaults(func=cmd_minutes)

    p = sub.add_parser("memo", help="楽譜の PDF (と MuseScore のデータ) から楽譜メモを作る")
    p.add_argument("--title", required=True, help="曲名 (練習記録の曲名と同じ表記にする)")
    p.add_argument("--pdf", required=True)
    p.add_argument("--mscz", help="MuseScore のデータ (.mscz)。小節番号の根拠になる")
    p.add_argument("--out", required=True, help="書き出す先 (memos/曲名.md)")
    p.set_defaults(func=cmd_memo)
    return parser


def main(argv: list[str] | None = None) -> None:
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except audio.FFmpegError as e:
        logger.error("%s", e)
        sys.exit(1)


if __name__ == "__main__":
    main()
