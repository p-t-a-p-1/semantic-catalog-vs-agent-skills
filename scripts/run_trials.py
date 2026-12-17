"""質問 × 方式 × 試行 を、それぞれ新しい独立セッション（claude -p）で実行して記録する。

- 試行ごとに /tmp/semcat-runs/<run_id>/<trial_id>/work を作り、そこを作業ディレクトリにする。
  プロジェクト本体（正解データを含む）はエージェントの作業ディレクトリにもツールにも入らない。
- 全方式で同じモデル・同じ組み込みツール・同じ問い合わせ経路（Analytics Labs の query、読み取り専用ユーザー、
  30秒・200行上限）を使い、変えるのは知識の置き場所だけにする。差は run_meta.json の method_conditions に残す。
- 出力は stream-json。最後の result イベントは --output-format json の出力と同じオブジェクトで、
  latency・トークンはそこから取る。途中のイベントからは起動時のツール・スキル一覧とツール呼び出しを記録する。
- 結果は results/runs/<run_id>/（--smoke のときは results/smoke/<run_id>/）に
  answers.jsonl・results.csv（evaluation/score.py で採点）・raw/<trial_id>.jsonl・run_meta.json として書く。

例:
  uv run python scripts/run_trials.py --methods A,B,C,D,E --trials 5 --rule-version v1
  uv run python scripts/run_trials.py --smoke --methods A,C --questions N01 --trials 1
  uv run python scripts/run_trials.py --dry-run --methods E --questions R03
"""
from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMPL = ROOT / "implementations"
RUNS_TMP = Path(os.environ.get("SEMCAT_RUNS_TMP", "/tmp/semcat-runs"))
METHODS = {
    "A": dict(dir="a-schema-only", tools="sql", knowledge=None),
    "B": dict(dir="b-prompt", tools="sql", knowledge="prompt"),
    "C": dict(dir="c-agent-skills", tools="sql", knowledge="skill"),
    "D": dict(dir="d-semantic-catalog", tools="labs", knowledge="catalog"),
    "E": dict(dir="e-skills-plus-catalog", tools="labs", knowledge="skill+catalog"),
}
BUILTIN_TOOLS = "Bash,Read,Glob,Grep,Skill"   # 全方式で同じ（A・B ではスキルが無いだけ）


def load_env_file() -> dict[str, str]:
    env = {}
    p = ROOT / ".env"
    if p.exists():
        for line in p.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    return env


def labs_paths() -> dict[str, Path]:
    homes = sorted((ROOT / ".tools/labs").glob("scalardb-analytics-*"))
    jdks = sorted((ROOT / ".tools/jdk").glob("jdk-25*"))
    if not homes or not jdks:
        raise SystemExit("Analytics Labs か JDK 25 がありません。scripts/fetch_labs.sh を実行してください")
    jh = jdks[-1] / "Contents/Home" if (jdks[-1] / "Contents/Home").exists() else jdks[-1]
    return {"home": homes[-1], "bin": homes[-1] / "bin/scalardb-analytics", "java_home": jh,
            "skill": homes[-1] / "skills/query-agent-v1/SKILL.md"}


def provider_env(cfg: dict) -> dict[str, str]:
    """isolate 時にユーザー設定（~/.claude/settings.json の env）から認証・モデル関連だけ引き継ぐ。値は保存しない。"""
    keys = cfg["agent"]["provider_env_keys"]
    out = {k: os.environ[k] for k in keys if k in os.environ}
    us = Path.home() / ".claude/settings.json"
    if us.exists():
        try:
            for k, v in (json.loads(us.read_text()).get("env") or {}).items():
                if k in keys and k not in out:
                    out[k] = str(v)
        except json.JSONDecodeError:
            pass
    return out


def wrapper(path: Path, tool: str) -> None:
    path.write_text(f'#!/bin/sh\nexec "$SEMCAT_PYTHON" -I "$SEMCAT_TOOLS/{tool}" "$@"\n')
    path.chmod(0o755)


