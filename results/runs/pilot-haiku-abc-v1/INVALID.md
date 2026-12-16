# この試行は無効（比較に使わない）

- 実行: 2026-12-15 16:36〜18:1x、Haiku 5.5、30問 × A/B/C × 1回 = 90件
- 状態: 90件すべてで、テーブルを読む SQL が `EXECUTION_FAILED` で失敗した。SQL の失敗は計467回。`SELECT 1` だけは成功した。
- 原因: Analytics Labs のカタログは PostgreSQL コンテナ内の `labs_catalog` にある。スモークテストのあと `docker compose down` / `up` で DB コンテナを作り直したため、`workspace.json` は残ったままカタログ（登録ソース）が消えた。`labs_setup.sh` は `workspace.json` があれば登録を飛ばす作りで、この状態に気づけなかった。
- 対処: `labs_setup.sh` は、カタログが失われていれば plain ワークスペースを作り直す。`run_trials.py` は、claude を呼ぶ前に両 DB の実テーブルを読めるかを確認し（preflight）、失敗したら止める。
- 扱い: 失敗試行として残す。正答率などの集計には含めない。ツール障害時のモデルの挙動（確認の返し方や回答の保留）を示す参考例には使える。
