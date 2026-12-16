# 制約・未解決事項

記事の「9. 考察」の「比較条件の差と限界」に使います。

## 1. 未実施のもの

| # | 内容 | 状態 | 残っている手順 |
|---|---|---|---|
| O1 | D・E の Semantic Catalog の構築とレビュー | 未実施（`docs/feasibility.md` ブロッカー B1） | `scripts/labs_setup.sh semantic v1` → Claude Code で `/scalardb-analytics:build`（人がレビューに答える）→ `scripts/catalog_snapshot.py --label after-build-v1` → 工数を `results/effort_log.csv` に記録 |
| O2 | 本試行（30問×5方式×5試行＝750件） | 未実施。スモークの `claude -p` は3回まで | README の「本試行」 |
| O3 | 変更試験（v2） | 知識の生成と正解まで用意済み。試行は未実施 | v1 の本試行の後、`scripts/labs_setup.sh semantic v2`（用語集を新しい版として登録）→ 再レビュー → `run_trials.py --rule-version v2` |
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
| P3 | D・E（Semantic Catalog）の構築とレビューは、2026-12-16 の本試行までに行えなかった。ワークスペースの作成、ソースの登録、用語集 v1 の登録までは済んでいる（スナップショット `before-build-v1`）。`/scalardb-analytics:build` は未実行 | 本試行と変更試験は A・B・C だけで行う（`main-haiku-abc-v1`、`main-haiku-abc-v2`）。記事では、D・E は未検証と明記する。ScalarDB Analytics Labs の機能を説明するのは公式資料の範囲にとどめ、効果は主張しない。構築とレビューが済めば、同じ手順で D・E を追加できる |

