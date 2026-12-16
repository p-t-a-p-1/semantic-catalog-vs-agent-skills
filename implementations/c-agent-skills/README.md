# C. Agent Skills

- 業務定義と分析手順を1つの Agent Skill（`minato-retail-analytics`）にする。手順は `SKILL.md` 本文、定義は `references/definitions.md`（段階的開示：本文から参照し、必要なときに読まれる）。
- 試行ごとの作業ディレクトリの `.claude/skills/` に置き、Claude Code のプロジェクトスキルとして読み込ませる（起動時に name と description、呼び出し時に本文）。
- `SKILL.template.md` が雛形、`generated/<rule-version>/.claude/skills/...` が生成物。
