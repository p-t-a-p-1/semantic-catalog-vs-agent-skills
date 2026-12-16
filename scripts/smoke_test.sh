#!/usr/bin/env bash
# スモークテスト（claude は呼ばない）。結果は results/smoke/ に書く。
#   1) .env・シード・正解・知識テキストの生成  2) DB 起動  3) 行数と読み取り専用の検査
#   4) 参照SQLと正解の一致  5) Analytics Labs の query 経路（A〜C 用ワークスペース）  6) 採点器  7) 変更試験の差分
# 終了後に DB を止めるには: scripts/smoke_test.sh --down
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ "${1:-}" == "--down" ]]; then docker compose down; exit 0; fi
mkdir -p results/smoke
scripts/init_env.sh
uv run python datasets/generator/generate.py
uv run python evaluation/reference/build_ground_truth.py
uv run python scripts/build_materials.py
docker compose up -d --wait
uv run python scripts/check_db.py
uv run python evaluation/reference/check_reference_sql.py
scripts/fetch_labs.sh
scripts/labs_setup.sh plain
source scripts/labs_env.sh
export SCALARDB_ANALYTICS_WORKSPACE="$PWD/.tools/workspaces/plain" SEMCAT_SQL_LOG="$PWD/results/smoke/sql_tool_log.jsonl"
SQL() { "$(command -v python3)" -I scripts/agent_tools/sqltool.py "$@"; }
{
  echo "## sql tables (ec の先頭)"; SQL tables | head -c 600; echo
  echo "## 横断 SELECT（EC 会員アカウントと POS カードの共通会員数）"
  SQL query "SELECT count(DISTINCT c.member_id) AS both_channel_members FROM ec.public.ec_customers c JOIN store.store_db.pos_cards k ON k.member_id = c.member_id"
  echo "## 書き込みの拒否（Labs の SELECT 1文制約）"
  SQL query "DELETE FROM ec.public.members" || true
  echo "## 行数上限（200行で truncated）"
  SQL query "SELECT member_id FROM ec.public.members" | python3 -c 'import json,sys;d=json.loads(sys.stdin.read());print({"rows":len(d["rows"]),"truncated":d["truncated"]})'
} | tee results/smoke/labs_query_check.txt
uv run python evaluation/score.py --answers evaluation/samples/sample_answers.jsonl --out results/smoke/sample_scored.csv | tee results/smoke/sample_scored.txt
uv run python scripts/effort_diff.py --out results/smoke/effort_artifact_diff.csv
echo "スモークテスト完了（claude 呼び出しなし）"
