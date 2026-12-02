# choir-practice-minutes

合唱練習の録音から、練習記録 (指揮者の指示を曲ごと・時刻つきでまとめたもの) を作るサンプルです。
記事「[歌っている時間を捨てる — 合唱練習の音源から練習記録を作る](https://log.yudaihomma.com/posts/choir-practice-minutes/)」の処理を、手元で一通り動かせる形にしています。

1. 録音から歌の区間を捨てる ([inaSpeechSegmenter](https://github.com/ina-foss/inaSpeechSegmenter) で話し声と音楽に分ける)
2. 話し声の区間をつないで Whisper (Groq) で文字起こしし、時刻を元の録音に戻す
3. 練習の予定 (何時ごろからどの曲か) と一緒に Gemini に渡し、練習記録にする
4. 曲ごとの楽譜メモと突き合わせ、指示に楽譜上の位置 (`【[B] b11〜14 p.2 / Tenor II】`) を添える

録音・楽譜・音取りデータは同梱していません。自分のデータを用意して使ってください。

## 必要なもの

- Python 3.12 以上と [uv](https://docs.astral.sh/uv/)
- ffmpeg
- [Groq](https://console.groq.com/) の API キー (Whisper の文字起こし)
- Gemini の API キー、または Vertex AI を使える Google Cloud のプロジェクト

```bash
uv sync
cp .env.example .env  # キーを書く
```

inaSpeechSegmenter のモデルは、初回の実行時にダウンロードされます。TensorFlow を含むので、依存の合計は数 GB になります。

> [!WARNING]
> Gemini API の無料枠では、入力と応答が Google の製品改善に使われ、人が確認することもあります。
> 練習の録音には団員の名前や、個人への歌の指摘が入ります。有料枠か Vertex AI を使ってください。

## 使い方

### 1. 文字起こし

```bash
uv run choir-minutes transcribe practice.m4a --workdir out/ --plan plan.txt --start 9:28:07 --choir サンプル合唱団
```

`out/` に次のファイルができます。

| ファイル | 中身 |
|---|---|
| `audio.wav` | 16kHz モノラルにした録音 |
| `labels.json` | 区間検出の結果 (`speech` / `music` / `noise` / `noEnergy` と開始・終了の秒) |
| `transcript.txt` | 話し声の文字起こし。時刻は録音の経過時間 |
| `meta.json` | 録音の長さと、Whisper に渡したプロンプト |

Whisper のプロンプトは、合唱団の名前と曲名だけにしています。団員の名前などの用語を入れると、拍手や雑音の区間でその語だけの文が繰り返し出ます。

### 2. 練習の予定

何時ごろからどの曲をやるかを、1 行に「開始時刻 曲名」で書きます。各行は次の行の開始時刻まで続き、`-` の行で終わります。

```text
# plan.txt
09:30 発声
10:00 曲A
11:30 曲B
12:55 -
```

`--start` に録音が始まった時刻を渡すと、時計の時刻を録音の経過時間に直します。`--start` を省くと、予定の時刻を経過時間 (`0:31:53` など) として読みます。予定は省いても動きますが、歌の区間を捨てると曲名の手がかりがほとんど残らないので、どの曲の指示かを取り違えやすくなります。

### 3. 楽譜メモ (省略可)

楽譜の PDF と、あれば MuseScore のデータ (`.mscz`) から、曲ごとの楽譜メモを作ります。

```bash
uv run choir-minutes memo --title 曲A --pdf scores/曲A.pdf --mscz scores/曲A.mscz --out memos/曲A.md
```

- ファイル名は、練習記録の曲名 (予定に書いた曲名) と同じにしてください。照合はファイル名で曲を探します
- 小節番号は `.mscz` からプログラムで数えます。Gemini に楽譜の画像から小節を数えさせると、ずれることがあるためです
- メモは間違えることがあります。読んで直してから使ってください。直したメモは次の実行から効きます

### 4. 練習記録

```bash
uv run choir-minutes minutes --workdir out/ --plan plan.txt --start 9:28:07 --memos memos/ --choir サンプル合唱団
```

`out/minutes_summarized.md` が要約しただけの記録、`out/minutes.md` が楽譜メモと照合した後の記録です。
照合は上乗せなので、楽譜メモが無い曲や照合に失敗した曲は、要約の結果をそのまま使います。

## 環境変数

| 名前 | 用途 |
|---|---|
| `GROQ_API_KEY` | Groq の API キー |
| `GEMINI_API_KEY` | Gemini API のキー (Vertex AI を使うなら不要) |
| `GOOGLE_GENAI_USE_VERTEXAI` / `GOOGLE_CLOUD_PROJECT` / `GOOGLE_CLOUD_LOCATION` | Vertex AI を使う時に設定する |
| `GEMINI_MODEL` | 使う Gemini のモデル (既定は `gemini-3.8-flash`) |
| `WHISPER_MODEL` | Groq の Whisper のモデル (既定は `whisper-large-v3`) |

## 制限

- 4 時間の録音で、区間検出のピークのメモリは 2GB 強です。30 分ずつ区切って処理しています
- 区間検出は CPU で動かします。Apple Silicon の Mac で、30 分の録音に約 1 分かかりました
- `.mscz` の「小節数から除外」「小節番号に加算」の設定 (弱起の小節など) は反映するように書いていますが、この設定を持つ実ファイルでは確かめていません
- 手がかりの少ない指示 (発言に小節番号やリハーサルマークが出ていないもの) は、実行ごとに位置が付いたり付かなかったりします

## テスト

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

テストは Groq と Gemini を呼びません。MuseScore のデータは、テストの中で数小節の楽譜を組み立てて使います。
