#!/usr/bin/env bash
# Semantic Catalog の build が呼ぶ言語モデル（command アダプタ）。標準入力のプロンプトに答えを標準出力で返す。
# claude アダプタと同じくツール・スキル・MCP・セッション保存を無効にし、モデルを固定する。
set -euo pipefail
cd "$(dirname "$0")/.."
# tomllib は Python 3.11 以上。macOS 標準の python3（3.9）では動かないため uv の仮想環境を優先する
PY=".venv/bin/python"; [[ -x "$PY" ]] || PY=python3
# 2026-12-17（r2）：Generator のモデルを [labs] generator_model（なければ [agent] model）から読む。
# 初回の構築（main-haiku-de-v1 / -v2 の Catalog）は [agent] model と同じ Haiku 5.5、r2 は Sonnet 5.5。
MODEL="${SEMCAT_GENERATOR_MODEL:-$("$PY" -c 'import tomllib;c=tomllib.load(open("config/experiment.toml","rb"));print(c["labs"].get("generator_model") or c["agent"]["model"])')}"
LOGDIR="${SEMCAT_LLM_LOG_DIR:-.tools/llm-calls}"; mkdir -p "$LOGDIR"
trap 'echo "$(date +%s) adapter error: line $LINENO exit $?" >> "$LOGDIR/repair.log"' ERR
PROMPT="$(cat)"
# 2026-12-16 修正：Haiku 5.5 の答えが求められた JSON の形にならず、build タスクが失敗した
# （「The model's answer is not one JSON object」「... is not in the form asked for」）。原因は ```json のフェンス、
# 閉じ括弧の過剰、predicate の中身を {"value","basis"} で包まない、の3つ。
# (1) フェンスを外す。(2) scripts/labs_llm_json_repair.py で余分な閉じ括弧だけを除き、形を確かめる。
# (3) 読めないか形が違えば最大 MAX 回まで呼び直し、最後の回だけ形の誤った predicate を取り除く（プロンプトの
#     「推論できない predicate は省く」と同じ扱い）。読めなかった本文は $LOGDIR/nonjson/ に残す。
#     プロンプト、モデル、その他の条件は変えない。呼び直しの回数は usage.jsonl の attempt に残る。
MAX=4
for attempt in $(seq 1 $MAX); do
  OUT="$(printf '%s' "$PROMPT" | claude -p --model "$MODEL" --output-format json --tools "" --safe-mode --disable-slash-commands \
          --strict-mcp-config --no-session-persistence 2>"$LOGDIR/last-stderr.txt")" || {
    rc=$?; mkdir -p "$LOGDIR/failed"; f="$LOGDIR/failed/$(date +%s)-$$-$attempt"
    printf '%s' "$PROMPT" > "$f.prompt"; printf '%s' "${OUT:-}" > "$f.out"; cp "$LOGDIR/last-stderr.txt" "$f.err"
    echo "$(date +%s) claude exit $rc (attempt $attempt): $(head -c 300 "$f.err") $(printf '%s' "${OUT:-}" | head -c 300)" >> "$LOGDIR/repair.log"
    # プロンプトがモデルの上限を超えたときは呼び直しても通らないので、すぐに失敗を返す（2026-12-17 追加）
    if printf '%s %s' "$(cat "$f.err")" "${OUT:-}" | grep -qiE 'prompt is too long|too many tokens|input is too long|context.{0,20}(length|window)'; then exit $rc; fi
    [[ $attempt -lt $MAX ]] && continue; exit $rc; }
  # 構築工数（トークン）を後で集計できるよう usage を残す（本文は残さない）
  echo "$OUT" | jq -c --argjson attempt "$attempt" '{ts: now, attempt: $attempt, duration_ms, usage, total_cost_usd, modelUsage}' >> "$LOGDIR/usage.jsonl" || true
  RES="$(echo "$OUT" | jq -r '.result')"
  if printf '%s' "$RES" | grep -q '^```'; then
    RES="$(printf '%s\n' "$RES" | sed -n '/^```/,/^```/p' | sed '1d;$d')"
  fi
  printf '%s' "$PROMPT" | grep -qi 'json' || break   # JSON を求めないプロンプトはそのまま返す
  DROP=""; [[ $attempt -eq $MAX ]] && DROP="--drop-malformed"
  rc=0; FIXED="$(printf '%s' "$RES" | "$PY" scripts/labs_llm_json_repair.py $DROP 2>>"$LOGDIR/repair.log")" || rc=$?
  if [[ $rc -eq 0 ]]; then RES="$FIXED"; break; fi
  mkdir -p "$LOGDIR/nonjson"; printf '%s' "$RES" > "$LOGDIR/nonjson/$(date +%s)-$$-$attempt-rc$rc.txt"
done
if [[ -f "$LOGDIR/capture-on" ]]; then mkdir -p "$LOGDIR/captures"; d="$LOGDIR/captures/$(date +%s)-$$"; printf '%s' "$PROMPT" > "$d.prompt"; printf '%s' "$RES" > "$d.result"; fi
printf '%s\n' "$RES"
