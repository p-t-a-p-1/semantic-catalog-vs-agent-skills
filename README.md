# Semantic Catalog vs Agent Skills

AI の分析エージェントに会社固有の業務知識をどう渡すと、データ分析の答えが正しくなるのか。それを測るための検証用リポジトリです。架空の小売企業「みなとマート」の EC（PostgreSQL）と店舗（MySQL）のデータに対して、Claude Code（`claude -p`）に30問の分析質問を解かせ、知識の渡し方を変えた5つの方式（A〜E）で正答数・時間・トークン量を比べます。正解データはエージェントとは別に計算してあり、採点は自動で行います。

結果の要点（モデルは Claude Haiku 5.5、30問を各方式1回ずつ解いた少数試行です）:

- 業務知識を渡さない A は、30問中 23〜24問を誤答しました。SQL は動きますが、「売上」などの社内定義を知らないためです。
- 知識をシステムプロンプトで渡す B と Agent Skills で渡す C は、どちらも 28〜30問で正答か適切な確認になり、大きな差はありませんでした。
- 業務ルールを変えた試験（正解が変わる10問）では、v2 の知識を渡した C が10問、B が8問、A が1問を正答しました。

D（Semantic Catalog）と E（Skills＋Catalog）は**まだ実行していません**。Catalog の構築と人のレビューが済んでいないためです（手順は「D・E を試すには」の章）。

![業務ルール変更で答えが変わる10問の正答数（v1 と v2）](results/figures/change_test.png)

![v1 の方式別の判定内訳](results/runs/pilot-haiku-abc-v1-r2/figures/outcomes.png)

初めて読む人は「用語の説明」から「クイックスタート」までを順に読んでください。それより後の章は、必要になったときに引けば足ります。

## 用語の説明

