# draft.md のファクトチェック表

記号：v1 = `results/runs/pilot-haiku-abc-v1-r2/`、v2 = `results/runs/main-haiku-abc-v2/`。集計は Python の標準ライブラリで各 CSV / JSONL を読んで行った（`csv`、`json`、`statistics.median`）。

## 実行条件・データ

| 記事の記述 | 値 | 出典 | 求め方 |
|---|---|---|---|
| Analytics Labs の発表日 | 2026-11-25 | `docs/feasibility.md` L1 | 転記 |
| ライセンス、リリース、配布物、Java 25 | Apache 2.0、v2026.11.24、osx_arm64 / linux_amd64 / linux_arm64 | `docs/feasibility.md` L2〜L4 | 転記 |
| 対応ソース | PostgreSQL、MySQL | `docs/feasibility.md` L6 | 転記 |
| CLI、MCP/REST なし、REST/gRPC/Flight SQL は Planned | | `docs/feasibility.md` L7 | 転記 |
| 付属 Skill とプラグインのコマンド | `scalardb-analytics-query-agent`、`:setup` `:build` `:ask` `:status` | `docs/feasibility.md` L8 | 転記 |
| Catalog 構築の流れ、Snapshot・Fact の引用、認証未実装 | | `docs/feasibility.md` L9〜L13 | 転記 |
| 確認日 | 2026-12-15 | `docs/feasibility.md` 冒頭 | 転記 |
| データのシード・期間 | 20261130、2024-07-01〜2026-06-30 | `docs/requirements.md` 2章 | 転記 |
| 会員 1,500、EC 注文 約5,500、店舗購入 約14,000 | | `docs/constraints-and-open-issues.md` 4章 | 転記 |
| 質問30問、カテゴリ別 8/8/6/4/4 | | `datasets/questions/questions.json` | category を数えた |
| モデル、effort | `global.anthropic.claude-haiku-5-5`、medium | v1・v2 の `run_meta.json` | 転記 |
| Claude Code のバージョン | v1 2.1.347、v2 2.1.348 | v1・v2 の `run_meta.json` の `claude_version` | 転記 |
| 実行日 | v1 2026-12-15、v2 2026-12-16 | `run_meta.json` の `started_at`（UTC 09:05 と 04:32。JST でも同日） | 転記 |
| SQL の制限 | 30秒、200行 | `run_meta.json` の `sql_limits` | 転記 |
| 各 run 90件 | 90 | v1・v2 の `results.csv` | 行数 |
| システムプロンプトの長さ | A・C 1,138文字、B 7,011文字（v1）。v2 の B は 7,083 | `run_meta.json` の `method_conditions.*.system_prompt_chars` | 転記 |
| C の30試行すべてで Skill を呼び出した | v1 30/30、v2 30/30 | v1・v2 の `answers.jsonl` の `tool_uses` | method=C で `name == "Skill"` を含む試行を数えた（呼ばれたのはすべて `minato-retail-analytics`） |
| 除外した run | `pilot-haiku-abc-v1` は90件すべて SQL 失敗、`main-haiku-abc-v1` は 29/270 で中断 | `results/runs/pilot-haiku-abc-v1/INVALID.md`、`results/runs/main-haiku-abc-v1/INCOMPLETE.md` | 転記 |

## 正答率・カテゴリ別