def prepare_workdir(work: Path, method: str, rule: str, labs: dict) -> dict:
    m = METHODS[method]
    (work / "bin").mkdir(parents=True)
    shutil.copy(IMPL / "_shared/generated/schema.md", work / "schema.md")
    skills_dir = work / ".claude/skills"
    if m["tools"] == "sql":
        wrapper(work / "bin/sql", "sqltool.py")
    else:
        wrapper(work / "bin/scalardb-analytics", "labs_guard.py")
    if m["knowledge"] in ("skill", "skill+catalog"):
        src = IMPL / m["dir"] / "generated" / rule / ".claude/skills"
        shutil.copytree(src, skills_dir, dirs_exist_ok=True)
    if m["knowledge"] in ("catalog", "skill+catalog"):
        d = skills_dir / "scalardb-analytics-query-agent"
        d.mkdir(parents=True, exist_ok=True)
        shutil.copy(labs["skill"], d / "SKILL.md")   # 製品付属の Query Agent Skill v1 をそのまま使う
    files = sorted(str(p.relative_to(work)) for p in work.rglob("*") if p.is_file())
    return {"files": files}


def system_prompt(method: str, rule: str) -> str:
    m = METHODS[method]
    parts = [(IMPL / "_shared/common_prompt.md").read_text(),
             (IMPL / "_shared" / ("tools_sql.md" if m["tools"] == "sql" else "tools_labs.md")).read_text()]
    if m["knowledge"] == "prompt":
        parts.append((IMPL / "b-prompt/generated" / rule / "knowledge_prompt.md").read_text())
    return "\n\n".join(parts)


# 2026-12-17（r2）：D・E だけに付ける PreToolUse フック（scripts/agent_tools/bash_policy.py）。
# 初回の D・E では、Catalog の大きな JSON を for・変数・cd・ヒアドキュメント・grep で読む Bash の約15%が
# dontAsk で拒否された（A〜C は約1%）。フックは、ラッパー（scalardb-analytics）と読み取りだけのテキスト処理を
# 試行ディレクトリの中だけで使う形を許可する。それ以外は判定せず、通常の権限判定（拒否）に任せる。
# A〜C の条件（main-haiku-abc-*）は変えない。初回の D・E（main-haiku-de-v1 / -v2）はフックなし。
BASH_POLICY_HOOK = json.dumps({"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
    {"type": "command", "command": '"$SEMCAT_PYTHON" -I "$SEMCAT_TOOLS/bash_policy.py"', "timeout": 30}]}]}})


def claude_cmd(cfg: dict, method: str, question: str, sysprompt: str) -> list[str]:
    allowed = "Bash(sql:*)" if METHODS[method]["tools"] == "sql" else "Bash(scalardb-analytics:*)"
    a = cfg["agent"]
    extra = ["--settings", BASH_POLICY_HOOK] if METHODS[method]["tools"] == "labs" else []
    return ["claude", "-p", question, "--model", a["model"], "--effort", a["effort"],
            "--output-format", "stream-json", "--verbose", "--no-session-persistence",
            "--setting-sources", "project", "--strict-mcp-config",
            "--permission-mode", "dontAsk", "--tools", BUILTIN_TOOLS, "--allowedTools", allowed, *extra,
            "--max-budget-usd", str(a["max_budget_usd"]), "--append-system-prompt", sysprompt]


def child_env(cfg: dict, method: str, work: Path, trial_dir: Path, labs: dict, dotenv: dict) -> dict:
    env = {k: v for k, v in os.environ.items()
           if not (k.startswith("CLAUDE") or k in ("AI_AGENT",)) and k not in dotenv}
    env.update(provider_env(cfg))
    if cfg["agent"]["isolate_config_dir"]:
        cdir = trial_dir / "claude-config"
        cdir.mkdir()
        env["CLAUDE_CONFIG_DIR"] = str(cdir)
    lab = cfg["labs"]
    ws = ROOT / (lab["plain_workspace"] if METHODS[method]["tools"] == "sql" else lab["semantic_workspace"])
    env.update({
        "PATH": f"{work / 'bin'}:{env.get('PATH', '/usr/bin:/bin')}",
        "SEMCAT_PYTHON": sys.executable, "SEMCAT_TOOLS": str(ROOT / "scripts/agent_tools"),
        "SEMCAT_LABS_BIN": str(labs["bin"]), "JAVA_HOME": str(labs["java_home"]),
        "SCALARDB_ANALYTICS_WORKSPACE": str(ws),
        "LABS_CATALOG_PASSWORD": dotenv.get("LABS_CATALOG_PASSWORD", ""),
        "SEMCAT_RO_PASSWORD": dotenv.get("SEMCAT_RO_PASSWORD", ""),
        "SEMCAT_SQL_LOG": str(trial_dir / "sql_log.jsonl"),
        "SEMCAT_TRIAL_DIR": str(trial_dir),   # r2：bash_policy.py と labs_guard.py の --file が読み書きしてよい範囲
        "SEMCAT_MAX_ROWS": str(cfg["sql"]["max_rows"]), "SEMCAT_TIME_LIMIT": str(cfg["sql"]["time_limit_seconds"]),
    })
    return env


