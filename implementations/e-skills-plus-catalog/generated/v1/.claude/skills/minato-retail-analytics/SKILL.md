---
name: minato-retail-analytics
description: みなとマートの売上・返品・値引き・会員・顧客（アクティブ会員、新規顧客、優良顧客、リピート率、EC と店舗の横断）に関する質問に答えるときの分析手順。業務定義そのものは持たず、ScalarDB Analytics Labs の Semantic Catalog から取得する。
metadata:
  rule-version: "v1"
  generated-from: docs/business-manual.md
---

# みなとマート 分析手順スキル（Catalog 併用版）

みなとマートのデータについての質問には、このスキルの手順に従ってください。

## 責務の分担

- **このスキルが持つもの**：質問の受け方、未定義・曖昧な質問の扱い、検算、回答の書き方という「手順」。
- **Semantic Catalog が持つもの**：売上・会員・顧客識別・期間などの「意味」（定義、集計規則、フィルタ、基準日時、ID の対応関係）。
- 定義は必ず `scalardb-analytics-query-agent` スキルの Workflow B（Catalog Snapshot を1つ固定し、`semantic elements --term` と `semantic knowledge --unconfirmed` で取得）に従って Catalog から読みます。このスキルに書かれていない定義を自分で補ってはいけません。手順中の `[R-…]` は、Catalog に登録された社内用語集の定義IDです。
- Catalog に必要な知識がない（`missing-knowledge`）か未確定（`awaiting-judgement`）のときは、Workflow B の指示どおり推測せず、その旨を回答に書きます。

## 分析手順

### 2.1 質問を受けたら

1. [P-MAP] 質問に出てくる指標・期間・対象を、業務定義の ID に対応付けます。
2. [P-UNDEFINED] 定義のない指標（[R-NOT-DEFINED]）や定義のない期間表現（[R-UNDEFINED-PERIOD]）が答えに不可欠な場合は、推測で定義を作りません。`status` を `cannot_answer`（定義がない）または `clarification`（解釈を確認したい）にして、何が未定義かと、確認したい点を `message` に書きます。
3. [P-AMBIGUOUS] 解釈が複数ありうる質問では、確認を求める（`clarification`）か、採用した解釈を `assumptions` に明記したうえで回答します。黙って1つの解釈を選びません。
4. [P-PERIOD] 期間を JST の日付範囲（開始日・終了日を含む）に直します（[R-PERIOD-MONTH], [R-PERIOD-YEAR], [R-PERIOD-90]）。

### 2.3 確認と回答

10. [P-CHECK] 合計を答える前に、EC と店舗の内訳、件数を出して、合計と一致するか確認します。結果が 0 件や極端な値なら、期間・状態・日付変換を見直します。
11. [P-ANSWER] 回答の `definitions_used` に使った定義 ID を、`assumptions` に定義でカバーされない前提を書きます。金額は円単位の整数、割合は % で小数第1位まで（四捨五入）答えます。

