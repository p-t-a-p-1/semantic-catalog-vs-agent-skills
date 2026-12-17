"""業務マニュアル（docs/business-manual.md）から、各方式に渡す知識テキストを機械的に生成する。

生成物（rule-version ごと）:
  implementations/_shared/generated/schema.md                         全方式共通のスキーマ（DDLから、コメント除去）
  implementations/b-prompt/generated/<v>/knowledge_prompt.md          B: 定義＋手順の全文
  implementations/c-agent-skills/generated/<v>/.claude/skills/minato-retail-analytics/
      SKILL.md（手順）, references/definitions.md（定義）            C
  implementations/d-semantic-catalog/generated/<v>/catalog-documents/glossary.md   D・E 共通の Catalog 登録文書（定義のみ。初回の条件）
  implementations/d-semantic-catalog/generated/<v>/catalog-documents/glossary-r2.md
      D・E 共通の Catalog 登録文書（定義＋分析手順。2回目の条件 r2。B・C に届く知識と同じ範囲にそろえた）
  implementations/e-skills-plus-catalog/generated/<v>/.claude/skills/minato-retail-analytics/SKILL.md
      E: 手順のうち SQL レシピ（定義の言い直し）を除いたもの
  implementations/generated_manifest.json                             各生成物の行数とハッシュ（変更試験の工数計測に使う）

使い方: uv run python scripts/build_materials.py
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANUAL = ROOT / "docs" / "business-manual.md"
IMPL = ROOT / "implementations"
TAG = re.compile(r"\[((?:R|P)-[A-Z0-9-]+)\]")
E_EXCLUDED = {"P-EC-SALES", "P-STORE-SALES", "P-RETURN", "P-ID"}   # 定義の言い直し（Catalog の責務）


def block(text: str, name: str) -> str:
    m = re.search(rf"<!-- knowledge:{name}:begin -->\n(.*?)<!-- knowledge:{name}:end -->", text, re.S)
    if not m:
        raise SystemExit(f"marker {name} not found")
    return m.group(1).strip() + "\n"


def line_id(line: str) -> str | None:
    m = re.match(r"^\s*(?:-|\d+\.)\s*\[((?:R|P)-[A-Z0-9-]+)\]", line)
    return m.group(1) if m else None


def apply_patch(body: str, patch: str) -> tuple[str, list[str]]:
    repl = {line_id(l): l for l in patch.splitlines() if line_id(l)}
    out, used = [], []
    for l in body.splitlines():
        i = line_id(l)
        if i in repl:
            out.append(repl[i])
            used.append(i)
        else:
            out.append(l)
    return "\n".join(out) + "\n", used


def schema_md() -> str:
    parts = ["# スキーマ\n", "DDL から生成したテーブル定義です（列の意味の説明はありません）。\n"]
    for src, ns, d in (("ec", "public", "postgres"), ("store", "store_db", "mysql")):
        ddl = (ROOT / "datasets/schema" / d / "01_schema.sql").read_text()
        ddl = "\n".join(re.sub(r"\s*--.*$", "", l) for l in ddl.splitlines())
        ddl = "\n".join(l for l in ddl.splitlines() if l.strip() and not l.strip().upper().startswith("USE "))
        db = "PostgreSQL" if d == "postgres" else "MySQL"
        parts.append(f"\n## ソース `{src}`（{db}、名前空間 `{ns}`）\n\nSQL では `{src}.{ns}.<テーブル名>` で参照します。\n\n```sql\n{ddl}\n```\n")
    return "".join(parts)


def write(path: Path, text: str, manifest: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    manifest[str(path.relative_to(ROOT))] = {"lines": text.count("\n"),
                                             "sha256": hashlib.sha256(text.encode()).hexdigest()[:16]}


def main() -> None:
    text = MANUAL.read_text()
    defs1, procs1, patch = block(text, "definitions"), block(text, "procedures"), block(text, "v2-patch")
    defs2, used_d = apply_patch(defs1, patch)
    procs2, used_p = apply_patch(procs1, patch)
    manifest: dict = {}
    write(IMPL / "_shared/generated/schema.md", schema_md(), manifest)
    for ver, defs, procs in (("v1", defs1, procs1), ("v2", defs2, procs2)):
        hdr = f"<!-- 生成物: scripts/build_materials.py が docs/business-manual.md から作成（rule-version {ver}）。手で編集しない -->\n"
        write(IMPL / f"b-prompt/generated/{ver}/knowledge_prompt.md",
              f"{hdr}\n# みなとマートの業務知識\n\n## 業務定義\n\n{defs}\n## 分析手順\n\n{procs}", manifest)
        c_dir = IMPL / f"c-agent-skills/generated/{ver}/.claude/skills/minato-retail-analytics"
        tpl_c = (IMPL / "c-agent-skills/SKILL.template.md").read_text()
        write(c_dir / "SKILL.md", tpl_c.replace("{{RULE_VERSION}}", ver).replace("{{PROCEDURES}}", "## 分析手順\n\n" + procs), manifest)
        write(c_dir / "references/definitions.md", f"{hdr}\n# みなとマートの業務定義\n\n{defs}", manifest)
        write(IMPL / f"d-semantic-catalog/generated/{ver}/catalog-documents/glossary.md",
              f"# みなとマート 社内用語集（業務定義）\n\n販売ドメインの業務定義です。ID（[R-…]）で参照します。\n\n{defs}", manifest)
        # 2026-12-17（r2）：初回は Catalog に定義（knowledge:definitions）だけを登録していたため、B・C に届く
        # 分析手順（knowledge:procedures。SQL の組み立て方 P-EC-SALES・P-RETURN など）が D・E の Catalog には無かった。
        # B・C と同じ範囲の知識になるよう、同じマーカーから切り出した定義と手順をそのまま並べる（文面は加工しない）。
        write(IMPL / f"d-semantic-catalog/generated/{ver}/catalog-documents/glossary-r2.md",
              f"# みなとマート 社内用語集（業務定義と分析手順）\n\n販売ドメインの業務定義と分析手順です。"
              f"ID（[R-…] は定義、[P-…] は手順）で参照します。\n\n## 業務定義\n\n{defs}\n## 分析手順\n\n{procs}", manifest)
        e_procs = []
        skip = False
        for l in procs.splitlines():
            if l.startswith("### 2.2"):
                skip = True
                continue
            if skip and l.startswith("### "):
                skip = False
            if skip or line_id(l) in E_EXCLUDED:
                continue
            e_procs.append(l)
        e_dir = IMPL / f"e-skills-plus-catalog/generated/{ver}/.claude/skills/minato-retail-analytics"
        tpl_e = (IMPL / "e-skills-plus-catalog/SKILL.template.md").read_text()
        write(e_dir / "SKILL.md", tpl_e.replace("{{RULE_VERSION}}", ver).replace("{{PROCEDURES}}", "## 分析手順\n\n" + "\n".join(e_procs) + "\n"), manifest)
    manifest["_v2_patch"] = {"definitions_replaced": used_d, "procedures_replaced": used_p}
    (IMPL / "generated_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps(manifest["_v2_patch"], ensure_ascii=False))
    for k, v in manifest.items():
        if not k.startswith("_"):
            print(f"{v['lines']:>4} lines  {k}")


if __name__ == "__main__":
    main()
