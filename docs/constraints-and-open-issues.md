# 制約・未解決事項

記事の「9. 考察」の「比較条件の差と限界」に使います。

## 1. 未実施のもの

| # | 内容 | 状態 | 残っている手順 |
|---|---|---|---|
| O1 | D・E の Semantic Catalog の構築とレビュー | 2026-12-16 に実施。レビューは人ではなく Claude が owner 代行で行った（P3） | 人のレビューで作り直す場合は同じ手順（`labs_setup.sh semantic v1` → `semantic build` → review/present/answer → `catalog_snapshot.py --label after-build-v1` → `effort_log.csv`） |
| O2 | 本試行（30問×5方式×5試行＝750件） | 未実施。スモークの `claude -p` は3回まで | README の「本試行」 |
| O3 | 変更試験（v2） | A・B・C は `main-haiku-abc-v2`、D・E は `main-haiku-de-v2`（AI 代行レビュー、各1試行）で実施 | v1 の本試行の後、`scripts/labs_setup.sh semantic v2`（用語集を新しい版として登録）→ 再レビュー → `run_trials.py --rule-version v2` |
| O4 | 新データソースの追加試験 | 設計だけ（`docs/requirements.md` 6.2） | ポイント DB の生成、定義の追加、質問の追加 |
| O5 | 正解の人による確認 | `human_verified: false` | 担当者が `evaluation/ground_truth/*.json` を確認し、`human_verified_by` を記録する |
| O6 | 製品全体の経路（プラグインの `/scalardb-analytics:ask`、feedback を書き込む） | 未実施 | 主比較とは別の run として行い、試行の独立性が崩れることを明記する |

## 2. 比較条件の差（避けられないもの）

1. **D・E は人のレビューの質に依存する。** 構築では、Catalog の Generator が提示した候補を人が確定する。レビュアーが業務マニュアルを見ながら答えるかどうかで、結果が変わる。記録する項目：レビュアー、参照した資料、確定・却下・修正の件数。
2. **D・E の Catalog に、定義がそのまま入るとは限らない。** B・C は文面がそのまま届く。D・E は Fact に変換されたものが届く。「同等の情報」は入力（用語集）では揃っているが、エージェントに届く時点では揃っていない可能性がある。欠落した定義は `catalog_snapshot.py` の出力から列挙する。
3. **ツールの差。** D・E は Catalog を読むサブコマンドを使えるぶん、ターン数とトークンが増えやすい。トークンと時間の比較では、この差を割り引いて考える。
4. **feedback の扱い。** 試行を独立させるため、D・E の `semantic feedback` は Catalog に書き込まない。製品が想定する「使いながら改善する循環」は、この比較には入らない。
5. **Skill の発動。** C・E の Skill は、モデルが description を見て自分で使うかどうか決める。使われなかった試行も失敗として数え、`tool_uses` に Skill の呼び出しがあったかを記録する。
6. **JSON 出力。** 指示では `--output-format json` だが、ツール呼び出しと起動時のツール・スキル一覧も記録するため `stream-json --verbose` を使っている。最後の `result` イベントは `json` の出力と同じオブジェクトで、時間とトークンはそこから取る。
7. **トークンの数え方。** `input_tokens` は input＋cache_creation＋cache_read の合計。内訳は `answers.jsonl` の `usage_raw` に残している。
8. **SQL の方言。** 全方式が DuckDB の方言で書く（Labs の Query Engine）。PostgreSQL や MySQL を直接使う場合とは、関数などが一部違う。

## 3. 製品の制約（Analytics Labs 2026.11.24 時点）

- インターフェースは CLI だけ。MCP、REST、gRPC、Flight SQL は未実装（Planned）。
- 対応ソースは PostgreSQL と MySQL だけ。
- 認証は未実装。確定者は CLI を実行した人として記録される。エージェントが確定しないことは Skill の指示だけで守られている。
- `claude` アダプタは `claude-` で始まるモデルIDしか受け付けない。Bedrock の ID（`global.anthropic.…`）では `command` アダプタを使う（`scripts/labs_llm_command.sh`）。
- 起動に Java 25 が必要。この Mac の既定は Java 21 なので、`.tools/jdk/` にプロジェクト専用の JDK を置いた。
- 公式ドキュメントサイトに Labs のページはない。一次情報は GitHub リポジトリだけ。

## 4. データの制約

- 架空データで、規模は小さい（会員 1,500、EC 注文 約5,500、店舗購入 約14,000）。性能の比較には使えない。
- 会員の登録が2年間に均等に分布するため、売上の前年比はかなり大きい（EC は＋217%）。実在企業の傾向を表すものではない。
- タイムゾーンの論点（深夜出荷）が月の境界をまたぐ件数は少ない。そのため N01 などでは、誤りの値と正解の差が小さい（数百円）。採点は ±0.5円で判定するので区別はできる。

