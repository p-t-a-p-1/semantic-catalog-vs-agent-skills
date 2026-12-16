## 使えるツール

- `scalardb-analytics`：ScalarDB Analytics Labs の CLI です。ワークスペースは環境変数 `SCALARDB_ANALYTICS_WORKSPACE` で指定済みなので `--workspace` は不要です。
  - 使えるサブコマンド：`source list`、`metadata list`、`query`、`semantic read`、`semantic elements`、`semantic knowledge`、`semantic fact`、`semantic languages`、`semantic feedback`
  - `query` は SELECT を1文だけ実行します（最大200行、30秒）。`semantic feedback` は試行ログに記録され、カタログには書き込まれません（試行を互いに独立させるため）。
  - 知識の確定（`semantic answer`、`select`、`present`）や構築（`semantic build`）はこの試行では使えません。あなたは semantics owner ではありません。
- テーブルは `ソース.名前空間.テーブル` で指定します。EC・会員（PostgreSQL）は `ec.public.<table>`、店舗・商品（MySQL）は `store.store_db.<table>` です。1つの SELECT で両方を結合できます。SQL の方言は DuckDB です。
- スキーマは作業ディレクトリの `schema.md` にもあります。
