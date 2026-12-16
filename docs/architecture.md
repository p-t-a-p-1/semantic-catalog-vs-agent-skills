# アーキテクチャ

## 1. 構成図

```mermaid
flowchart LR
  subgraph Knowledge["知識の正本"]
    MAN["docs/business-manual.md<br/>1章 業務定義 / 2章 分析手順 / v2 パッチ"]
  end
  MAN -->|scripts/build_materials.py| GEN

  subgraph GEN["方式ごとの知識（生成物）"]
    BP["B: knowledge_prompt.md"]
    CS["C: Skill<br/>SKILL.md（手順）＋references/definitions.md（定義）"]
    GL["D・E: glossary.md（定義のみ）"]
    ES["E: Skill（手順のみ）"]
  end

  subgraph Runner["scripts/run_trials.py（1試行＝1つの新しいセッション）"]
    WD["/tmp/semcat-runs/…/work<br/>schema.md, bin/, .claude/skills/"]
    CL["claude -p（モデル固定）<br/>Bash, Read, Glob, Grep, Skill<br/>dontAsk"]
  end
  BP -.->|--append-system-prompt| CL
  CS -.->|コピー| WD
  ES -.->|コピー| WD
  WD --- CL

  subgraph Tools["エージェントのツール（読み取りのみ）"]
    SQLT["sql（A〜C）"]
    GUARD["scalardb-analytics ラッパー（D・E）<br/>読み取り系だけ通す"]
  end
  CL --> SQLT
  CL --> GUARD

  subgraph Labs["ScalarDB Analytics Labs 2026.11.24（CLI、Java 25）"]
    QE["Query Engine（DuckDB）<br/>SELECT 1文、30秒、≤1000行"]
    PC["Physical Catalog"]
    SC["Semantic Catalog<br/>（D・E 用ワークスペースのみ）"]
  end
  SQLT -->|query / metadata list| QE
  GUARD -->|query| QE
  GUARD -->|semantic read / elements / knowledge / fact| SC
  GL -->|semantic document register| SC
  OWNER(["人（semantics owner）"]) -->|review / answer| SC

  subgraph DB["Docker Compose（project: sem-cat）"]
    PG[("PostgreSQL 17<br/>:25432 ec_db<br/>labs_catalog（カタログストア）")]
    MY[("MySQL 8.4<br/>:23306 store_db")]
  end
  QE -->|semcat_ro（読み取り専用）| PG
  QE -->|semcat_ro（読み取り専用）| MY
  PC --- PG
  SC --- PG

  subgraph Eval["採点（エージェントから隔離）"]
    REF["evaluation/reference/metrics.py<br/>CSV から直接計算"]
    GT["evaluation/ground_truth/v1.json, v2.json"]
    SCORE["evaluation/score.py"]
  end
  REF --> GT
  CL -->|answers.jsonl| SCORE
  GT --> SCORE
  SCORE --> RES["results/runs/&lt;run&gt;/results.csv"]
```

## 2. コンポーネント

| コンポーネント | 責務 | 場所 |
|---|---|---|
| シード生成 | 2つの DB の CSV と manifest（行数、SHA-256、dataset_hash）を決定的に作る | `datasets/generator/generate.py` |
| DB | PostgreSQL（EC・会員、Labs のカタログストア）と MySQL（店舗・商品）。初期化時に CSV を読み込み、読み取り専用ユーザーを作る | `docker-compose.yml`、`datasets/schema/` |
| 業務マニュアル | 定義と手順の正本、v2 の差分 | `docs/business-manual.md` |
| 知識の生成 | マニュアルから B〜E の知識と、全方式共通の `schema.md` を切り出す | `scripts/build_materials.py` |
| Analytics Labs | 問い合わせ（全方式）と Semantic Catalog（D・E） | `.tools/`（`scripts/fetch_labs.sh` が取得、gitignore 済み） |
| ワークスペース | `plain`（A〜C、Physical Catalog のみ）と `semantic`（D・E、Catalog を構築する） | `.tools/workspaces/`（`scripts/labs_setup.sh`） |
| ツールラッパー | 行数上限、ログ、サブコマンドの許可リスト | `scripts/agent_tools/` |
| ランナー | 試行の作業ディレクトリ作成、`claude -p` の起動、計測、記録 | `scripts/run_trials.py` |
| 参照実装と正解 | 定義どおりの計算と誤答パターン。参照 SQL での照合 | `evaluation/reference/`、`evaluation/ground_truth/` |
| 採点・集計 | outcome と誤答原因の分類、方式別の集計 | `evaluation/score.py`、`evaluation/summarize.py` |

## 3. 試行の流れ

1. ランナーは、質問×方式×試行の順番を固定シード（`question_order_seed`）でシャッフルする。
2. 試行ごとに `/tmp/semcat-runs/<run>/<trial>/work` を作り、`schema.md`、方式ごとのツールラッパー、方式ごとの Skill をコピーする。
3. `claude -p <質問> --append-system-prompt <共通プロンプト＋ツール説明（B は業務知識も）>` を、`--permission-mode dontAsk`、`--tools Bash,Read,Glob,Grep,Skill`、`--allowedTools Bash(sql:*)`（D・E は `Bash(scalardb-analytics:*)`）で起動する。`CLAUDE_CONFIG_DIR` は試行ごとに空にする。
4. エージェントは `sql query` か `scalardb-analytics query` で SELECT を実行する。ラッパーは SQL、成否、行数、所要時間を `sql_log.jsonl`（作業ディレクトリの外）に追記する。
5. 最終メッセージの JSON ブロックを回答として取り出す。stream-json の result イベント（`--output-format json` の出力と同じもの）から、時間とトークンを取る。
6. 全試行が終わったら `evaluation/score.py` で採点し、`results.csv`（`docs/experiment-plan.md` の結果スキーマ）を書く。

## 4. 責務の分離（E の設計）

| 置き場所 | 持つもの | 持たないもの |
|---|---|---|
| Semantic Catalog | 意味：データセットの行の意味、キー、ID の対応（EC アカウント・POS カードと会員ID）、Measure（売上）の集計規則・フィルタ・基準日時、カレンダー、分類、業務用語 | 回答の書き方、未定義の質問の扱い、検算の手順 |
| 自作の Skill（`minato-retail-analytics`） | 手順：質問を定義に対応付ける、未定義・曖昧な質問の扱い、期間を日付範囲に直す、検算する、回答を書く | 定義の文面、SQL レシピ（定義の言い直し） |
| 製品付属の Skill（Query Agent v1） | Catalog の読み方：Snapshot を固定する、status ごとにどう動くか、引用の仕方 | 業務固有のこと |

C は、同じ意味と手順の両方を1つの Skill に持つ構成です。C と E の差が「意味を Catalog に移した効果」になります。

## 5. ポート・リソース

| サービス | ホストポート | メモリ上限 |
|---|---|---|
| PostgreSQL（ec-postgres） | 127.0.0.1:25432 | 512 MiB |
| MySQL（store-mysql） | 127.0.0.1:23306 | 768 MiB |
| Analytics Labs | なし（CLI。1コマンドで1プロセス） | JVM の既定 |

26xxx 番台は、将来 Labs の local workspace モード（REST / gRPC / Flight SQL。いまは未実装）を使う場合のために空けてあります。
