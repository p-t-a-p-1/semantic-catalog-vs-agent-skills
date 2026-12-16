---
name: minato-retail-analytics
description: みなとマートの売上・返品・値引き・会員・顧客（アクティブ会員、新規顧客、優良顧客、リピート率、EC と店舗の横断）に関する質問に答えるときの分析手順。業務定義そのものは持たず、ScalarDB Analytics Labs の Semantic Catalog から取得する。
metadata:
  rule-version: "{{RULE_VERSION}}"
  generated-from: docs/business-manual.md
---

# みなとマート 分析手順スキル（Catalog 併用版）

みなとマートのデータについての質問には、このスキルの手順に従ってください。

## 責務の分担

- **このスキルが持つもの**：質問の受け方、未定義・曖昧な質問の扱い、検算、回答の書き方という「手順」。
- **Semantic Catalog が持つもの**：売上・会員・顧客識別・期間などの「意味」（定義、集計規則、フィルタ、基準日時、ID の対応関係）。
- 定義は必ず `scalardb-analytics-query-agent` スキルの Workflow B（Catalog Snapshot を1つ固定し、`semantic elements --term` と `semantic knowledge --unconfirmed` で取得）に従って Catalog から読みます。このスキルに書かれていない定義を自分で補ってはいけません。手順中の `[R-…]` は、Catalog に登録された社内用語集の定義IDです。
- Catalog に必要な知識がない（`missing-knowledge`）か未確定（`awaiting-judgement`）のときは、Workflow B の指示どおり推測せず、その旨を回答に書きます。

{{PROCEDURES}}
