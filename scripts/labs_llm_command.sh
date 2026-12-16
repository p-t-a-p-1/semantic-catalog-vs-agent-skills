#!/usr/bin/env bash
# Semantic Catalog の build が呼ぶ言語モデル（command アダプタ）。標準入力のプロンプトに答えを標準出力で返す。
# claude アダプタと同じくツール・スキル・MCP・セッション保存を無効にし、モデルを固定する。
set -euo pipefail
cd "$(dirname "$0")/.."
MODEL="$(python3 -c 'import tomllib;print(tomllib.load(open("config/experiment.toml","rb"))["agent"]["model"])')"
LOGDIR="${SEMCAT_LLM_LOG_DIR:-.tools/llm-calls}"; mkdir -p "$LOGDIR"
OUT="$(claude -p --model "$MODEL" --output-format json --tools "" --safe-mode --disable-slash-commands \
        --strict-mcp-config --no-session-persistence)"
# 構築工数（トークン）を後で集計できるよう usage を残す（本文は残さない）
echo "$OUT" | jq -c '{ts: now, duration_ms, usage, total_cost_usd, modelUsage}' >> "$LOGDIR/usage.jsonl" || true
echo "$OUT" | jq -r '.result'
