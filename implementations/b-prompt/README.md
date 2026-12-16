# B. DBスキーマ＋プロンプトに記載した業務知識

- A の内容に加え、業務マニュアルの「1. 業務定義」と「2. 分析手順」の全文をシステムプロンプトの末尾に追記する（`claude -p --append-system-prompt`）。
- `generated/<rule-version>/knowledge_prompt.md` が追記する本文で、`scripts/build_materials.py` が業務マニュアルから生成する。
