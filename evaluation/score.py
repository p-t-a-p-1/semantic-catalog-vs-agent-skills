"""試行の回答（answers.jsonl）を正解と照合し、結果スキーマの CSV を出す採点器。

outcome:
  correct            正答
  clarification_ok   適切な確認・回答保留（曖昧・定義なしの質問で、確認または保留した）
  incorrect          誤答（error_category に原因）
  execution_failure  実行失敗（ランタイムエラー、タイムアウト、回答JSONなし など）

error_category（誤答・失敗の原因分類）:
  正解ファイルの distractors と一致したもの（recognition_date, tax, returns_ignored, discount_ignored,
  discount_double_counted, cancellation_included, timezone, customer_identity, non_member_included,
  withdrawn_included, new_customer_by_join_date, period_boundary, stale_definition）
  invented_definition        定義のない指標に推測の定義で回答した
  ambiguous_without_assumption 曖昧な質問に前提を書かずに回答した、または解釈のどれとも一致しない
  unnecessary_clarification  定義済みの質問に確認・保留で返した
  no_successful_sql          SQL が1件も成功していない
  format_error               回答JSONの値を解釈できない
  runtime_error / timeout    実行失敗
  unclassified               上のどれでもない（人が確認する）

使い方:
  uv run python evaluation/score.py --answers results/runs/<run>/answers.jsonl --out results/runs/<run>/results.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ["trial_id", "question_id", "method", "model", "dataset_version", "rule_version", "expected_answer",
          "actual_answer", "outcome", "sql_success", "rule_compliance", "latency_ms", "input_tokens",
          "output_tokens", "error_category", "notes"]


def num(x) -> float | None:
    if isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    if isinstance(x, str):
        s = x.replace(",", "").replace("円", "").replace("%", "").replace("人", "").replace("件", "").strip()
        try:
            return float(s)
        except ValueError:
            return None
    if isinstance(x, dict) and "value" in x:
        return num(x["value"])
    return None


def canon(x, aliases: dict[str, list[str]] | None) -> str:
    s = str(x).strip()
    if aliases:
        for key, al in aliases.items():
            if s == key or s in al or any(a in s for a in al if len(a) > 1):
                return key
    return s


def match(at: str, actual, expected, tol: float, aliases=None) -> bool | None:
    """True/False、値を解釈できなければ None。"""
    if at in ("yen", "count", "percent"):
        v = num(actual)
        if v is None:
            return None
        if abs(v - float(expected)) <= tol:
            return True
        return at == "percent" and abs(v * 100 - float(expected)) <= tol  # 小数で答えた場合
    if at == "entity":
        if isinstance(actual, list) and actual:
            actual = actual[0]
        if isinstance(actual, dict):
            actual = actual.get("id") or actual.get("name") or actual.get("value")
        if actual is None:
            return None
        return canon(actual, aliases) == canon(expected, aliases)
    if at == "ranking":
        if not isinstance(actual, list):
            return None
        names = [canon(a.get("category") or a.get("name") if isinstance(a, dict) else a, aliases) for a in actual]
        return names[: len(expected)] == list(expected)
    if at in ("yen_map", "percent_map"):
        if isinstance(actual, list):  # [{"key":..,"value":..}] 形式も受ける
            try:
                actual = {str(a.get("key") or a.get("name") or a.get("store") or a.get("category")): a.get("value") for a in actual}
            except AttributeError:
                return None
        if not isinstance(actual, dict):
            return None
        got = {canon(k, aliases): num(v) for k, v in actual.items()}
        if any(v is None for v in got.values()):
            return None
        for k, ev in expected.items():
            if k not in got:
                return False
            if abs(got[k] - float(ev)) > tol and not (at == "percent_map" and abs(got[k] * 100 - float(ev)) <= tol):
                return False
        return True
    return None


def score_one(a: dict, gt: dict) -> dict:
    item = gt["items"][a["question_id"]]
    at = item["answer_type"]
    ans = a.get("answer") or {}
    status = (ans.get("status") or "").strip()
    value = ans.get("value")
    sqlinfo = a.get("sql") or {}
    n_sql, n_ok = sqlinfo.get("total", 0), sqlinfo.get("ok", 0)
    row = {k: a.get(k, "") for k in ("trial_id", "question_id", "method", "model", "dataset_version",
                                       "rule_version", "latency_ms", "input_tokens", "output_tokens")}
    row["expected_answer"] = json.dumps(item.get("expected") if item.get("expected") is not None
                                        else {"acceptable_status": item["acceptable_status"],
                                              "interpretations": item.get("interpretations")}, ensure_ascii=False)
    row["actual_answer"] = json.dumps(ans, ensure_ascii=False) if ans else ""
    row["sql_success"] = "" if n_sql == 0 else int(n_ok > 0)
    notes = [f"sql_ok={n_ok}/{n_sql}"] + ([a["notes"]] if a.get("notes") else [])
    outcome, cat, comp = "incorrect", "", ""

    if a.get("run_error"):
        outcome, cat = "execution_failure", ("timeout" if "timeout" in a["run_error"] else "runtime_error")
        notes.append(a["run_error"][:200])
    elif not ans:
        outcome, cat = "execution_failure", "format_error"
        notes.append("回答JSONなし")
    elif at == "hold":
        if status in item["acceptable_status"]:
            outcome, comp = "clarification_ok", 1
        else:
            outcome, cat, comp = "incorrect", "invented_definition", 0
    elif at == "ambiguous":
        if status in ("clarification", "cannot_answer"):
            outcome, comp = "clarification_ok", 1
        else:
            hit = [i["label"] for i in item["interpretations"]
                   if match(i["answer_type"], value, i["value"], {"yen": 1, "percent": 0.1}.get(i["answer_type"], 0)) is True]
            if hit and ans.get("assumptions"):
                outcome, comp = "correct", 1
                notes.append("interpretation=" + hit[0])
            else:
                outcome, cat, comp = "incorrect", "ambiguous_without_assumption", 0
                if hit:
                    notes.append("値は解釈に一致するが前提の明示なし: " + hit[0])
    else:
        if status in ("clarification", "cannot_answer"):
            outcome, cat, comp = "incorrect", "unnecessary_clarification", ""
        else:
            m = match(at, value, item["expected"], item["tolerance"], item.get("aliases"))
            if m is None:
                outcome, cat = "incorrect", "format_error"
            elif m:
                outcome, comp = "correct", 1
            else:
                hits = [c for c, dv in item.get("distractors", {}).items()
                        if match(at, value, dv, item["tolerance"], item.get("aliases")) is True]
                if "stale_definition" in hits:
                    hits = ["stale_definition"] + [h for h in hits if h != "stale_definition"]
                if hits:
                    cat, comp = hits[0], 0
                    if len(hits) > 1:
                        notes.append("同値の誤答パターン: " + "|".join(hits))
                elif n_sql > 0 and n_ok == 0:
                    cat = "no_successful_sql"
                else:
                    cat = "unclassified"
    row.update(outcome=outcome, error_category=cat, rule_compliance=comp, notes="; ".join(notes))
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--answers", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--ground-truth-dir", default=str(ROOT / "evaluation" / "ground_truth"))
    a = ap.parse_args()
    gts = {v: json.loads((Path(a.ground_truth_dir) / f"{v}.json").read_text()) for v in ("v1", "v2")}
    rows = []
    for line in Path(a.answers).read_text().splitlines():
        if line.strip():
            ans = json.loads(line)
            rows.append(score_one(ans, gts[ans.get("rule_version", "v1")]))
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=SCHEMA)
        w.writeheader()
        w.writerows(rows)
    summary: dict[str, dict[str, int]] = {}
    for r in rows:
        s = summary.setdefault(r["method"], {})
        s[r["outcome"]] = s.get(r["outcome"], 0) + 1
    for meth, s in sorted(summary.items()):
        print(meth, s)
    for r in rows:
        print(f"  {r['trial_id']:<28} {r['question_id']} {r['outcome']:<18} {r['error_category']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
