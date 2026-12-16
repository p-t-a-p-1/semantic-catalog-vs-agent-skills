# 実現可能性の調査（Phase 1）

調査日：2026-12-15。公式の一次資料（プレスリリース、公式リポジトリ、公式ドキュメント、Agent Skills 仕様、Claude Code ドキュメント）だけを根拠にしました。各事実には出典を付けます。「確認方法」が「ソース」のものは、公式リポジトリのソースコードやドキュメントを読んで確かめた事実です。「実行」のものは、この環境で実際にコマンドを動かして確かめた事実です。

## 1. ScalarDB Analytics Labs と Semantic Catalog

### 1.1 確認できた事実

| # | 事実 | 出典 | 確認方法 |
|---|---|---|---|
| L1 | 2026-11-25 発表。「AIと人が協調して企業データの意味を整備するデータカタログの自動生成・管理機能と、その意味を利用して複数のデータソースを横断的に問い合わせる機能を統合した基盤」。 | [PR TIMES](https://prtimes.jp/main/html/rd/p/000000084.000037795.html) | 閲覧 |
| L2 | ライセンスは Apache License 2.0。GitHub で公開している。 | 同上、[GitHub リポジトリ](https://github.com/scalar-labs/scalardb-analytics-labs)（`gh repo view` で `licenseInfo: apache-2.0`, `visibility: PUBLIC`） | 閲覧・実行 |
| L3 | 申込みは不要。リリース `v2026.11.24` に `osx_arm64`、`linux_amd64`、`linux_arm64` の配布物がある。README には「The repository is private」とあり、`gh` での取得を案内しているが、2026-12-15 時点ではリポジトリは公開で、`gh release download` で認証なしに取得できた。 | [Releases](https://github.com/scalar-labs/scalardb-analytics-labs/releases/tag/v2026.11.24)、[README](https://github.com/scalar-labs/scalardb-analytics-labs/blob/main/README.md) | 実行（`scripts/fetch_labs.sh`） |
| L4 | 実行に必要なのは Java 25 以上だけ。DuckDB やネットワークは実行時に不要。コマンドは毎回1プロセスで動き、常駐サービスはない。 | [README](https://github.com/scalar-labs/scalardb-analytics-labs/blob/main/README.md) | 実行（Temurin 25 で `scalardb-analytics version` → `2026.11.24`。この Mac の既定 Java 21 では動かないため、`.tools/jdk/` にプロジェクト専用の JDK 25 を置いた） |
| L5 | 構成要素は Semantic Catalog（意味）、Physical Catalog（物理情報）、DuckDB を組み込んだ Query Engine、Connectors。 | [PR TIMES](https://prtimes.jp/main/html/rd/p/000000084.000037795.html)、[docs/architecture.md](https://github.com/scalar-labs/scalardb-analytics-labs/blob/main/docs/architecture.md) | 閲覧 |
| L6 | 対応データソースは PostgreSQL と MySQL（リリース 2026.11.24 時点）。PR の「業務DB、DWH、レイクハウスなどに対応するアーキテクチャ」は設計方針で、DWH などはまだ実装されていない。 | [CHANGELOG](https://github.com/scalar-labs/scalardb-analytics-labs/blob/main/CHANGELOG.md)（"PostgreSQL and MySQL source registration"） | ソース |
| L7 | **外部エージェントとのインターフェースは CLI**。JSON を返す非対話 CLI `scalardb-analytics` が「外部 Query Agent との machine-to-machine の境界」で、Query Agent 専用の API やプロトコルはない。MCP サーバーも REST もない。REST / gRPC / Flight SQL は **[Planned]**（未実装）。 | [README](https://github.com/scalar-labs/scalardb-analytics-labs/blob/main/README.md)、[docs/application.md](https://github.com/scalar-labs/scalardb-analytics-labs/blob/main/docs/application.md)（"There is no Query-Agent-specific API or protocol. A Query Agent uses the CLI, guided by the Agent Skill"） | ソース |
| L8 | エージェントへの手順の渡し方は Agent Skill。配布物に `skills/query-agent-v1/SKILL.md`（name: `scalardb-analytics-query-agent`）と Claude Code プラグイン `plugins/scalardb-analytics`（`/scalardb-analytics:setup`、`:build`、`:ask`、`:status`）が入っている。**製品自身が「Catalog は意味、Skill は手順」という分担をとっている。** | 配布物、[application/README.md](https://github.com/scalar-labs/scalardb-analytics-labs/blob/main/application/README.md) | 実行（配布物を展開して確認） |
| L9 | Catalog の作り方：ソース登録時にテーブルのメタデータが Semantic Catalog に渡る。`semantic document register` で用語集などの文書を登録する。`semantic build` が build task を実行する。build task では Generator が言語モデルで候補を作り、user policy に従って機械判定か人（semantics owner）のレビューに回す。人は `semantic review`→`present`→`answer` で確定する。**AI 生成＋人のレビュー**という PR の説明と一致する。 | [application/README.md](https://github.com/scalar-labs/scalardb-analytics-labs/blob/main/application/README.md)、[examples/agent-loop](https://github.com/scalar-labs/scalardb-analytics-labs/blob/main/examples/agent-loop/README.md) | ソース |
| L10 | 問い合わせ：`query` は DuckDB のパーサで **SELECT 1文だけ**を受け付け、DDL・DML・複数文を実行前に拒否する。時間上限 `--time-limit-seconds` がある。JSON 出力は最大1,000行で、`truncated` を返す。テーブル名は `ソース.名前空間.テーブル` で、別ソースのテーブルも1つの SELECT で結合できる。 | [docs/query-engine.md](https://github.com/scalar-labs/scalardb-analytics-labs/blob/main/docs/query-engine.md)、[README](https://github.com/scalar-labs/scalardb-analytics-labs/blob/main/README.md) | ソース（スモークで実行確認、`results/smoke/`） |
| L11 | 回答の根拠：Query Agent は Catalog Snapshot を1つ固定し、確定した知識（Fact）だけで SQL を組み、Catalog Snapshot の URN と Fact Revision の URN を引用する。知識がない（`missing-knowledge`）ときは推測せず `semantic feedback` を登録する。 | 配布物の `skills/query-agent-v1/SKILL.md` | ソース |
| L12 | 言語モデルのアダプタは `claude`、`codex`、`command`。`claude` アダプタは `claude- で始まる、エイリアスでないモデルID` だけを受け付け、`claude -p --tools "" --safe-mode --setting-sources "" ...` で呼ぶ。 | [application/README.md](https://github.com/scalar-labs/scalardb-analytics-labs/blob/main/application/README.md)、`semantic-catalog/src/main/java/.../llm/SubprocessLanguageModel.java` | ソース |
| L13 | 認証は未実装。CLI を実行した人が確定者（`unauthenticated-local-user`）として記録される。「エージェントが owner の代わりに答えない」ことは Agent Skill の指示だけで守られている。 | [docs/application.md](https://github.com/scalar-labs/scalardb-analytics-labs/blob/main/docs/application.md)「Callers and authority」 | ソース |
| L14 | Physical Catalog と Semantic Catalog のストアは PostgreSQL（`workspace init --store-jdbc-url`）。 | [README](https://github.com/scalar-labs/scalardb-analytics-labs/blob/main/README.md) | ソース（スモークで実行確認） |

### 1.2 既存の ScalarDB Analytics との関係

| # | 事実 | 出典 |
|---|---|---|
| R1 | 既存の ScalarDB Analytics は ScalarDB の分析コンポーネントで、universal data catalog を管理する ScalarDB Analytics server と、クエリエンジン（現在は Apache Spark のみ）からなる。組み込みのクエリエンジンはない。Semantic Catalog、DuckDB、AI エージェントについての記述はない。 | [ScalarDB Analytics の設計](https://scalardb.scalar-labs.com/docs/latest/scalardb-analytics/design)（[日本語版](https://scalardb.scalar-labs.com/ja-jp/docs/latest/scalardb-analytics/)） |
| R2 | Analytics Labs は「新しい ScalarDB Analytics アーキテクチャを1つの CLI アプリケーションとして作るための統合リポジトリ」。既存の `scalar-labs/scalardb-analytics` を git submodule（`upstream/scalardb-analytics`）として取り込み、Physical Catalog に使っている。クエリエンジンは Spark ではなく DuckDB を組み込んでいる。 | [README](https://github.com/scalar-labs/scalardb-analytics-labs/blob/main/README.md)、`.gitmodules`、[docs/architecture.md](https://github.com/scalar-labs/scalardb-analytics-labs/blob/main/docs/architecture.md) |
| R3 | 結論：**同じ製品系列だが別の配布物**。Labs は Spark も ScalarDB Analytics server も商用ライセンスキーも使わない。Labs のソースコードにはライセンスキーの設定がない（`grep` で確認。`license_key` などの文字列は設計文書1件に出てくるだけ）。 | 同上 |
| R4 | 2026-12-15 時点で、ドキュメントサイト scalardb.scalar-labs.com（ja-jp、en-us）には Analytics Labs のページがない（sitemap に該当なし、`/docs/latest/scalardb-analytics-labs/` は 404）。一次情報は GitHub だけ。 | [sitemap](https://scalardb.scalar-labs.com/sitemap.xml) |

**ライセンスキーについて**：この検証では、商用の ScalarDB Analytics（Spark＋server）を使いません。そのため [トライアルライセンス](https://scalardb.scalar-labs.com/ja-jp/docs/latest/scalar-licensing/trial/) は取得も設定もしていません。製品全体の比較のために後から server を加える場合の注意点を書いておきます。キーは gitignore 済みのファイル（`config/*.local.properties`）にだけ置きます。テンプレートは `config/scalardb-analytics-server.properties.example` です。トライアルライセンスは本番以外の評価にだけ使え、ライセンス確認にインターネット接続が必要で、期限は 2027-01-30 です。

### 1.3 GitHub の関連リポジトリ（`gh search repos --owner scalar-labs`）

`scalardb-analytics-labs`（本体）、`scalardb-analytics`（既存の Analytics。Labs の submodule）、`scalardb-analytics-connectors`（コネクタ。Labs の配布物に 0.1.0 が同梱）、`scalardb-analytics-third-party-deps`、`scalardb-analytics-postgresql`。「semantic catalog」での検索結果は0件。

## 2. Agent Skills

| # | 事実 | 出典 |
|---|---|---|
| S1 | Skill は `SKILL.md` を含むディレクトリ。`SKILL.md` は YAML frontmatter と Markdown 本文。必須は `name`（64文字以内、英小文字・数字・ハイフン、親ディレクトリ名と一致）と `description`（1,024文字以内、何をするかといつ使うか）。任意は `license`、`compatibility`、`metadata`、`allowed-tools`（実験的）。`scripts/`、`references/`、`assets/` は任意。 | [Agent Skills 仕様](https://agentskills.io/specification) |
| S2 | 段階的開示：起動時は全 Skill の `name` と `description`（約100トークン）だけを読み込む。Skill を有効にすると本文（5,000トークン未満を推奨）を、必要になったときに参照ファイルを読み込む。 | 同上 |
| S3 | Claude Code の読み込み場所：個人 `~/.claude/skills/<name>/SKILL.md`、プロジェクト `.claude/skills/<name>/SKILL.md`、`--add-dir` で渡したディレクトリ、プラグインの `skills/`（`/plugin:skill` の形で呼ぶ）。名前が衝突したときの優先順位は enterprise ＞ personal ＞ project。 | [Claude Code: Skills](https://code.claude.com/docs/en/skills) |
| S4 | 通常のセッションでは description を常にコンテキストに入れ、本文は Skill を使うときに読み込む。Claude が description から判断して自動で使うか、利用者が `/skill-name` で呼ぶ。`claude -p` でも Skill は動く（ただし `-p` で `/skill` と打ったときに読み込まれるのは先頭の1つだけ）。 | 同上 |
| S5 | Claude Code 固有の frontmatter として `disable-model-invocation`、`user-invocable`、`allowed-tools`、`context: fork` などがある。Claude Code 以外（claude.ai、Skills API）では仕様の6フィールド以外を書くとエラーになる。 | 同上 |
| S6 | 手元の `claude` は 2.1.347。`--setting-sources`、`--tools`、`--allowedTools`、`--permission-mode dontAsk`、`--append-system-prompt`、`--plugin-dir`、`--safe-mode`、`--disable-slash-commands`、`--no-session-persistence`、`--output-format json/stream-json`、`--max-budget-usd` を使える。 | `claude --help`（実行） |

この検証の Skill は、試行ごとの作業ディレクトリの `.claude/skills/` に置きます（プロジェクトスキル）。方式 C・E の自作 Skill と、D・E の製品付属 Skill は同じ仕組みで読み込まれます。

## 3. 共通の実行経路と、製品全体の経路

### 3.1 共通の実行経路（A〜E で同じにするもの）

| 項目 | 内容 |
|---|---|
| エージェント実行基盤 | `claude -p`（2.1.347）。モデル `global.anthropic.claude-haiku-5-5`（Bedrock、エイリアスを使わず固定。当初は Sonnet 5.5 の予定だったが、2026-12-15 に著者の判断で Haiku 5.5 に変更し、全試行で固定した）、effort `medium` |
| 試行の独立性 | 1試行に1つの新しいセッション（`--no-session-persistence`）。試行ごとに `/tmp/semcat-runs/...` に新しい作業ディレクトリを作る。試行ごとに空の `CLAUDE_CONFIG_DIR` を使い、ユーザー設定・個人スキル・プラグイン・CLAUDE.md を読ませない。認証とモデルの環境変数だけを引き継ぐ |
| 組み込みツール | 全方式で `Bash, Read, Glob, Grep, Skill`。`--permission-mode dontAsk` で許可リスト外を自動拒否する |
| データ取得 | Analytics Labs の `query`（DuckDB Query Engine）。DB には読み取り専用ユーザー `semcat_ro` で接続する。時間上限30秒、エージェントに返すのは200行まで |
| 共通プロンプト | 基準日（2026-06-30）、非対話であること、回答の JSON 形式（`implementations/_shared/common_prompt.md`） |
| スキーマ | `schema.md`（DDL から生成し、コメントを除いたもの）を全方式の作業ディレクトリに置く |

### 3.2 方式ごとに変わるもの（＝比較したい知識の置き場所）と、避けられない差

| 方式 | 知識 | 呼べるコマンド | 備考 |
|---|---|---|---|
| A | なし | `sql query` / `sql tables` | |
| B | 定義＋手順をシステムプロンプトに追記 | 同上 | |
| C | 定義＋手順を Skill（`minato-retail-analytics`）に | 同上 | Skill の発動はモデルの判断に任せる（強制しない） |
| D | 定義を Semantic Catalog に。手順は製品付属の Query Agent Skill v1 だけ | `scalardb-analytics`（読み取り系サブコマンドだけを通すラッパー） | 業務の分析手順（業務マニュアル2章）は渡さない |
| E | 定義を Catalog に（D と同じ Catalog）。手順を自作 Skill に（2.2 の SQL レシピは除く）。製品付属 Skill も渡す | 同上 | |

記録する差（`run_meta.json` の `method_conditions`）：

1. **コマンド名と出力形式**：A〜C は `sql`、D・E は `scalardb-analytics`。どちらも中身は同じ Labs の `query` で、時間上限・行数上限・ログ形式も同じ（`scripts/agent_tools/_labs.py`）。D・E では、加えて Catalog を読むサブコマンドを使える。
2. **D・E の `semantic feedback`**：試行どうしを独立させるため、Catalog には書き込まずログにだけ残す（製品本来の動作とは違う）。
3. **D と E にある製品付属 Skill**：D も Skill を使う。「Catalog だけ」は「業務の Skill がない」という意味で、Skill が何もないわけではない。
4. **知識の量**：B〜E の業務定義は同じ文面（業務マニュアル1章）から作る。ただし D・E は、AI が生成し人がレビューした Catalog の Fact になる。文面がそのまま届くとは限らない。Catalog に入らなかった定義は「欠落」として記録する（`scripts/catalog_snapshot.py`）。

### 3.3 製品全体の経路（D・E の参考条件。主比較には使わない）

製品のとおり使う経路は、`claude --plugin-dir <配布物>/plugins/scalardb-analytics` で `/scalardb-analytics:ask <質問>` を呼ぶものです。この経路では feedback が Catalog に書き込まれ、試行の独立性が崩れます。そのため主比較には使いません。必要なら別の実行として記録します（`docs/constraints-and-open-issues.md`）。

## 4. 未確認の事項

| # | 内容 | 影響 | 確かめ方 |
|---|---|---|---|
| U1 | `semantic build` が用語集から、この検証の定義（[R-…]）をどこまで Fact にするか。例：税込から税抜への換算、返品の計上時期、退会会員の扱い、閾値 | D・E の精度の上限が決まる | 構築・レビュー後に `semantic read --recursive` で Fact を確かめ、欠落を記録する |
| U2 | 構築に必要な LLM 呼び出しの回数・トークンと、人のレビュー件数 | 構築工数の比較 | `scripts/labs_llm_command.sh` が usage を `.tools/llm-calls/usage.jsonl` に残す。レビュー件数・時間は `results/effort_log.csv` に記録する |
| U3 | `command` アダプタで Bedrock のモデルを使えるか（`claude` アダプタは `claude-` で始まるIDしか受け付けず、`--setting-sources ""` のためユーザー設定の Bedrock の env が届かない） | D・E の構築ができるか | `scripts/labs_setup.sh semantic` の後、最初の build task が成功するかで確かめる |
| U4 | `semantic read` などの出力 JSON の細部（`counts` のキー名など） | スナップショットの集計 | `catalog_snapshot.py` は出力を解釈せず、そのまま保存する |
| U5 | 空の `CLAUDE_CONFIG_DIR` でも、ユーザーの環境で認証が通るか（Bedrock は AWS 認証情報を使うので通る見込み。OAuth の場合は通らない可能性がある） | 試行の実行 | スモークの `claude -p` で確かめる（`config/experiment.toml` の `isolate_config_dir` で切り替えられる） |
| U6 | Labs の DuckDB でタイムゾーン関数（ICU 拡張）を使えるか | JST 変換の書き方 | 定義では「9時間を足す」と決め、`INTERVAL` だけで書けるようにした |

## 5. ブロッカー

| # | 内容 | 対応 |
|---|---|---|
| B1 | **D・E の Semantic Catalog の構築とレビューは、この作業では実施していない。** 構築は言語モデルを多数回呼び、確定には人（semantics owner）の判断が必要。この作業での `claude -p` の上限は3回で、人のレビューも代行できない（製品も、エージェントが owner の代わりに答えることを禁じている：L13）。 | D・E のワークスペース作成、ソース登録、用語集登録の手順（`scripts/labs_setup.sh semantic`）、試行ハーネス（`labs_guard.py`、`run_trials.py` の D・E 分岐）、生成物までは用意した。構築・レビューは利用者が `/scalardb-analytics:build` で行い、工数を記録する（README の「D・E の準備」）。**代替品は作っていない。** |
| B2 | 作業中にホストのディスクが満杯（空き 118MB）になり、Docker Desktop が I/O エラーで停止した。ローカルの mysql:8.4 イメージも壊れて `exec format error` になった。 | 解消済み。ディスクを空け、Docker を再起動した。壊れたイメージを削除し、mysql:8.4 を pull し直した。そのうえで、2026-12-15 にスモークテストを最後まで実行した（結果は `results/smoke/`）。再実行の際に別の不具合が見つかった。`secure-file-priv` に指定した `/seed` を `:ro` でマウントすると、MySQL の entrypoint の chown が失敗して起動しない。`docker-compose.yml` で `:ro` を外して対処した。 |

Labs そのものは公開されていて、ローカルで動き、PostgreSQL と MySQL に接続できます。したがって「入手できない・動かない」というブロッカーはありません。D・E が未完なのは、構築に人のレビューと LLM 呼び出しが必要だからで、製品の問題ではありません。
