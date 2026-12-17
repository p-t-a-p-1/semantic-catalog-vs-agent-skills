# D・E（Semantic Catalog）の試行結果のまとめ

## 前提（結果を読む前に）

- **各質問1試行（n=1）。** 30問×1回なので、1〜2問の差は偶然の範囲に入る。一般化しない。
- **D・E は A・B・C と別の条件で動く。** D・E のエージェントは定義を Semantic Catalog から読み、SQL もガード（`scripts/agent_tools/labs_guard.py`）経由で `scalardb-analytics` に投げる。B・C のように用語集の文面がそのまま届くわけではない。
- **Catalog のレビューは人ではなく AI がした。** 著者の許可のもと、Claude が semantics owner を代行した。判断の根拠は `docs/business-manual.md` だけで、正解・参照解・サンプル・試行結果は読んでいない（`catalog_review_log_v1.md`、`_v2.md`）。人がレビューした Catalog の結果ではない。
- **実行日が違う（時刻は JST）。** A・B・C v1（`pilot-haiku-abc-v1-r2`）は 12-15 18:05、A・B・C v2（`main-haiku-abc-v2`）は 12-16 13:32、D・E v1（`main-haiku-de-v1`）は 12-16 22:20、D・E v2（`main-haiku-de-v2`）は 12-16 23:37〜12-17 00:30。モデルはすべて Haiku 5.5（Bedrock）。
- D・E v1 は snapshot 402、v2 は snapshot 411 を参照した（回答中の引用で確認）。

## 1. 事実

### 結果の件数（30問）

| 方式 | v1 正答 | v1 確認・保留 | v1 誤答 | v2 正答 | v2 確認・保留 | v2 誤答 |
|---|---|---|---|---|---|---|
| A スキーマのみ | 5 | 1 | 24 | 6 | 1 | 23 |
| B プロンプト | 22 | 7 | 1 | 21 | 7 | 2 |
| C Agent Skills | 21 | 7 | 2 | 23 | 7 | 0 |
| D Semantic Catalog | 5 | 5 | 20 | 7 | 4 | 19 |
| E Skills＋Catalog | 4 | 8 | 18 | 1 | 8 | 21 |

図：`results/figures/outcomes_all_v1.png`、`outcomes_all_v2.png`（CSV も同名）。

### 時間とトークン（中央値）

| 方式 | v1 時間(s) | v1 入力トークン | v1 出力 | v2 時間(s) | v2 入力トークン | v2 出力 |
|---|---|---|---|---|---|---|
| A | 71.9 | 90,702 | 4,599 | 61.8 | 96,430 | 4,789 |
| B | 36.6 | 62,507 | 3,375 | 32.8 | 62,055 | 3,390 |
| C | 34.7 | 86,713 | 4,144 | 30.1 | 80,724 | 3,443 |
| D | 49.6 | 260,979 | 6,464 | 49.1 | 307,657 | 6,536 |
| E | 29.1 | 225,104 | 3,361 | 34.3 | 261,430 | 4,412 |

入力トークンは input＋cache_creation＋cache_read の合計。

### 誤答の分類

| 方式 | v1 | v2 |
|---|---|---|
| D | unclassified 9, recognition_date 3, unnecessary_clarification 3, returns_ignored 2, ambiguous_without_assumption 2, new_customer_by_join_date 1 | unclassified 11, ambiguous_without_assumption 3, recognition_date 2, returns_ignored 1, new_customer_by_join_date 1, unnecessary_clarification 1 |
| E | unnecessary_clarification 18 | unnecessary_clarification 19, unclassified 2 |

E の誤答のほとんどは、「Catalog に Measure・定義がない」として `cannot_answer` を返したもの。

### ルール変更で答えが変わる10問

対象：N01, N04, N05, R03, R04, R06, X01, X02, X03, X05。表の値は正答数。

| 方式 | v1 | v2 |
|---|---|---|
| A | 0 | 1 |
| B | 9 | 8 |
| C | 8 | 10 |
| D | 1 | 1 |
| E | 1 | 0 |

D・E の正答は、v1 では D が R06、E が X03 だった。v2 では D が R03 だけ。図：`results/figures/change_test.png`。

### Catalog の読み取りと Bash の拒否