| 記事の記述 | 値 | 出典 | 求め方 |
|---|---|---|---|
| v1 の正答/確認・保留/誤答 | A 5/1/24、B 22/7/1、C 21/7/2 | v1 `results.csv`（`figures/outcomes.csv` と一致） | method ごとに outcome を数えた |
| v2 の正答/確認・保留/誤答 | A 6/1/23、B 21/7/2、C 23/7/0 | v2 `results.csv`（`figures/outcomes.csv` と一致） | 同上 |
| 実行失敗 0件 | 0 | 同上 | outcome = execution_failure を数えた |
| 正答率 | v1 A 20.0%、B 96.7%、C 93.3%／v2 A 23.3%、B 93.3%、C 100.0% | 同上 | (correct + clarification_ok) ÷ 30。例：B v1 = 29/30 |
| カテゴリ別の表 | 本文の表のとおり | v1・v2 `results.csv` と `questions.json` | question_id からカテゴリを引き、correct + clarification_ok を数えた |
| A は定義なし4問中3問で定義を作った | v1・v2 とも 3 | `results.csv` の error_category | A で `invented_definition` を数えた |
| 曖昧な質問：B・C は1問を前提つき回答、3問を確認 | v1・v2 とも correct 1、clarification_ok 3 | `results.csv` | カテゴリ ambiguous の outcome を数えた |

## トークン・時間（中央値、各30試行）

| 方式 | 値 | 出典 | 求め方 |
|---|---|---|---|
| v1 入力 | A 90,702.5 → 90,703、B 62,507.5 → 62,508、C 86,713 | v1 `results.csv` の `input_tokens` | `statistics.median`。.5 は四捨五入して記事に記載 |
| v1 出力 | A 4,599、B 3,375.5 → 3,376、C 4,144 | 同 `output_tokens` | 同上 |
| v1 経過時間 | A 71.9秒、B 36.6秒、C 34.7秒 | 同 `latency_ms` | 中央値 ÷ 1000、小数第1位 |
| v2 入力 | A 96,430.5 → 96,431、B 62,055、C 80,724 | v2 `results.csv` | 同上 |
| v2 出力 | A 4,789、B 3,390、C 3,443 | 同上 | 同上 |
| v2 経過時間 | A 61.8秒、B 32.8秒、C 30.1秒 | 同上 | 同上 |
| 入力トークンに cache を含む | input + cache_creation + cache_read | `docs/constraints-and-open-issues.md` 2章7 | 転記 |
| v1 の約1,000秒の4試行と API 時間 32〜64秒 | N04-B 1,011.9秒（API 32.5秒）、U01-C 1,003.6秒（49.2秒）、Q02-C 1,036.1秒（64.0秒）、X05-A 965.9秒（63.4秒） | v1 `answers.jsonl` の `latency_ms`、`api_duration_ms` | latency_ms > 200,000 を抽出（X01-C の 222.9秒は API 時間も 220.9秒なので除外） |
| v2 の878秒の試行 | X03-A 878,267 ms | v2 `results.csv` | 同上 |

## 誤答の分類

| 記事の記述 | 値 | 出典 | 求め方 |
|---|---|---|---|
| A v1 の内訳 | unclassified 14、invented_definition 3、ambiguous_without_assumption 3、recognition_date 2、returns_ignored 1、unnecessary_clarification 1 | v1 `results.csv` | A かつ incorrect の error_category を数えた |
| A v2 の内訳 | unclassified 14、invented_definition 3、ambiguous_without_assumption 3、recognition_date 2、unnecessary_clarification 1 | v2 `results.csv` | 同上 |
| v1 の unclassified 合計 17（A 14、B 1、C 2） | | v1 `results.csv` | 同上 |
| B・C の誤答 v1 3件、v2 2件（すべて unclassified） | v1 B-R04、C-R04、C-R03／v2 B-X01、B-X02 | v1・v2 `results.csv` | B・C かつ incorrect を抽出 |
| R04 の正解・回答 | 正解 74,100（v1）、回答 104,550、出荷済み 108,600、4月出荷分の返品 4,050 | v1 `results.csv` の expected / actual_answer（assumptions と message） | 転記 |
| R04 の返品 34,500 = 4,050 + 30,450 | | `datasets/generated/csv/postgres/ec_orders.csv`、`shipments.csv`、`ec_returns.csv` | 注文日（JST）が2026年3月、返品日（JST）が2026年4月の返品の refund_amount を合計し、出荷月で分けた。v1 の正解 74,100 = 108,600 − 34,500 と一致（`evaluation/ground_truth/v1.json` の returns_ignored = 108,600） |
| C の R04 の「3月に出荷され…対象外」 | | v1 `results.csv` の actual_answer の message | 転記 |
| X01（v2 B）：SQL は22行、回答は21人 | | `results/runs/main-haiku-abc-v2/raw/main-haiku-abc-v2-X01-B-1.sql_log.jsonl`（1件目 `rows: 22`）、同 `.jsonl` の tool_result | 行数を確認 |
| X02（v2 B）：式と回答値の食い違い | 18,618,950 ÷ 5,848,600 − 1 = 218.3%、回答値 318.3 | v2 `results.csv` の actual_answer の message と value | 割り算を再計算（3.1835 − 1） |
| R03（v1 C）：119人から退会者2人を除いて117人 | | v1 `raw/pilot-haiku-abc-v1-r2-R03-C-1.jsonl` と actual_answer の message | 転記。distractor（v1.json）とは不一致を確認 |
| 以上の分類は筆者の分析 | | | 採点器の error_category はすべて unclassified |

