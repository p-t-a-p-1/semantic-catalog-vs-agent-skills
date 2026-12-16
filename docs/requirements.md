# 要件定義

`IMPLEMENTATION_PROMPT.md` と `docs/experiment-plan.md` を、実装できる単位の要件に落としたものです。製品の調査結果は `docs/feasibility.md`、構成は `docs/architecture.md`、業務定義は `docs/business-manual.md` にあります。

## 1. 目的

- 企業固有の業務知識をどこに置くか（プロンプト、Agent Skills、Semantic Catalog、併用）によって、回答精度、再現性、保守性がどう変わるかを実測する。
- Agent Skills と Semantic Catalog のそれぞれの責務、適用範囲、併用の効果を整理する。特定の方式が優れていることを前提にしない。

## 2. 検証用アプリケーション

| 項目 | 内容 |
|---|---|
| 企業 | 架空の小売企業「みなとマート」（EC、実店舗5店、共通会員） |
| DB | PostgreSQL `ec_db`（会員、EC 顧客アカウント、注文、明細、クーポン、出荷、返品）と MySQL `store_db`（店舗、商品マスタ、POS 会員カード、店舗購入、明細、返品）。互いに独立した2つの DB |
| データ | `datasets/generator/generate.py` がシード 20261130 から決定的に生成する。期間は 2024-07-01〜2026-06-30（基準日） |
| UI | 作らない。自然言語の質問を CLI で渡し、回答を JSON で受け取る |

データに仕込んだ「スキーマだけでは決められない論点」：

- EC の計上日（注文日ではなく出荷日）、キャンセル、未出荷
- EC の時刻は UTC で保存されている（深夜に出荷したものは、UTC では前日になる）
- 店舗の金額は値引き後の税込（税抜に換算する。値引きの参考列は二重に引かない）
- 返品の計上時期（v1 は返品日、v2 は元の売上日に遡る）
- 1人が複数の EC アカウントを持つ。EC と店舗は共通会員IDで突き合わせる
- 非会員（ゲスト購入、カードなしの店舗購入）
- 退会会員（状態を表す指標からは除き、行動を表す指標には含める）

## 3. 比較する方式

| ID | 方式 | 知識の置き場所 |
|---|---|---|
| A | DBスキーマのみ | なし（スキーマと基準日だけ） |
| B | DBスキーマ＋プロンプト | 業務定義と分析手順をシステムプロンプトに書く |
| C | Agent Skills | 業務定義と分析手順を Skill に入れる（手順は本文、定義は `references/`） |
| D | Semantic Catalog | 業務定義を Analytics Labs の Semantic Catalog に入れる（AI が生成し、人がレビュー）。手順は製品付属の Skill だけ |
| E | Skills＋Catalog | 意味は Catalog に、手順は Skill に置く。定義は重複させない |

### 3.1 情報の同等性

- B〜E の業務定義は、どれも `docs/business-manual.md` 1章の同じ文面から `scripts/build_materials.py` で機械的に作る。
- 分析手順（2章）は B と C に全部入る。E には 2.1 と 2.3 だけが入る。2.2 の SQL レシピは定義を言い直したもので、E では Catalog が持つべき意味と重なるため入れない。D には業務の手順を入れない。
- この差は意図したもので、次の比較ができるようにしている。
  - C と E：定義の置き場所（Skill か Catalog か）の違い
  - D と E：業務手順の Skill を足す効果
  - B と C：同じ文面を常にコンテキストに入れるか、段階的開示にするかの違い

### 3.2 実行条件の統一

`docs/feasibility.md` の3章を参照してください。モデル、組み込みツール、問い合わせ経路、DB 権限、時間・行数の上限、基準日、回答形式は全方式で同じです。違いは run ごとに `run_meta.json` に記録します。

## 4. 評価データ

- 30問（`datasets/questions/questions.json`）
  - 通常 8問（N01〜N08）
  - 複雑な業務ルール 8問（R01〜R08）
  - 複数DB横断 6問（X01〜X06）
  - 曖昧 4問（Q01〜Q04）
  - 定義なし 4問（U01〜U04）
