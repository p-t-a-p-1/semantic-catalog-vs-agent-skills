# E. Agent Skills＋Semantic Catalog

- 責務分担：**Skill は手順、Catalog は意味**。
  - Skill（`minato-retail-analytics`）：業務マニュアル「2. 分析手順」のうち 2.1（質問の受け方・未定義と曖昧の扱い）と 2.3（検算・回答）だけ。2.2 の SQL レシピは定義の言い直しなので入れない。
  - Catalog：D と同じワークスペース（同じ Catalog）を共有する。定義を Skill 側に重複させない。
  - 製品付属の Query Agent Skill v1 も D と同じく渡す。
- `generated/<rule-version>/.claude/skills/...` が生成物。