def extract_answer(text: str) -> tuple[dict | None, str | None]:
    import re
    blocks = re.findall(r"```json\s*(\{.*?\})\s*```", text or "", re.S)
    cands = blocks[::-1] or [text[text.rfind("{"): text.rfind("}") + 1]] if text and "{" in text else blocks
    for c in cands:
        try:
            d = json.loads(c)
            if isinstance(d, dict) and "status" in d:
                return d, None
        except json.JSONDecodeError:
            continue
    return None, "回答JSONを抽出できない"


def summarize_stream(lines: list[str]) -> dict:
    init, result, tool_uses = None, None, []
    for ln in lines:
        try:
            ev = json.loads(ln)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "system" and ev.get("subtype") == "init":
            init = ev
        elif ev.get("type") == "result":
            result = ev
        elif ev.get("type") == "assistant":
            for c in (ev.get("message") or {}).get("content") or []:
                if c.get("type") == "tool_use":
                    inp = c.get("input") or {}
                    tool_uses.append({"name": c.get("name"),
                                      "summary": (inp.get("command") or inp.get("skill") or inp.get("file_path") or "")[:300]})
    return {"init": init, "result": result, "tool_uses": tool_uses}


def preflight(cfg: dict, methods: list[str], labs: dict, dotenv: dict) -> None:
    """claude を呼ぶ前に、各ワークスペースから両 DB の実テーブルを読めることを確かめる。

    Labs のカタログは PostgreSQL コンテナ内の labs_catalog にあるため、コンテナを作り直すと
    ワークスペース（workspace.json）が残ったまま登録ソースが消える。2026-12-15 の試験運転では、
    これに気づかず 90 件すべてが EXECUTION_FAILED になった。
    """
    lab = cfg["labs"]
    wss = sorted({lab["plain_workspace"] if METHODS[m]["tools"] == "sql" else lab["semantic_workspace"] for m in methods})
    env = {**os.environ, "JAVA_HOME": str(labs["java_home"]),
           "LABS_CATALOG_PASSWORD": dotenv.get("LABS_CATALOG_PASSWORD", ""),
           "SEMCAT_RO_PASSWORD": dotenv.get("SEMCAT_RO_PASSWORD", "")}
    for ws in wss:
        for sql in ("SELECT count(*) AS n FROM ec.public.members", "SELECT count(*) AS n FROM store.store_db.stores"):
            p = subprocess.run([str(labs["bin"]), "query", "--workspace", str(ROOT / ws), "--sql", sql],
                               capture_output=True, text=True, env=env, timeout=180)
            if '"scalardb-analytics/query-result"' not in p.stdout:
                raise SystemExit(f"preflight 失敗: {ws} で `{sql}` が実行できません。\n{p.stdout.strip()[-400:]}\n"
                                 f"DB コンテナを作り直した場合は scripts/labs_setup.sh でソースを登録し直してください")
    print(f"preflight OK: {', '.join(wss)}")
    # isolate_config_dir では試行ごとに空の CLAUDE_CONFIG_DIR を使うため、claude.ai へのログイン（/login）は引き継がれない。
    # 試行と同じ環境変数で認証できるか（ANTHROPIC_API_KEY か Bedrock の設定があるか）を、課金なしの auth status で確かめる。
    with tempfile.TemporaryDirectory() as td:
        env = child_env(cfg, methods[0], Path(td), Path(td), labs, dotenv)
        p = subprocess.run(["claude", "auth", "status"], capture_output=True, text=True, env=env, timeout=60)
    try:
        st = json.loads(p.stdout)
    except json.JSONDecodeError:
        st = {}
    if not st.get("loggedIn"):
        raise SystemExit("preflight 失敗: 試行と同じ環境（空の CLAUDE_CONFIG_DIR）で claude が認証されていません。\n"
                         "Anthropic API なら ANTHROPIC_API_KEY を、Bedrock なら CLAUDE_CODE_USE_BEDROCK=1 と AWS の認証情報を設定してください")
    print(f"preflight OK: claude auth = {st.get('authMethod')} ({st.get('apiProvider')})")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--methods", default="A,B,C,D,E")
    ap.add_argument("--questions", default="all")
    ap.add_argument("--trials", type=int)
    ap.add_argument("--rule-version", default="v1", choices=["v1", "v2"])
    ap.add_argument("--run-id")
    ap.add_argument("--smoke", action="store_true", help="スモーク（results/smoke/ に書き、本試行の結果に含めない）")
    ap.add_argument("--dry-run", action="store_true", help="作業ディレクトリとコマンドを作るだけで claude を呼ばない")
    ap.add_argument("--max-claude-calls", type=int, help="この実行で claude -p を呼ぶ上限")
    ap.add_argument("--semantic-workspace", help="D・E のワークスペースを config の [labs] semantic_workspace から差し替える"
                                                "（例：初回の .tools/workspaces/semantic でフックの効果だけを見るスモーク）")
    a = ap.parse_args()

    cfg = tomllib.loads((ROOT / "config/experiment.toml").read_text())
    if a.semantic_workspace:
        cfg["labs"]["semantic_workspace"] = a.semantic_workspace
    qs = {q["id"]: q for q in json.loads((ROOT / "datasets/questions/questions.json").read_text())["questions"]}
    qids = list(qs) if a.questions == "all" else a.questions.split(",")
    methods = a.methods.split(",")
    trials = a.trials or cfg["experiment"]["trials_per_cell"]
    if a.smoke and a.max_claude_calls is None:
        a.max_claude_calls = 3
    labs = labs_paths()
    dotenv = load_env_file()
    manifest = json.loads((ROOT / "datasets/generated/manifest.json").read_text())
    dataset_version = f"{manifest['generator_version']}-seed{manifest['seed']}-{manifest['dataset_hash']}"
    run_id = a.run_id or ("smoke-" if a.smoke else "run-") + datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = ROOT / ("results/smoke" if a.smoke else "results/runs") / run_id
    (out_dir / "raw").mkdir(parents=True, exist_ok=True)

    plan = [(q, m, t) for q in qids for m in methods for t in range(1, trials + 1)]
    random.Random(cfg["experiment"]["question_order_seed"]).shuffle(plan)
    claude_version = subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.strip()
    meta = {
        "run_id": run_id, "smoke": a.smoke, "started_at": datetime.now(timezone.utc).isoformat(),
        "model": cfg["agent"]["model"], "effort": cfg["agent"]["effort"], "claude_version": claude_version,
        "labs_version": labs["home"].name, "dataset_version": dataset_version, "rule_version": a.rule_version,
        "materials_manifest": json.loads((IMPL / "generated_manifest.json").read_text()),
        "builtin_tools": BUILTIN_TOOLS, "isolate_config_dir": cfg["agent"]["isolate_config_dir"],
        "sql_limits": cfg["sql"], "order": [f"{q}/{m}/{t}" for q, m, t in plan],
        "method_conditions": {m: {**METHODS[m], "system_prompt_chars": len(system_prompt(m, a.rule_version)),
                                  "allowed_bash": claude_cmd(cfg, m, "", "")[claude_cmd(cfg, m, "", "").index("--allowedTools") + 1],
                                  "bash_policy_hook": METHODS[m]["tools"] == "labs",
                                  **({"semantic_workspace": cfg["labs"]["semantic_workspace"],
                                      "catalog_document": cfg["labs"].get("catalog_document"),
                                      "generator_model": cfg["labs"].get("generator_model")}
                                     if METHODS[m]["tools"] == "labs" else {})}
                              for m in methods},
    }
    (out_dir / "run_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n")

    if not a.dry_run:
        preflight(cfg, methods, labs, dotenv)

    calls = 0
    answers_path = out_dir / "answers.jsonl"
    for q, m, t in plan:
        if a.max_claude_calls is not None and calls >= a.max_claude_calls and not a.dry_run:
            print(f"claude 呼び出し上限 {a.max_claude_calls} に達したので停止")
            break
        trial_id = f"{run_id}-{q}-{m}-{t}"
        tdir = RUNS_TMP / run_id / f"{q}-{m}-{t}-{uuid.uuid4().hex[:6]}"
        work = tdir / "work"
        work.mkdir(parents=True)
        wd = prepare_workdir(work, m, a.rule_version, labs)
        sp = system_prompt(m, a.rule_version)
        cmd = claude_cmd(cfg, m, qs[q]["text"], sp)
        env = child_env(cfg, m, work, tdir, labs, dotenv)
        if a.dry_run:
            print(json.dumps({"trial_id": trial_id, "cwd": str(work), "workdir_files": wd["files"],
                              "cmd": cmd[:-1] + [f"<system prompt {len(sp)} chars>"]}, ensure_ascii=False, indent=1))
            continue
        t0 = time.time()
        run_error = None
        try:
            p = subprocess.run(cmd, cwd=work, env=env, capture_output=True, text=True,
                               timeout=cfg["agent"]["timeout_seconds"])
            stdout, stderr = p.stdout, p.stderr
            if p.returncode != 0:
                run_error = f"claude exit {p.returncode}: {stderr[-300:]}"
        except subprocess.TimeoutExpired as e:
            stdout = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
            stderr = ""
            run_error = f"timeout after {cfg['agent']['timeout_seconds']}s"
        latency_ms = int((time.time() - t0) * 1000)
        calls += 1
        lines = stdout.splitlines()
        (out_dir / "raw" / f"{trial_id}.jsonl").write_text(stdout)
        s = summarize_stream(lines)
        res = s["result"] or {}
        usage = res.get("usage") or {}
        in_tok = sum(int(usage.get(k) or 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
        ans, perr = extract_answer(res.get("result", ""))
        if res.get("is_error") and not run_error:
            run_error = f"result is_error: {str(res.get('result'))[:200]}"
        sql_log = tdir / "sql_log.jsonl"
        sql_recs = [json.loads(x) for x in sql_log.read_text().splitlines()] if sql_log.exists() else []
        if sql_log.exists():
            shutil.copy(sql_log, out_dir / "raw" / f"{trial_id}.sql_log.jsonl")
        if (tdir / "bash_policy.jsonl").exists():
            shutil.copy(tdir / "bash_policy.jsonl", out_dir / "raw" / f"{trial_id}.bash_policy.jsonl")
        qrecs = [r for r in sql_recs if "sql" in r]
        init = s["init"] or {}
        rec = {
            "trial_id": trial_id, "question_id": q, "method": m, "trial": t,
            "model": cfg["agent"]["model"], "dataset_version": dataset_version, "rule_version": a.rule_version,
            "answer": ans, "parse_error": perr if not ans else None, "run_error": run_error,
            "latency_ms": latency_ms, "api_duration_ms": res.get("duration_ms"),
            "input_tokens": in_tok if res else "", "output_tokens": usage.get("output_tokens", "") if res else "",
            "usage_raw": usage, "total_cost_usd": res.get("total_cost_usd"), "num_turns": res.get("num_turns"),
            "model_usage": list((res.get("modelUsage") or {}).keys()),
            "sql": {"total": len(qrecs), "ok": sum(1 for r in qrecs if r.get("ok"))},
            "tool_uses": s["tool_uses"],
            "init": {"tools": init.get("tools"), "skills": init.get("skills"), "plugins": init.get("plugins"),
                     "slash_commands": init.get("slash_commands"), "model": init.get("model"),
                     "permissionMode": init.get("permissionMode"), "claude_code_version": init.get("claude_code_version")},
            "notes": "smoke" if a.smoke else "",
        }
        with answers_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(f"{trial_id}: {latency_ms} ms, tokens in={rec['input_tokens']} out={rec['output_tokens']}, "
              f"sql {rec['sql']['ok']}/{rec['sql']['total']}, status={(ans or {}).get('status')}, error={run_error}")
    if answers_path.exists():
        subprocess.run([sys.executable, str(ROOT / "evaluation/score.py"), "--answers", str(answers_path),
                        "--out", str(out_dir / "results.csv")], check=False)
    print("出力:", out_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
