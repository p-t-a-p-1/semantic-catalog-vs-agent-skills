# D. Semantic Catalog（ScalarDB Analytics Labs）

- 業務定義（`docs/business-manual.md` の「1. 業務定義」）を Analytics Labs の Semantic Catalog に用語集ドキュメントとして登録し、AI が候補を生成、人（semantics owner）が確認・確定する。
- エージェントには、製品に同梱の Query Agent Skill v1（`skills/query-agent-v1/SKILL.md`、配布物からコピー）だけを渡す。業務の分析手順（「2. 分析手順」）は渡さない。
- 問い合わせ経路は A〜C と同じ `scalardb-analytics query`（DuckDB Query Engine、読み取り専用ユーザー）。
- 構築・確認の手順は `scripts/labs_setup.sh` と `docs/architecture.md`。状態：構築・レビューは未実施（`docs/feasibility.md` の「ブロッカー」）。

`generated/<rule-version>/catalog-documents/glossary.md` が Catalog に登録する用語集で、`scripts/build_materials.py` が業務マニュアルから生成する。
