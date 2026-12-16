# Semantic Catalog vs Agent Skills

企業固有の業務知識を AI エージェントにどう渡すか（DBスキーマのみ、プロンプト、Agent Skills、ScalarDB Analytics Labs の Semantic Catalog、Skills＋Catalog）を比べる、再現可能な検証プロジェクトです。架空の小売企業「みなとマート」のデータを使います。

- 調査結果（製品の入手方法、インターフェース、ブロッカー）：[docs/feasibility.md](docs/feasibility.md)
- 要件と計測項目：[docs/requirements.md](docs/requirements.md)
- 構成図：[docs/architecture.md](docs/architecture.md)
- 業務マニュアル（v1・v2 の定義の正本）：[docs/business-manual.md](docs/business-manual.md)
- 制約・未解決事項：[docs/constraints-and-open-issues.md](docs/constraints-and-open-issues.md)
- 記事の構成：[article/outline.md](article/outline.md)

## 状態

| 項目 | 状態 |
|---|---|
| A・B・C と共通ハーネス | 実装済み |
| D・E | ハーネスと知識（用語集・Skill）は用意済み。Semantic Catalog の構築と人のレビューは未実施（[feasibility.md](docs/feasibility.md) のブロッカー B1） |
| 本試行（750件）・変更試験 | 未実施。`results/` には列定義とヘッダーだけがある |

## 必要なもの

- macOS arm64（Linux の場合は `LABS_PLATFORM=linux_arm64` などを指定する）
- Docker 29 と Docker Compose
- uv 0.9（Python 3.12 は uv が用意する）
- `gh` CLI と `jq`
- `claude` CLI（2.1.347 で確認）。モデルは `config/experiment.toml` で固定する
- ディスクの空き 2GB 以上（Labs の配布物、JDK 25、DB イメージ）

## スモークテスト（claude を呼ばない）

```console
uv sync
scripts/smoke_test.sh          # .env 生成 → シード → 正解 → 知識生成 → DB 起動 → 検査 → Labs 経路 → 採点器
scripts/smoke_test.sh --down   # DB を止める
```

`exec format error` で mysql:8.4 が起動しない場合は、イメージが壊れています（ディスク満杯のあとに起きます）。`docker image rm mysql:8.4` で削除してから、pull し直してください。

## D・E の準備（人の作業。工数を results/effort_log.csv に記録する）

```console
scripts/labs_setup.sh semantic v1
export SCALARDB_ANALYTICS_WORKSPACE="$PWD/.tools/workspaces/semantic"; source scripts/labs_env.sh
claude --plugin-dir "$SEMCAT_LABS_HOME/plugins/scalardb-analytics"
#   /scalardb-analytics:build  → semantics owner としてレビューに答える
#   /scalardb-analytics:status → review が空で、created・running のタスクがなくなるまで続ける
uv run python scripts/catalog_snapshot.py --label after-build-v1
```

## 本試行

```console
docker compose up -d --wait && scripts/labs_setup.sh plain
uv run python scripts/run_trials.py --methods A,B,C,D,E --trials 5 --rule-version v1
uv run python evaluation/summarize.py results/runs/<run_id>/results.csv --out results/runs/<run_id>/summary.json
```

D・E の構築前に A〜C だけを回す場合は `--methods A,B,C` を指定します。変更試験は、v2 の知識を反映して（D・E は `scripts/labs_setup.sh semantic v2` と再レビュー）`--rule-version v2` で実行します。

## ディレクトリ構成

```text
config/            実験条件（experiment.toml）、ライセンス設定のテンプレート
datasets/          スキーマ（postgres/ mysql/）、シード生成器、質問 30問
docs/              調査、要件、構成、業務マニュアル、制約
evaluation/        参照実装、参照SQL、正解（v1/v2）、採点器、集計、採点器の確認用サンプル
implementations/   方式 A〜E（共通プロンプト、Skill の雛形、生成した知識）
scripts/           生成、Labs の取得・設定、ツールラッパー、ランナー、スモーク、工数差分
results/           列定義、ヘッダー、smoke/（スモークの記録。本試行の結果ではない）
```

秘密情報（`.env`、ワークスペース、`*.local.properties`）は gitignore 済みです。

## 公開用のコピーを作る

```console
scripts/export-public.sh            # ../_public/<プロジェクト名>/ に出力
```

`.gitignore` の対象（ライセンスキー、`.env`、生成物など）を除いてコピーします。コピーの中では、ローカルの絶対パスとユーザー名を `<repo>`・`<workspace>`・`~`・`user` に置き換えます。ユーザー名やライセンス情報が残っていると失敗します。元のファイルは変更しません。公開（`git init` と push）は、この出力先で行ってください。
