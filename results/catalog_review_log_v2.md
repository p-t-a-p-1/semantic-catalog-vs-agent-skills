# Semantic Catalog レビュー記録（変更試験 v2）

## 誰が、何を根拠にレビューしたか

- v1 と同じく、**AI（Claude Opus 5.5）が semantics owner を代行した**（人の著者がこの実験に限って許可）。Catalog に登録した feedback と回答の文面には「（AI が semantics owner を代行して…）」と書いた。
- 根拠は `docs/business-manual.md` の「4. 変更試験：v2 の業務定義」の差し替え（`[R-RETURN]`、`[R-GOOD]`、`[P-RETURN]`）と、「v2 で変わらない定義：[R-RETURN-AMOUNT] は返品日の期間」の注記だけ。正解データ、質問の正解、`results/runs/*` の出力（v1 の D・E の結果を含む）はレビュー中に読んでいない。

## 手順（製品の想定する経路）

1. `uv run python scripts/catalog_snapshot.py --label before-build-v2`（Catalog Snapshot 402）。
2. `scripts/labs_setup.sh semantic v2`：v2 の用語集を、v1 と同じ入力資源（`input-resource:c15.1`）の新しい観測（`input-observation:c403.1`）として登録した。
3. watching build（`semantic build --watch`、v1 から動かし続けていた）が、登録を契機に `concept-inference`、`analytical-semantics-inference`、`identifier-correspondence-inference` などを実行した。どれも新しい候補を出さず（`commit: null`）、**v1 の定義に基づく確定済みの Fact は自動では見直されなかった**（review は空のまま）。
4. そこで owner として確定済みの知識を `semantic read --recursive` で読み、返品・優良顧客に関わる Fact を洗い出した。v2 で誤りになる確定済みの Fact は次の2つだった。
   - `dimension:good-customer/classification-rule`：「…購入金額が 100,000円以上の会員」（v1 の [R-GOOD]）。
   - `dataset:store.store_db.store_returns/row-inclusion`：「売上の控除は returned_at（返品日）が期間内にある行だけを対象とし、元の購入の期間には遡りません」（v1 の [R-RETURN]。v1 のレビューでは policy-evaluation モデルが自動で確定していた）。
   EC の返品の計上期間は、v1 で `ec_returns` の row-inclusion が失われていた（v1 の記録の問題 5）ため、Catalog のどこにも書かれていなかった。
5. 製品の Skill が「Fact が誤っているとき」に使う経路として、`semantic feedback --purpose constructing-the-catalog --related-fact <fact>` を3件登録した（優良顧客、店舗返品、EC 返品の概念 `concept:ec-return` の meaning）。前の2件は correction-interpretation が改訂候補を作り、review に出た。EC 返品の1件は「wording gave neither a revised value or scope」で候補にならなかったので、置き換える値を明示して1回だけ再登録し、候補になった。
6. review に出た3件をすべて承認し、review が空で created/running のタスクがないことを確かめた（Catalog Snapshot 411）。`uv run python scripts/catalog_snapshot.py --label after-build-v2`。

## 判断の一覧

| # | 対象 | 判断 | 根拠 | 内容 |
|---|---|---|---|---|
| 1 | `dataset:store.store_db.store_returns/row-inclusion/2`（`/1` を置き換え） | 承認 | v2 [R-RETURN]、v2 [P-RETURN] | 「売上の控除は元の購入の計上日（store_purchases と結合して purchased_at で判定）が指標の期間内にある行だけを対象（遡及控除）。返品日の期間では控除しない」。v2 の文と一致 |
| 2 | `dimension:good-customer/classification-rule/2`（`/1` を置き換え） | 承認 | v2 [R-GOOD] | 「購入金額が 150,000円以上の会員」。v2 の文と一致 |
| 3 | `concept:ec-return/meaning/2`（`/1` を置き換え） | 承認 | v2 [R-RETURN]、[R-RETURN-AMOUNT] | 「売上からの控除は、元の注文の出荷日（JST）の期間で行い、返品日の期間では控除しない。返品額は返品日の期間で数える」 |

登録した feedback（Fact の修正依頼）は4件（うち1件は改訂候補にならず再登録）。却下・保留はない。

## 変わらなかったもの・残った問題

- v2 で影響を受けうる他の確定済み Fact（`ec_returns.returned_at_utc` の meaning「返品日の判定元」、`store_returns.returned_at` の time-meaning など）は、返品額（[R-RETURN-AMOUNT]、v2 でも返品日の期間）の計算に引き続き正しいので触れなかった。
- 売上・返品控除を表す Measure は v1 と同じく Catalog に無い。v2 の返品ルールは Dataset の row-inclusion と概念の meaning の文としてだけ入っている。
- `semantic read` の counts は before/after とも confirmed 514（Fact の置き換えなので件数は変わらない）。

## 工数

- `agent_minutes` = 8 分（23:28:40〜23:36:59。スリープなし）。確定済み Fact の洗い出しは `semantic read --recursive` の出力（48MB）をスクリプトで「返品」「100,000」などの語で絞り込んで行った。
- 言語モデル呼び出し：16 回、入力 153,423 トークン（cache を含む）、出力 24,190 トークン、約 0.03 USD。
