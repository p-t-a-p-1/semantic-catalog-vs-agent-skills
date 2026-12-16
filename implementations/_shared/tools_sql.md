## 使えるツール

- `sql query "<SELECT 文>"`：SELECT を1文だけ実行し、JSON で結果を返します（最大200行。超えると `"truncated": true`）。実行時間の上限は30秒です。
- `sql tables`：登録されたデータソースのテーブルと列の一覧を返します。
- テーブルは `ソース.名前空間.テーブル` で指定します。EC・会員（PostgreSQL）は `ec.public.<table>`、店舗・商品（MySQL）は `store.store_db.<table>` です。1つの SELECT で両方を結合できます。
- SQL の方言は DuckDB です（ScalarDB Analytics Labs の Query Engine が実行します）。
- スキーマは作業ディレクトリの `schema.md` にもあります。