## ルール変更

| 記事の記述 | 値 | 出典 | 求め方 |
|---|---|---|---|
| v2 の変更3か所 | R-RETURN、R-GOOD、P-RETURN | `docs/business-manual.md` 4章、`run_meta.json` の `_v2_patch` | 転記 |
| 正解が変わる10問 | N01、N04、N05、R03、R04、R06、X01、X02、X03、X05 | `evaluation/ground_truth/v2.json` の `changed_from_v1` | true の問を列挙 |
| 10問の正答数 v1→v2 | A 0→1、B 9→8、C 8→10 | `results/figures/change_test.csv` | v1・v2 `results.csv` からも再計算して一致 |
| B が落とした X01・X02、B と C が v2 で正解した R04、C が v2 で正解した R03 | | v1・v2 `results.csv` | 10問ごとに outcome を突き合わせた |
| A の v2 の唯一の正解が R04（104,550） | | v2 `results.csv` | 同上 |
| R03 の v2 の正解 58人 | 58 | `evaluation/ground_truth/v2.json` | 転記 |
| stale_definition 0件 | 0 | v2 `results.csv` の error_category | 数えた |
| 許容幅で v1 の正解と一致した v2 回答は B・C の R06 だけ | B・C とも 32.2 | v2 `results.csv`、`v1.json`、`v2.json`、`evaluation/score.py` の `match` | 10問×3方式の value を v1 の expected と、各問の tolerance で照合 |
| R06 の正解と許容幅 | v1 32.3、v2 32.2、tolerance 0.1 | `v1.json`、`v2.json` | 差 0.1 が `abs(v - expected) <= tol` を満たす |
| 生成物の差分 | B +3/−3（1ファイル）、C +3/−3（SKILL.md +1/−1、definitions.md +2/−2）、D・E の glossary.md +2/−2 | `results/smoke/effort_artifact_diff.csv` | 転記。rule-version 行を除く点は `scripts/effort_diff.py` の35〜36行目 |
| 人の作業時間の記録なし | | `results/effort_log.csv`（ヘッダー行のみ） | 行数を確認 |

## 限界

| 記事の記述 | 出典 |
|---|---|
| D・E 未検証、用語集 v1 登録まで済み | `docs/constraints-and-open-issues.md` P3、`docs/feasibility.md` B1 |
| カタログ消失と名前付きボリュームでの対処、`down -v` の注意 | 同 P1、P2 |
| ディスク満杯、Docker 停止、MySQL イメージの破損と復旧 | `docs/feasibility.md` B2 |
| `human_verified: false` | `evaluation/ground_truth/v1.json`、`v2.json` |
| 会員登録が均等分布で前年比が大きい | `docs/constraints-and-open-issues.md` 4章 |
| DuckDB の方言 | 同 2章8 |
| 計画は5試行 | `docs/requirements.md` 5章、`docs/experiment-plan.md` |
