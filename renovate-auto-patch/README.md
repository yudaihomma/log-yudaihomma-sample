# renovate-auto-patch

記事「[Renovate を入れて、2 か月たまっていた脆弱性 71 件を一晩で片付ける](https://log.yudaihomma.com/posts/renovate-auto-patch/)」で使っている設定のサンプルです。
private な monorepo で実際に動かしているものから、リポジトリ固有の名前を外しています。

| ファイル | 中身 |
|---|---|
| [renovate.json5](renovate.json5) | Renovate の設定。脆弱性対応は随時、それ以外は週 1 回。major と Python 本体は Dependency Dashboard で承認してから PR を作る |
| [.github/workflows/ci.yaml](.github/workflows/ci.yaml) | 変更のあったツールだけを、1 つの job の中で順に検証する CI |
| [.github/scripts/run_in_dirs.sh](.github/scripts/run_in_dirs.sh) | ci.yaml から呼ぶ。ディレクトリごとにコマンドを回し、途中で落ちても最後まで回す |
| [routine/prompt.md](routine/prompt.md) | 止まった Renovate の PR を毎朝見回る、Claude Code の routine のプロンプト |

## 使い方

この中のファイルは、どれもリポジトリのルートに置いて使います。このディレクトリに置いたままでは動きません。

### Renovate

1. [Renovate の GitHub App](https://github.com/apps/renovate) を入れる
2. renovate.json5 をリポジトリのルートに置く
3. GitHub の Settings で Dependabot alerts を有効にする (vulnerabilityAlerts は、この alert を読んで PR を出す)

branch protection が無いリポジトリを前提に、platformAutomerge を false にして Renovate 自身に CI を待たせています。
branch protection で CI を必須にしているなら、true (既定) のままで構いません。

### CI

ci.yaml の paths-filter の filter 名を、自分のリポジトリのツールのディレクトリ名に書き換えてください。
filter 名がそのまま run_in_dirs.sh に渡り、各ディレクトリに cd してコマンドを実行します。

```bash
# run_in_dirs.sh のテスト
tests/test_run_in_dirs.sh
```

### Claude Code の routine

[claude.ai/code/routines](https://claude.ai/code/routines) で routine を作り、routine/prompt.md の OWNER/REPO を自分のリポジトリに置き換えて、プロンプトに貼ります。

- 対象のリポジトリ: 見回るリポジトリ
- 予定: 毎日 (記事では cron `30 0 * * *`、日本時間の 9:30)
- 環境変数: `DISCORD_WEBHOOK_URL` に Discord の webhook の URL

プロンプトは、merge してよい PR を「major でない」「Python 本体の更新でない」「infra/ と .github/ を触っていない」「CI が通っている」に絞っています。
自分のリポジトリの運用に合わせて書き換えてください。