| 用語 | 意味 |
|---|---|
| 業務知識 | 会社ごとに決まっている数え方のルール。たとえば、みなとマートの「売上」は税抜・返品控除後で、EC は出荷日で計上します。スキーマ（テーブルと列の定義）を見てもわかりません。正本は [docs/business-manual.md](docs/business-manual.md) です。 |
| Text-to-SQL | 自然文の質問を AI が SQL に直して実行し、答えを返すこと。この検証のエージェントがしていることです。 |
| システムプロンプト | 会話の最初にモデルへ渡す指示文。方式 B は業務知識をここに全文入れます（`claude -p --append-system-prompt`）。 |
| Agent Skills / SKILL.md | 手順や知識をディレクトリにまとめてエージェントに渡す仕組み。中心になるファイルが `SKILL.md` です。エージェントは最初に名前と説明だけを読み、使うと決めたときに本文を読みます。方式 C・E が使います。 |
| ScalarDB Analytics Labs | Scalar 社が Apache-2.0 で公開している CLI（`scalardb-analytics`）。PostgreSQL と MySQL をまたいだ SELECT を1文で実行でき、Semantic Catalog も持ちます。全方式の SQL はこの CLI を通ります。Java 25 で動きます。 |
| Physical Catalog | Labs が持つ、テーブル・列・型などの物理情報。A〜C 用のワークスペース `plain` はこれだけを持ちます。 |
| Semantic Catalog | Labs が持つ、データの意味（用語、指標の計算規則、ID の対応など）。AI が候補を作り、人が確定します。方式 D・E 用のワークスペース `semantic` で作ります。 |
| semantics owner | Semantic Catalog の候補を確定する役割の人。D・E の準備では、この役を人が担います。 |
| v1 / v2 ルール | v1 は元の業務定義。v2 は「返品」と「優良顧客」の定義を差し替えたものです（[business-manual.md の4章](docs/business-manual.md)）。ルールが変わったときに各方式がついてこられるかを見るのが「変更試験」です。 |
| 正解データ | 業務マニュアルの定義どおりに、生成した CSV から直接計算した答え。`evaluation/ground_truth/v1.json`・`v2.json` にあります。エージェントの作業場所からは見えません。 |
| 採点 | `evaluation/score.py` が回答 JSON と正解を突き合わせ、試行ごとに outcome（正答・誤答など）を付けます（[結果の見方](#結果の見方)）。 |

## 全体の仕組み

```mermaid
flowchart LR
  MAN["業務マニュアル<br/>docs/business-manual.md"] -->|build_materials.py| K["方式ごとの知識<br/>B: プロンプト / C・E: Skill / D・E: 用語集"]
  Q["質問30問<br/>datasets/questions"] --> R["run_trials.py<br/>1試行ごとに新しい claude -p"]
  K --> R
  R --> CL["claude -p<br/>（モデルは config/experiment.toml）"]
  CL -->|SELECT のみ| LABS["Analytics Labs CLI<br/>Query Engine"]
  LABS --> PG[("PostgreSQL :25432<br/>EC・会員")]
  LABS --> MY[("MySQL :23306<br/>店舗・商品")]
  LABS -.->|D・E のみ| SC["Semantic Catalog<br/>（人がレビューして確定）"]
  CL -->|answers.jsonl| SCORE["score.py"]
  GT["正解データ<br/>evaluation/ground_truth"] --> SCORE
  SCORE --> RES["results/runs/&lt;run_id&gt;/results.csv"]
```

DB は Docker Compose で起動し、エージェントは読み取り専用ユーザーで接続します。SQL は1文の SELECT だけが通り、30秒・200行の上限があります。詳しい構成図は [docs/architecture.md](docs/architecture.md) にあります。

## 5つの方式

全方式で、モデル・組み込みツール・SQL の経路は同じです。変えるのは業務知識の置き場所だけです。

| 方式 | エージェントに渡すもの | 今回実行したか |
|---|---|---|
| A | スキーマ（`schema.md`）だけ | 実行した |
| B | スキーマ＋システムプロンプトに業務知識の全文 | 実行した |
| C | スキーマ＋自作の Agent Skill（定義と手順） | 実行した |
| D | スキーマ＋Semantic Catalog＋製品付属の Query Agent Skill | 未実行 |
| E | スキーマ＋Semantic Catalog＋自作 Skill（手順だけ）＋製品付属 Skill | 未実行 |

## 前提条件

| 必要なもの | 確認コマンド | 確認したバージョン |
|---|---|---|
| macOS（Apple Silicon）か Linux（x86_64 / arm64） | `uname -sm` | Darwin arm64 |
| Docker と Docker Compose | `docker --version`、`docker compose version` | 29.2.1、v5.0.2 |
| uv（Python 3.12 は uv が用意する） | `uv --version` | 0.9.5 |
| jq | `jq --version` | 1.6 |
| curl | `curl --version` | 8.7.1 |
| `claude` CLI（試行を実行するときだけ） | `claude --version` | 2.1.347、2.1.348 |
| ディスクの空き 3GB 以上 | `df -h .` | |

Java 25 と Analytics Labs は `scripts/fetch_labs.sh` が `.tools/` に自動で取得します。手元に別の Java（たとえば 21）があっても構いません。Labs の配布物は osx_arm64・linux_amd64・linux_arm64 の3種類で、スクリプトが `uname` から選びます。Intel Mac 向けの配布物はありません。`gh` CLI は不要です。

ホストのポート 25432（PostgreSQL）と 23306（MySQL）を使います。ほかのコンテナが使っていると起動できません。

## クイックスタート（費用はかからない）

スモークテストは `claude` を一度も呼びません。DB の起動から採点器の動作までを確かめます。

```console
git clone https://github.com/p-t-a-p-1/semantic-catalog-vs-agent-skills
cd semantic-catalog-vs-agent-skills
uv sync
scripts/smoke_test.sh
```

`scripts/smoke_test.sh` は次の順に進みます。

1. `.env` をランダムなパスワードで作る（`scripts/init_env.sh`。既にあれば何もしない）
2. シードデータ、正解データ、方式ごとの知識を生成する（毎回同じ内容になる）
3. `docker compose up -d --wait` で DB を起動し、行数と読み取り専用の設定を検査する
4. 参照 SQL の結果が正解データと一致するかを確かめる（`v1: 15/15 一致`）
5. Analytics Labs と JDK 25 を `.tools/` に取得し、A〜C 用のワークスペース `plain` を作る
6. 2つの DB をまたぐ SELECT、書き込みの拒否、200行の上限を確かめる
7. サンプル回答で採点器を動かし、v1 と v2 の知識の差分を数える

所要時間はクローン直後で約1分半でした（Labs 約315MB と JDK のダウンロードを含む。Docker イメージ `postgres:17` と `mysql:8.4` の取得時間は含まない）。2回目以降はダウンロードがないぶん短くなります。成功すると最後にこう表示されます。

```text
v1: 15/15 一致
v2: 15/15 一致
...
## 横断 SELECT（EC 会員アカウントと POS カードの共通会員数）
{"schema": "scalardb-analytics/query-result", ... "rows": [[434]], "truncated": false}
## 書き込みの拒否（Labs の SELECT 1文制約）
{"schema":"scalardb-analytics/error", ... "code":"INVALID_QUERY", ...}
## 行数上限（200行で truncated）
{'rows': 200, 'truncated': True}
...
スモークテスト完了（claude 呼び出しなし）
```

記録は `results/smoke/` に書かれます。DB を止めるには `scripts/smoke_test.sh --down` を実行します。データは名前付きボリュームに残るので、次に起動したときもそのまま使えます。

同じマシンで別のコピーを並行して試す場合は、`.env` を作る前に `COMPOSE_PROJECT_NAME=semcat-test scripts/init_env.sh` としてください。コンテナとボリュームの名前が `semcat-test_…` になり、既存の `sem-cat_…` を上書きしません。ポートは同じなので、同時には起動できません。

## 試行を実行する（費用がかかる）

ここからは `claude -p` を呼ぶので、モデルの利用料がかかります。

### 実測値（参考）

| 実行 | 件数 | 合計時間 | 1件あたりの入力トークン（中央値） | 出力トークン合計 |
|---|---|---|---|---|
| `pilot-haiku-abc-v1-r2`（v1） | 90件（30問×A・B・C×1回） | 約2時間半 | 約8.6万 | 約44万 |
| `main-haiku-abc-v2`（v2） | 90件 | 約1時間20分 | 約8.1万 | 約42万 |

入力トークンの大半はキャッシュの読み込みです（内訳は `answers.jsonl` の `usage_raw`）。1回の実行（90件）で入力の合計は 830万〜920万トークンでした。`claude` が出力する `total_cost_usd` の合計は1回あたり約0.5ドルでしたが、Bedrock の請求額とは照合していません。料金は使うモデルの単価で見積もってください。試行は1件ずつ順に実行します。1件の所要時間は方式ごとの中央値で30〜70秒、長いものは10分を超えました。

### 1. 認証とモデルを決める

モデルは `config/experiment.toml` の `[agent] model` で固定しています。コマンドの引数では変えられないので、このファイルを書き換えます。`scripts/labs_setup.sh` と `scripts/labs_llm_command.sh`（D・E の構築で使う）も同じ値を読みます。

| 使う経路 | `model` の値 | 必要な環境変数 |
|---|---|---|
| Amazon Bedrock（今回の結果） | `global.anthropic.claude-haiku-5-5`（既定） | `CLAUDE_CODE_USE_BEDROCK=1`、`AWS_REGION`、AWS の認証情報（`AWS_PROFILE` など） |
| Anthropic API | `claude-haiku-5-5` | `ANTHROPIC_API_KEY` |

モデルを変えると比較の条件が変わります。結果は同じモデルの run どうしで比べてください。使ったモデルは `run_meta.json` と `results.csv` の `model` 列に残ります。

**`claude` にログインしていても、それだけでは試行は動きません。** `isolate_config_dir = true` のため、ランナーは試行ごとに空の `CLAUDE_CONFIG_DIR` で `claude` を起動します。個人の設定・スキル・プラグインを読ませないためです。その結果、`/login` で保存した claude.ai のログイン情報も引き継がれません。認証は環境変数で渡します。

- ランナーは `CLAUDE` で始まる環境変数をいったん外し、`provider_env_keys` に挙げた変数だけを戻します。値はシェルの環境変数から取り、なければ `~/.claude/settings.json` の `env` から取ります。値はファイルに保存しません。
- Anthropic API を使うなら、`ANTHROPIC_API_KEY` をシェルで設定します。シェルにも `~/.claude/settings.json` にも `CLAUDE_CODE_USE_BEDROCK` が残っていると Bedrock 経由になるので、外してください。Bedrock 用の ID が入った `ANTHROPIC_MODEL`・`ANTHROPIC_SMALL_FAST_MODEL`・`ANTHROPIC_DEFAULT_*_MODEL` も同じ理由で外します。
- `claude setup-token` で作るサブスクリプション用のトークン（`CLAUDE_CODE_OAUTH_TOKEN`）は、`provider_env_keys` にないので外されます。使えるかどうかは未検証です。

試行と同じ条件で認証できるかは、費用をかけずに確かめられます。

```console
CLAUDE_CONFIG_DIR="$(mktemp -d)" claude auth status
```

`"loggedIn": true` で、`authMethod` が `api_key`（Anthropic API）か `third_party`（Bedrock）なら準備ができています。`"loggedIn": false` なら上の環境変数を見直してください。ただし、このコマンドは API キーが有効かどうかまでは確かめません。

### 2. DB とワークスペースを用意する（毎回）

```console
docker compose up -d --wait
scripts/labs_setup.sh plain
```

`scripts/labs_setup.sh plain` は試行の前に毎回実行してください。Labs のカタログ（登録したデータソース）は PostgreSQL コンテナの中の `labs_catalog` に保存され、ワークスペースの設定ファイル（`.tools/workspaces/plain/workspace.json`）とは別の場所にあります。DB のボリュームを作り直すと、設定ファイルだけが残ってカタログが消え、すべての SQL が `EXECUTION_FAILED` になります。実際に2026年12月15日の試験運転では、これで90件がすべて無効になりました（`results/runs/pilot-haiku-abc-v1/INVALID.md`）。このスクリプトはカタログが消えていれば作り直し、残っていれば登録済みのソースを表示するだけです。

### 3. 試行を実行する

まず `--dry-run` で、作業ディレクトリと `claude` のコマンドだけを確かめます。`claude -p` は呼ばないので費用はかかりません。

```console
uv run python scripts/run_trials.py --dry-run --methods A,C --questions N01 --trials 1
```

本番は次のように実行します（**未実行**。今回の結果は同じ条件で `--trials 1` と `--run-id` を指定して実行したものです）。

```console
uv run python scripts/run_trials.py --methods A,B,C --trials 1 --rule-version v1 --run-id my-v1
uv run python scripts/run_trials.py --methods A,B,C --trials 1 --rule-version v2 --run-id my-v2
```

| オプション | 意味 | 既定 |
|---|---|---|
| `--methods` | 実行する方式。D・E は Catalog の構築後に加える | `A,B,C,D,E` |
| `--rule-version` | 渡す知識と採点に使う正解の版（`v1` か `v2`） | `v1` |
| `--trials` | 1つの質問×方式を何回繰り返すか | 5（`trials_per_cell`） |
| `--questions` | 質問 ID をカンマ区切りで指定（例 `N01,R03`） | 全30問 |
| `--run-id` | 出力先 `results/runs/<run_id>/` の名前 | 日時から自動 |
| `--max-claude-calls` | この実行で `claude -p` を呼ぶ上限 | なし |
| `--dry-run` | コマンドを表示するだけで `claude` を呼ばない | |

`--methods` と `--trials` を省略すると 30問×5方式×5回＝750件になります。D・E の準備がないまま実行しないでください。

`claude -p` を呼ぶ前に、ランナーは preflight を行います。各ワークスペースから両方の DB のテーブルを読めるか、試行と同じ環境で `claude` が認証されているかを確かめ、だめならその場で止まります。`--max-claude-calls 0` を付けると、preflight だけを実行して `claude -p` を1回も呼ばずに終わります。

```console
uv run python scripts/run_trials.py --methods A,B,C --questions N01 --trials 1 --max-claude-calls 0 --run-id preflight-check
```

```text
preflight OK: .tools/workspaces/plain
preflight OK: claude auth = third_party (bedrock)
claude 呼び出し上限 0 に達したので停止
```

全試行が終わると、ランナーが採点まで行い `results.csv` を書きます。方式別の集計は次のコマンドで出します。

```console
uv run python evaluation/summarize.py results/runs/<run_id>/results.csv --out results/runs/<run_id>/summary.json
```

## D・E を試すには

D・E には Semantic Catalog が必要です。Catalog は AI が候補を作り、人（semantics owner）がレビューして確定するので、自動では作れません。このリポジトリでは、ワークスペースの作成と用語集の登録までを確認してあります。`/scalardb-analytics:build` から先は**未実行**です。

### 手順

1. モデルを決めてから、D・E 用のワークスペースを作り、用語集 v1 を登録します。ワークスペースの設定にはこの時点の `config/experiment.toml` のモデルが書き込まれるので、モデルを変えるなら先に変えておきます。

   ```console
   scripts/labs_setup.sh semantic v1
   ```

2. 構築前の状態を記録します。

   ```console
   uv run python scripts/catalog_snapshot.py --label before-build-v1
   ```

3. （未実行）ワークスペースを指定して、Labs のプラグインを読み込んだ Claude Code を起動します。

   ```console
   export SCALARDB_ANALYTICS_WORKSPACE="$PWD/.tools/workspaces/semantic"
   source scripts/labs_env.sh
   claude --plugin-dir "$SEMCAT_LABS_HOME/plugins/scalardb-analytics"
   ```

4. （未実行）起動した Claude Code の入力欄に `/scalardb-analytics:build` と入力します。AI が Catalog の候補を作り、確認を求めてくるので、semantics owner として答えます。判断の根拠には `docs/business-manual.md` だけを使い、**正解データ（`evaluation/ground_truth/`）や参照実装（`evaluation/reference/`）は見ないでください**。見ると、D・E だけが答えを知った状態で比較することになります。
5. （未実行）`/scalardb-analytics:status` と入力し、レビュー待ちが空になり、`created` と `running` のタスクがなくなるまで 4 を続けます。
6. （未実行）確定した状態を記録します。

   ```console
   uv run python scripts/catalog_snapshot.py --label after-build-v1
   ```

7. かかった時間を `results/effort_log.csv` に1行ずつ記録します。列は `entry_id,date,method,rule_version,activity,artifact,files_changed,lines_added,lines_removed,catalog_items_reviewed,catalog_items_corrected,human_minutes,agent_minutes,llm_calls,input_tokens,output_tokens,measured_by,notes` です。レビューした件数・直した件数・人の作業分数を必ず埋めます。構築中に Labs が呼んだ言語モデルのトークン数は `.tools/llm-calls/usage.jsonl` に残ります。
8. （未実行）`--methods A,B,C,D,E` で試行を実行します。

構築中、Labs は `scripts/labs_llm_command.sh` を通して `claude -p` を呼びます。これは試行と違って設定ディレクトリを空にしないので、手元の `claude` の認証がそのまま使われます。

v2 の変更試験を D・E でも行うときは、`scripts/labs_setup.sh semantic v2` で用語集の新しい版を登録し、もう一度レビューしてから `--rule-version v2` で実行します（未実行）。

**Catalog を作ったあとは `docker compose down -v` を使わないでください。** `-v` はボリュームを消すので、レビュー済みの Semantic Catalog も消えます。`semantic` ワークスペースは、カタログが消えていても自動では作り直しません（レビューの成果を誤って捨てないため）。

## 結果の見方

`results/runs/` には次の4つの run があります。比較に使えるのは最初の2つです。

| run | 内容 | 扱い |
|---|---|---|
| `pilot-haiku-abc-v1-r2` | v1、30問×A・B・C×1回 | 有効（v1 の結果） |
| `main-haiku-abc-v2` | v2、30問×A・B・C×1回 | 有効（v2 の結果） |
| `pilot-haiku-abc-v1` | v1 の試験運転 | 無効。カタログ消失で全件 `EXECUTION_FAILED`（`INVALID.md`） |
| `main-haiku-abc-v1` | v1 の5回試行 | 中断。29/270件で停止（`INCOMPLETE.md`） |

各 run には `run_meta.json`（モデル、バージョン、実行順、方式ごとの条件）、`answers.jsonl`（回答とトークン、ツール呼び出し）、`raw/`（`claude` の出力そのものと SQL のログ）、`results.csv` があります。

`results.csv` の主な列:

| 列 | 意味 |
|---|---|
| `trial_id`、`question_id`、`method` | 試行・質問・方式 |
| `rule_version`、`model`、`dataset_version` | 条件 |
| `expected_answer`、`actual_answer` | 正解と、エージェントが返した回答 JSON |
| `outcome` | 判定（下表） |
| `error_category` | 誤答の原因（`stale_definition`＝旧ルールのまま、`invented_definition`＝定義を自分で作った、`timezone` など） |
| `sql_success` | SQL が1回以上成功したか |
| `rule_compliance` | 曖昧・未定義の質問で、確認や保留を正しく返したか |
| `latency_ms`、`input_tokens`、`output_tokens` | 時間とトークン |

`outcome` の種類:

| 値 | 意味 |
|---|---|
| `correct` | 正答 |
| `clarification_ok` | 曖昧・定義なしの質問に、確認または回答保留で返した（これも正しい振る舞い） |
| `incorrect` | 誤答 |
| `execution_failure` | 実行の失敗（タイムアウト、エラー、回答 JSON が取り出せない） |

図は次のコマンドで作り直せます。matplotlib はその場で一時的に入ります。

```console
uv run --with matplotlib python scripts/plot_pilot.py results/runs/pilot-haiku-abc-v1-r2
uv run --with matplotlib python scripts/plot_change_test.py
```

出力は `results/runs/<run>/figures/outcomes.{png,svg,csv}` と `results/figures/change_test.{png,svg,csv}` です。日本語フォントは Hiragino を使い、なければ Noto Sans CJK JP を探します。Linux で文字が豆腐（□）になるときは Noto Sans CJK JP を入れてください。

## ディレクトリ構成

```text
config/            実験条件（experiment.toml）
datasets/          スキーマ（schema/）、シード生成器（generator/）、質問30問（questions/）
docs/              業務マニュアル、要件、構成、実験計画、調査、制約と未解決事項
evaluation/        正解データ（ground_truth/）、参照実装と参照 SQL（reference/）、採点・集計、採点器の確認用サンプル
implementations/   方式 A〜E の共通プロンプトと、生成した知識（generated/v1, v2）
scripts/           データと知識の生成、Labs の取得と設定、ツールラッパー、ランナー、スモーク、図
results/           試行の結果（runs/）、図（figures/）、スモークの記録（smoke/）、工数（effort_log.csv）
article/           記事の草稿（draft.md）と事実確認の記録
```

次のものは `.gitignore` の対象で、リポジトリには入っていません。スクリプトが作ります。

| パス | 作るもの |
|---|---|
| `.env` | `scripts/init_env.sh`（スモークテストが呼ぶ） |
| `datasets/generated/` | `datasets/generator/generate.py`（スモークテストが呼ぶ） |
| `.tools/`（Labs、JDK、ワークスペース） | `scripts/fetch_labs.sh`、`scripts/labs_setup.sh` |
| `.venv/` | `uv sync` |

試行の作業ディレクトリは `/tmp/semcat-runs/` に作られます（環境変数 `SEMCAT_RUNS_TMP` で変えられます）。

## よくあるトラブル

### すべての SQL が `EXECUTION_FAILED` になる → `scripts/labs_setup.sh plain` を実行する

DB のボリュームを作り直すと、Labs のカタログが消えます（理由は「試行を実行する」の「2. DB とワークスペースを用意する」）。`plain` は `labs_setup.sh plain` で作り直せます。`semantic` はレビューからやり直しになります。今は preflight がこの状態を検出するので、`claude` を呼ぶ前に止まります。

### MySQL（store-mysql）が healthy にならない → `/seed` を `:ro` にしていないか確かめる

MySQL は `--secure-file-priv=/seed` で CSV を読み込み、起動時に `/seed` の所有者を変更します。`docker-compose.yml` で `./datasets/generated/csv/mysql:/seed` に `:ro` を付けると、この変更ができずに起動に失敗します。初回は CSV の読み込みが終わるまで healthy になりません（目印のファイル `.semcat_seeded` を待ちます）。

### mysql:8.4 が `exec format error` で起動しない → イメージを消して取り直す

ディスクが満杯になったあとに起きました。イメージが壊れています。空きを作ってから次を実行します（この手順はクローン検証では未実行）。

```console
docker image rm mysql:8.4
docker compose up -d --wait
```

### ディスクがいっぱいになる

Labs と JDK で約630MB、DB イメージ（`postgres:17` と `mysql:8.4`）で約1.8GB を使います。`docker system df` で確認し、不要なイメージを消してください。

### preflight で「claude が認証されていません」と出る

空の設定ディレクトリでは claude.ai のログインが使えません。`ANTHROPIC_API_KEY` か Bedrock の環境変数を設定してください（「1. 認証とモデルを決める」を参照）。

### ポート 25432 / 23306 が使用中で起動できない

別のコンテナが同じポートを使っています。`docker ps` で探して止めてください。このリポジトリのコピーが別にある場合は、そちらを `scripts/smoke_test.sh --down` で止めます。

ほかの既知の問題と比較条件の差は [docs/constraints-and-open-issues.md](docs/constraints-and-open-issues.md) にまとめています。

## 検証の限界

- 有効な結果は A・B・C の各方式1回ずつ（30問）だけです。統計的に差を言える試行数ではありません。
- D・E は未実行です。Semantic Catalog の効果については何も示していません。
- データは架空で小規模です（会員1,500人、EC 注文約5,500件、店舗購入約14,000件）。性能の比較には使えません。
- 正解データはまだ人が確認していません（`human_verified: false`）。

詳しくは [docs/constraints-and-open-issues.md](docs/constraints-and-open-issues.md) と [docs/experiment-plan.md](docs/experiment-plan.md) を見てください。

## 関連資料

- 記事の草稿: [article/draft.md](article/draft.md)（未公開）
- 製品の調査結果と入手方法: [docs/feasibility.md](docs/feasibility.md)
- 要件と計測項目: [docs/requirements.md](docs/requirements.md)
- ScalarDB Analytics Labs: https://github.com/scalar-labs/scalardb-analytics-labs

## ライセンス

このリポジトリのコードと文書は MIT License で公開しています（[LICENSE](LICENSE)）。ScalarDB Analytics Labs（Apache License 2.0）はこのリポジトリに含めておらず、`scripts/fetch_labs.sh` が GitHub のリリースから取得します。データと企業名「みなとマート」は架空で、実在の企業・人物とは関係ありません。

## メンテナー向け: 公開用のコピーを作る

```console
scripts/export-public.sh
```

（クローン検証では未実行）`.gitignore` の対象を除いたコピーを `../_public/<プロジェクト名>/` に作り、ローカルの絶対パスとユーザー名を置き換えます。新しく参加した人が実行する必要はありません。