- 正解は `evaluation/reference/metrics.py` が CSV から直接計算する。評価対象AIとも DB とも独立している。`evaluation/reference/check_reference_sql.py` が、読み取り専用ユーザーで各 DB に参照 SQL を実行し、DB 経由の値と照合する。
- 正解は v1 と v2 で別のファイル（`evaluation/ground_truth/v1.json`、`v2.json`）。各問に、よくある誤りで計算した値（distractor）を付け、誤答原因の分類に使う。
- 人による確認：`human_verified` フィールドを人が確認したときに `true` にし、確認者を記録する（未実施）。
- 正解の隔離：試行の作業ディレクトリは `/tmp/semcat-runs/` の下に新しく作る。プロジェクト本体はそこに入らない。Read は作業ディレクトリの外を拒否され（`dontAsk`）、Bash は `sql` か `scalardb-analytics` のラッパーしか実行できない。

## 5. 計測項目

| 指標 | 取り方 |
|---|---|
| 回答精度 | `evaluation/score.py` が outcome を correct、clarification_ok、incorrect、execution_failure に分ける |
| 難易度別の結果 | 質問カテゴリ別の正答率（`evaluation/summarize.py`） |
| SQL 実行成功率 | ツールラッパーのログ（`sql_log.jsonl`）。成功件数と総数 |
| 業務ルール準拠 | 正答なら 1、distractor に一致したら 0、どちらでもなければ空欄（人が確認する） |
| 再現性 | 同じ質問×方式の5試行で、回答（status と value）が最頻値と一致した割合 |
| トークン・時間 | `claude -p` の result イベントの `usage`（input は input＋cache_creation＋cache_read）、実行時間はランナーが測った経過時間 |
| 知識構築工数・人の確認・修正工数 | `results/effort_log.csv`（人の分数、レビュー件数、修正件数、LLM 呼び出し回数とトークン） |
| 成果物の変更量 | `scripts/effort_diff.py`（v1 から v2 で変わったファイル数と行数）、Catalog の前後のスナップショット（`scripts/catalog_snapshot.py`） |
| 欠測 | 取れなかった値は空欄にし、失敗も除外せず数える |

曖昧な質問（Q）は、確認を返すか、前提を明示して用意した解釈のどれかと一致する値を返せば正解です。定義なしの質問（U）は、回答保留か確認を返せば正解で、推測の定義で答えると誤答（`invented_definition`）です。

## 6. 追加検証

### 6.1 業務定義の変更（v1 → v2）

- 変更点：優良顧客の基準額を 100,000円から 150,000円に上げる。返品を返品日の期間ではなく元の売上の計上日に遡って控除する。
- v2 で正解が変わる質問：N01、N04、N05、R03、R04、R06、X01、X02、X03、X05
- 測るもの：
  - 方式ごとの更新作業（変更ファイル数・行数。D・E は用語集の再登録と Catalog の再レビュー件数、所要時間）
  - 更新後の正答率
  - 旧定義による誤答率（`stale_definition`。v2 の試行で v1 の正解と一致した割合）
- 手順：v1 の本試行を終える → 業務マニュアルの v2 パッチを各方式に反映し、作業を `effort_log.csv` に記録する → v2 で本試行を行う。

### 6.2 新しいデータソースの追加（設計のみ・未実施）

- シナリオ：第3の DB としてポイント管理システム（PostgreSQL）を追加し、「ポイント利用額は値引きとして扱う」という定義を加える。
- 測るもの：方式ごとの作業。スキーマの追加、ソースの登録（D・E は `source register`、A〜C はワークスペースの登録とツール説明の更新）、定義の追加、Catalog の再構築・レビュー。それぞれの工数を記録する。
- 未作成のもの：データ生成、定義、質問（`docs/constraints-and-open-issues.md`）。

## 7. セキュリティ

- 架空データだけを使う（会員のメールアドレスは `example.com` / `example.net`）。
- DB の権限：エージェントが使う `semcat_ro` は SELECT だけ。
  - PostgreSQL：`default_transaction_read_only = on`、`statement_timeout = 30s`
  - MySQL：`--max-execution-time=30000`
  - Labs が SELECT 1文以外を拒否する。エージェントに返すのは200行まで
- 秘密情報：`.env`（`scripts/init_env.sh` がランダムに生成する）、ワークスペース、`*.local.properties` は gitignore 済み。コミットするのは `.example` だけ。
- 正解データはエージェントの作業ディレクトリにもツールにも入れない（4章）。

## 8. 成果物

`README.md` の「ディレクトリ構成」を参照してください。