| run | 方式 | Catalog を読めた試行 | Bash 呼び出し | うち拒否 | 拒否が起きた試行 | Skill を使った試行 |
|---|---|---|---|---|---|---|
| de-v1 | D | 30/30 | 326 | 49 | 29 | — |
| de-v1 | E | 30/30 | 241 | 36 | 26 | 29 |
| de-v2 | D | 26/30 | 359 | 45 | 25 | — |
| de-v2 | E | 30/30 | 253 | 44 | 27 | 29 |

拒否されたのは、パイプ・リダイレクト・`cd &&`・`for` を含む複合コマンド（`--allowedTools "Bash(scalardb-analytics:*)"` と `dontAsk` による）。A・B・C v1 は Bash 386 回のうち拒否 4 回。拒否のあとで「Bash が使えない」として回答を諦めた試行がある（例：v1 の D Q01、E N05・Q02・X06）。v1・v2 とも run としてのエラー（タイムアウト・異常終了）は0件。

### Catalog の中身（v1、snapshot 402）

- 確定 514、中核の述語の欠落 266。
- Measure は `member-count` の1件だけ。Dimension は calendar と good-customer。業務用語は5件。
- 売上・返品額・値引き額・リピート率・新規顧客などは、Measure としては入らなかった。

### レビューの工数（`results/effort_log.csv`）

| 行 | 確認した項目 | 修正した項目 | agent_minutes | LLM 呼び出し | 入力トークン | 出力トークン |
|---|---|---|---|---|---|---|
| DE-v1-build-review | 95 | 13 | 119 | 457 | 50,875,993 | 1,177,518 |
| DE-v2-change-review | 3 | 3 | 8 | 16 | 153,423 | 24,190 |

v1 の 119分は、経過時間 138分から Mac のスリープ中の約19分を引いたもの。トークンは Labs の Generator（Haiku 5.5）の分で、代行した Claude 自身の分は含まない。

### 途中で起きた問題と対処（詳細は `docs/constraints-and-open-issues.md` の P4〜P10）

- Haiku の JSON の崩れで構築タスクが失敗した。アダプタにフェンス除去、再試行、修復スクリプトを入れて対処した。
- policy-evaluation 3件はプロンプトが 1M トークンを超えて失敗し、そのまま残した。
- 修正13件のうち9件は、製品側で改訂候補にならなかった。
- 用語集 v2 を登録しても再評価が自動では起きなかった。feedback で3件の再検討を依頼して対処した。
- ガードが `--sql=` 形式を受け付けず、標準入力の待ちで止まった。修正し、途中の run は破棄した。
- Mac のスリープで試行が止まった。`caffeinate` 下でやり直し、途中の run は破棄した。

破棄した部分実行は `/tmp/semcat-build/aborted/` にあり、集計には含めていない。回答や採点には手を入れていない。

## 2. 解釈（著者の判断を要する）

- **今回の条件では、D・E は B・C よりはっきり悪い。** 正答は B・C の 21〜23 に対し、D は 5〜7、E は 1〜4。A（スキーマのみ）とほぼ同じ水準だった。n=1 でも、この差は偶然の範囲を超えている。
- **変更への追従でも D・E は B・C に届かない。** C は v2 で 10問中10問を正答した。D・E は 0〜1問だった。D・E の v2 は Catalog の改訂（3件）を反映しているはずだが、もとの v1 Catalog に売上系の Measure がないため、改訂が効く余地がほとんどなかったとみられる。
- **主な原因は Catalog の欠けにあるとみられる。** 用語集にある定義の多くが Measure・述語として確定まで届かなかった（欠落 266、修正の取りこぼし 9件、1M トークン超えの3件）。E は Skill の指示に従い、「定義がないものは答えない」として保留を返した。D は定義のないまま推測で集計し、誤った。どちらも、エージェントに届いた情報が B・C より少ないことと矛盾しない。
- **Bash の拒否も D・E に不利に働いた。** A・B・C と同じ権限設計だが、D・E は複合コマンドで Catalog を読もうとするため拒否が多い。拒否のあとで回答を諦めた試行がある。
- **トークンは D・E が B・C の約3〜5倍。** Catalog の読み取りでターンが増えるため（§2-3 の条件差）。E の時間は B・C と同程度で、早く保留を返したためとみられる。
- **この結果から製品の効果は主張できない。** レビューは AI の代行で、Haiku 5.5 の Generator と製品側の制約に強く左右された。人が丁寧にレビューした Catalog や、より強いモデルの Generator では結果が変わりうる。記事では「この条件で試した結果」として書き、一般化しない。
