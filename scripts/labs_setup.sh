#!/usr/bin/env bash
# Analytics Labs のワークスペースを作り、2つのデータソースを読み取り専用ユーザーで登録する。
#   scripts/labs_setup.sh plain      A〜C 用。Physical Catalog のみ（Semantic Catalog は構築しない）
#   scripts/labs_setup.sh semantic   D・E 用。用語集を登録するところまで。構築とレビューは人が行う（下の表示を参照）
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/labs_env.sh
MODE="${1:?plain|semantic}"; RULE="${2:-v1}"
# tomllib は Python 3.11 以上。macOS 標準の python3（3.9）では動かないため uv の仮想環境を優先する
PY=".venv/bin/python"; [[ -x "$PY" ]] || PY=python3
cfg() { "$PY" -c 'import sys,tomllib;c=tomllib.load(open("config/experiment.toml","rb"));print(c[sys.argv[1]][sys.argv[2]])' "$1" "$2"; }
# 2026-12-17（r2）：ワークスペース・カタログ名・登録する用語集・Generator のモデルを config/experiment.toml の [labs] から読む。
# 初回の条件（.tools/workspaces/semantic、semcat、glossary.md、Haiku 5.5）は semantic_workspace_first などに残している。
case "$MODE" in
  plain)    WS="$(cfg labs plain_workspace)";    CAT="$(cfg labs plain_catalog)" ;;
  semantic) WS="$(cfg labs semantic_workspace)"; CAT="$(cfg labs semantic_catalog)" ;;
  *) echo "usage: $0 plain|semantic [v1|v2]"; exit 2 ;;
esac
L="$SEMCAT_LABS_BIN"
# カタログは PostgreSQL コンテナ内の labs_catalog にある。DB コンテナを作り直すと、workspace.json が
# 残ったままカタログ（登録ソース・Semantic Catalog）が消え、すべてのクエリが EXECUTION_FAILED になる。
if [[ -f "$WS/workspace.json" ]] && [[ "$("$L" source list --workspace "$WS" 2>/dev/null | jq '.sources | length' 2>/dev/null)" != "2" ]]; then
  if [[ "$MODE" == plain ]]; then
    echo "plain ワークスペースのカタログが失われているため作り直します: $WS" >&2
    rm -rf "$WS"
  else
    echo "semantic ワークスペースのカタログが失われています（${WS}）。構築・レビュー済みの Semantic Catalog も消えている可能性があります。" >&2
    echo "自動では作り直しません。状況を確認してから $WS を退避し、構築からやり直してください。" >&2
    exit 1
  fi
fi
if [[ ! -f "$WS/workspace.json" ]]; then
  mkdir -p "$(dirname "$WS")"
  "$L" workspace init --workspace "$WS" --catalog "$CAT" \
    --store-jdbc-url jdbc:postgresql://127.0.0.1:25432/labs_catalog \
    --store-user labs_catalog --store-password-env LABS_CATALOG_PASSWORD
  if [[ "$MODE" == semantic ]]; then
    # 言語モデル：Bedrock 環境では claude アダプタ（claude- で始まるモデルIDのみ受け付け、
    # --setting-sources "" でユーザー設定の env を読まない）が使えないため command アダプタを使う。
    # tomllib は Python 3.11 以上。macOS 標準の python3（3.9）では動かないため uv の仮想環境を優先する
    # 実際に呼ぶモデルは scripts/labs_llm_command.sh が [labs] generator_model から決める。ここには記録として同じ値を書く
    MODEL="$(cfg labs generator_model)"
    jq --arg cmd "$PWD/scripts/labs_llm_command.sh" --arg model "$MODEL" '.semanticCatalog = {
          "languageModel": {"adapter": "command", "command": $cmd, "model": $model, "timeoutSeconds": 1200},
          "languages": ["ja"], "primaryLanguage": "ja",
          "modelInput": {"countStatistics": true, "valueSamples": true}
        }' "$WS/workspace.json" > "$WS/workspace.json.new" && mv "$WS/workspace.json.new" "$WS/workspace.json"
    chmod 600 "$WS/workspace.json"
  fi
  "$L" source register --workspace "$WS" --name ec --type postgresql \
    --host 127.0.0.1 --port 25432 --database ec_db --user semcat_ro --password-env SEMCAT_RO_PASSWORD
  "$L" source register --workspace "$WS" --name store --type mysql \
    --host 127.0.0.1 --port 23306 --database store_db --user semcat_ro --password-env SEMCAT_RO_PASSWORD
fi
"$L" source list --workspace "$WS"
if [[ "$MODE" == semantic ]]; then
  DOC="implementations/d-semantic-catalog/generated/$RULE/catalog-documents/$(cfg labs catalog_document)"
  # 用語集の input-resource はワークスペースごとに別（初回の semantic は従来の場所のまま）
  RES_FILE="$WS/../semantic-glossary-resource.txt"
  [[ "$WS" == */semantic ]] || RES_FILE="$WS/../$(basename "$WS")-glossary-resource.txt"
  if [[ -f "$RES_FILE" ]]; then
    "$L" semantic document register --workspace "$WS" --resource "$(cat "$RES_FILE")" "$DOC"
  else
    "$L" semantic document register --workspace "$WS" "$DOC" | tee /dev/stderr \
      | jq -r '.inputResource' > "$RES_FILE"
  fi
  cat <<MSG

用語集（${RULE}）を登録しました。次は人（semantics owner）が行います。工数を results/effort_log.csv に記録してください。
  1) export SCALARDB_ANALYTICS_WORKSPACE="$PWD/$WS"; source scripts/labs_env.sh
  2) claude --plugin-dir "$SEMCAT_LABS_HOME/plugins/scalardb-analytics"
  3) /scalardb-analytics:build    （AI が候補を生成し、レビューを依頼してくる。owner として回答する）
  4) /scalardb-analytics:status   （review が空、created/running のタスクがなくなれば完了）
  5) uv run python scripts/catalog_snapshot.py   （確定した Catalog Snapshot と件数を記録）
MSG
fi