## 5. 既知の課題

- `catalog_snapshot.py` は Labs の出力を解釈せずに保存する。件数の集計方法は、構築後に実際の出力を見て決める。
- 採点器の `entity` と `ranking` の別名照合は、部分一致で判定している。表記の揺れがひどい回答は `format_error` か `unclassified` になる。人が確認する。
- `unclassified` の誤答は人が原因を分類する（`notes` に追記）。

## 2026-12-15 の試験運転で見つかった問題

| ID | 内容 | 対処・状態 |
|---|---|---|
| P1 | Analytics Labs のカタログ（登録ソースと Semantic Catalog）は、PostgreSQL コンテナ内の `labs_catalog` に保存される。compose は名前付きボリュームを使っていないため、`docker compose down` のあと `up` するとカタログが消える。ただし `workspace.json` は残る。そのため 90件の試験運転 `pilot-haiku-abc-v1` が、すべて `EXECUTION_FAILED` で無効になった | `labs_setup.sh` で、カタログが失われた plain ワークスペースを作り直すようにした。`run_trials.py` には preflight を追加した。結果は `results/runs/pilot-haiku-abc-v1/INVALID.md` |
| P2 | D・E では、人がレビューした Semantic Catalog も P1 と同じ理由で消える | 対処済み（2026-12-16）。PostgreSQL と MySQL のデータを名前付きボリューム（`ec-pg-data`、`store-mysql-data`）に保存するようにした。`docker compose down` では消えない。`down -v` はカタログも初期化するので、D・E の構築後には使わない |
| P3 | D・E（Semantic Catalog）の構築とレビューは、2026-12-15 の時点では行えなかった | 2026-12-16 に実施。著者の許可のもと、Claude が semantics owner を代行してレビューした（判断の根拠は `docs/business-manual.md` だけ。正解・参照解・サンプル・試行結果は読んでいない）。記録は `results/catalog_review_log_v1.md`・`_v2.md`、工数は `results/effort_log.csv`（`claude（owner代行）`）。試行は `main-haiku-de-v1`・`main-haiku-de-v2`（各1試行）。A・B・C v1 は 12-15、D・E は 12-16 の実行。結果は `results/de_summary.md`。人がレビューした Catalog の結果ではないことを記事に明記する |

| P4 | Labs の `command` アダプタ経由の Haiku 5.5 は、コードフェンス付きや括弧の余った JSON、指定と違う形の JSON を返すことがあり、構築タスクが失敗した | `scripts/labs_llm_command.sh` にフェンス除去・再試行（最大4回）・`scripts/labs_llm_json_repair.py`（余分な括弧の除去と形の検査。最後の試行では形の合わない述語を捨てる）を入れた。捨てた述語は欠落として Catalog に残る |
| P5 | policy-evaluation タスク3件（349・355・357）は、プロンプトが約104万トークンで 1M の上限を超え、失敗のまま残った | モデルや条件を変えないと解消できないため、そのままにした。該当候補は未確定のまま |
| P6 | 修正（correction）13件のうち9件は、correction-interpretation が文面を解釈できず（"wording gave neither…" など）改訂候補にならなかった | 製品・モデル側の制約として記録（`catalog_review_log_v1.md`）。v1 Catalog は確定 514、中核述語の欠落 266、Measure は `member-count` の1件だけ |
| P7 | 用語集 v2 を登録しても、既存の Fact は自動で再評価されなかった | owner 代行として古い Fact を探し、`semantic feedback --purpose constructing-the-catalog --related-fact` で3件の再検討を依頼し、改訂候補3件に同意した（`catalog_review_log_v2.md`） |
| P8 | D・E のガード（`scripts/agent_tools/labs_guard.py`）は `query --sql=…` 形式を受け付けず、引数なしの `query` は閉じない標準入力を待って約20分止まった | `--sql`/`--sql=`/`--file`/`--stdin` に対応し、標準入力はデータがあるときだけ読むよう修正。修正前の部分実行は破棄した（`/tmp/semcat-build/aborted/`、結果には含めない） |
| P9 | 長時間の試行中に Mac がスリープし、ストリームの途中切断とタイムアウト超えが起きた | 試行を `caffeinate -i -s -m` 下で最初からやり直した。破棄した部分実行は結果に含めない |
| P10 | D・E は `--allowedTools "Bash(scalardb-analytics:*)"` と `dontAsk` で動くため、パイプ・リダイレクト・`cd &&`・`for` を含む Bash は拒否される。v1 では Bash 567 回のうち 85 回（15%）が拒否され、60試行中 55 試行で1回以上起きた（A・B・C v1 は 386 回中 4 回）。拒否後に回答を諦めた試行もある | A・B・C と同じ権限設計なので条件は変えていない。D・E は複合コマンドで Catalog を読もうとするぶん不利に働く。記事では条件差として書く |
