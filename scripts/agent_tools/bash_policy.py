"""D・E の試行で使う Claude Code の PreToolUse フック（Bash）。2026-12-17（r2）追加。

初回の D・E（main-haiku-de-v1 / -v2）では、Bash 呼び出しの約15%が拒否された（A〜C は約1%）。
`--allowedTools "Bash(scalardb-analytics:*)"` と `--permission-mode dontAsk` の組み合わせでは、Claude Code が
静的に安全と判定できない形、つまり `for` ループ、変数展開（`$e`、`"$SCALARDB_ANALYTICS_WORKSPACE"`）、
`cd … &&`、ヒアドキュメント（製品の Query Agent Skill が書く `--file - <<'EOF'`）、複雑な正規表現の `grep` などが、
中身が読み取りだけでも拒否される。Catalog の出力は大きな JSON なので、D・E はこれらの形を多く使う。

このフックは、次の部品だけでできたコマンドを「許可」と判定する。それ以外は何も返さず、Claude Code の通常の
権限判定（allowedTools と dontAsk）にそのまま任せる。つまり、このフックが拒否を許可に変えるのは下の範囲だけで、
それ以外の拒否はそのまま残る。

- コマンド：`scalardb-analytics`（作業ディレクトリの bin/ のラッパー。読み取り系以外はラッパーが拒否する）、
  読み取りだけのテキスト処理（head, tail, grep, jq, sort, uniq, cut, tr, wc, cat, ls, nl, sed（-i と w/r/e コマンドなし））、
  echo, printf, true, cd, mkdir。python・awk・シェルの起動・xargs・find などは対象外
- 制御：パイプ、`;`、`&&`、`||`、改行、`for 変数 in リテラル…; do …; done`、`変数=リテラル`、ヒアドキュメント
- ファイル：読み書きするパスはすべて試行ディレクトリ（SEMCAT_TRIAL_DIR。作業ディレクトリと、Claude Code が
  大きな出力を保存する claude-config/…/tool-results を含む）の中か、Claude Code がこの試行の作業ディレクトリ用に
  作るバックグラウンド実行の出力置き場（/tmp/claude-<uid>/<作業ディレクトリ名>/…）か /dev/null。プロジェクト本体（正解データ）や
  他の試行のディレクトリは読めない
- 不可：コマンド置換 `$( )`・バッククォート、プロセス置換、サブシェル `( )`、バックグラウンド `&`、
  ループ変数・代入以外の環境変数の展開（`scalardb-analytics` の引数を除く。ラッパーが --workspace を無視する）

判定は試行ディレクトリの bash_policy.jsonl に記録する（run_trials.py が raw/ にコピーする）。
"""
from __future__ import annotations

import itertools
import json
import os
import re
import sys
import time

TRIAL_DIR = os.environ.get("SEMCAT_TRIAL_DIR", "")
LOG = os.path.join(TRIAL_DIR, "bash_policy.jsonl") if TRIAL_DIR else None
SPECIAL_OK = {"/dev/null", "/dev/stdin", "/dev/stdout", "/dev/stderr", "-"}


class Reject(Exception):
    pass


# ---------------------------------------------------------------- tokenizer
class Word:
    def __init__(self) -> None:
        self.parts: list[tuple[str, str]] = []  # ("lit", text) / ("var", name)
        self.glob = False                        # unquoted * ? [ {
        self.tilde = False

    def add(self, kind: str, text: str) -> None:
        if kind == "lit" and self.parts and self.parts[-1][0] == "lit":
            self.parts[-1] = ("lit", self.parts[-1][1] + text)
        else:
            self.parts.append((kind, text))

    @property
    def vars(self) -> list[str]:
        return [t for k, t in self.parts if k == "var"]

    def literal(self) -> str | None:
        return None if self.vars else "".join(t for _, t in self.parts)

    def expand(self, env: dict[str, list[str]]) -> list[str] | None:
        """既知の変数（ループ変数・代入）で展開した値の一覧。未知の変数があれば None。"""
        choices = []
        for k, t in self.parts:
            if k == "lit":
                choices.append([t])
            elif t in ("?", "#", "$"):
                choices.append(["0"])
            elif t in env:
                choices.append(env[t])
            else:
                return None
        out = ["".join(c) for c in itertools.product(*choices)]
        return out[:200]


OPS = ["2>&1", "1>&2", ">&2", "&>>", "&>", "2>>", "2>", "1>>", "1>", "<<<", "<<-", "<<", ">>", ">|", "||", "&&",
       ">", "<", "|", ";", "&", "(", ")"]


def tokenize(src: str) -> list:
    toks: list = []
    i, n = 0, len(src)
    cur: Word | None = None
    pending_heredocs: list[tuple[str, bool]] = []

    def flush() -> None:
        nonlocal cur
        if cur is not None and cur.parts:
            toks.append(cur)
        cur = None

    def word() -> Word:
        nonlocal cur
        if cur is None:
            cur = Word()
        return cur

    def read_var(j: int) -> tuple[str, int]:
        if j < n and src[j] == "{":
            k = src.find("}", j)
            if k < 0:
                raise Reject("unterminated ${")
            name = src[j + 1:k]
            name = re.sub(r"^([A-Za-z_][A-Za-z0-9_]*):-$", r"\1", name)   # ${NAME:-}（空の既定値）は $NAME と同じに扱う
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*|[?#$]", name):
                raise Reject("parameter expansion with operators")
            return name, k + 1
        m = re.match(r"[A-Za-z_][A-Za-z0-9_]*|[?#$]", src[j:])
        if not m:
            return "", j
        return m.group(0), j + len(m.group(0))

    while i < n:
        c = src[i]
        if c == "'":
            k = src.find("'", i + 1)
            if k < 0:
                raise Reject("unterminated quote")
            word().add("lit", src[i + 1:k])
            i = k + 1
            continue
        if c == '"':
            j = i + 1
            w = word()
            while True:
                if j >= n:
                    raise Reject("unterminated quote")
                d = src[j]
                if d == '"':
                    break
                if d == "\\" and j + 1 < n and src[j + 1] in '"\\$`\n':
                    w.add("lit", src[j + 1])
                    j += 2
                    continue
                if d == "`" or src.startswith("$(", j):
                    raise Reject("command substitution")
                if d == "$":
                    name, k = read_var(j + 1)
                    if name:
                        w.add("var", name)
                        j = k
                        continue
                w.add("lit", d)
                j += 1
            i = j + 1
            continue
        if c == "\\":
            if i + 1 < n and src[i + 1] == "\n":
                i += 2
                continue
            if i + 1 < n:
                word().add("lit", src[i + 1])
            i += 2
            continue
        if c == "`" or src.startswith("$(", i) or src.startswith("<(", i) or src.startswith(">(", i):
            raise Reject("command or process substitution")
        if c == "$":
            name, k = read_var(i + 1)
            if name:
                word().add("var", name)
                i = k
                continue
            word().add("lit", "$")
            i += 1
            continue
        if c == "#" and cur is None:
            k = src.find("\n", i)
            i = n if k < 0 else k
            continue
        if c == "\n":
            flush()
            toks.append(";")
            i += 1
            for delim, _quoted in pending_heredocs:
                body = []
                while i <= n:
                    k = src.find("\n", i)
                    line = src[i:] if k < 0 else src[i:k]
                    i = n + 1 if k < 0 else k + 1
                    if line.strip("\t") == delim:
                        break
                    body.append(line)
                else:
                    raise Reject("unterminated heredoc")
                if not _quoted and any("$(" in b or "`" in b for b in body):
                    raise Reject("substitution in heredoc")
                if i > n:
                    i = n
            pending_heredocs = []
            continue
        if c in " \t":
            flush()
            i += 1
            continue
        op = next((o for o in OPS if src.startswith(o, i)), None)
        if op and not (op[0].isdigit() and cur is not None):
            flush()
            toks.append(op)
            i += len(op)
            if op in ("<<", "<<-"):
                while i < n and src[i] in " \t":
                    i += 1
                m = re.match(r"""(['"]?)([A-Za-z_][A-Za-z0-9_]*)\1""", src[i:])
                if not m:
                    raise Reject("heredoc delimiter")
                pending_heredocs.append((m.group(2), bool(m.group(1))))
                toks.append(("HEREDOC", m.group(2)))
                i += len(m.group(0))
            continue
        w = word()
        if c in "*?[{" :
            w.glob = True
        if c == "~" and not w.parts:
            w.tilde = True
        w.add("lit", c)
        i += 1
    flush()
    if pending_heredocs:
        raise Reject("unterminated heredoc")
    return toks


# ---------------------------------------------------------------- checks
def real(p: str) -> str:
    """存在する最長の接頭辞で symlink を解決した絶対パス（/tmp → /private/tmp など）。"""
    p = os.path.normpath(p)
    head, tail = p, []
    while head and not os.path.exists(head):
        head, t = os.path.split(head)
        tail.append(t)
        if head in ("", "/"):
            break
    base = os.path.realpath(head) if head else ""
    return os.path.normpath(os.path.join(base, *reversed(tail))) if tail else base


def roots() -> list[str]:
    """読み書きしてよい範囲。試行ディレクトリと、Claude Code がこの試行の作業ディレクトリ用に作る
    バックグラウンド実行の出力置き場（/tmp/claude-<uid>/<作業ディレクトリの - 区切り>/…/tasks/*.output）。"""
    if not TRIAL_DIR:
        return []
    root = os.path.realpath(TRIAL_DIR)
    work = os.path.join(root, "work")
    bg = os.path.join(os.path.realpath("/tmp"), f"claude-{os.getuid()}", re.sub(r"[^A-Za-z0-9]", "-", work))
    return [root, bg]


def inside(path: str, cwd: str) -> bool:
    if path in SPECIAL_OK:
        return True
    rp = real(os.path.join(cwd, path))
    return any(rp == r or rp.startswith(r + os.sep) for r in roots())


def check_path(w: Word, env: dict, cwd: str) -> None:
    if w.tilde:
        raise Reject("~ path")
    vals = w.expand(env)
    if vals is None:
        raise Reject(f"unknown variable in path: {w.vars}")
    for v in vals:
        if w.glob:
            v = re.split(r"[*?\[{]", v, 1)[0] or "."
        if not inside(v, cwd):
            raise Reject(f"path outside the trial directory: {v}")


def lit_or_known(w: Word, env: dict) -> list[str]:
    vals = w.expand(env)
    if vals is None:
        raise Reject(f"unknown variable: {w.vars}")
    return vals


# options that take a value, per command; value kind "path" is checked
OPTS = {
    "head": {"-n": "v", "-c": "v"}, "tail": {"-n": "v", "-c": "v"},
    "sort": {"-k": "v", "-t": "v", "-o": "path", "-S": "v", "-T": "path"},
    "uniq": {"-f": "v", "-s": "v"}, "cut": {"-d": "v", "-f": "v", "-c": "v", "-b": "v"},
    "wc": {}, "cat": {}, "ls": {}, "nl": {"-w": "v", "-s": "v", "-b": "v"}, "tr": {},
    "grep": {"-e": "pat", "-f": "path", "-m": "v", "-A": "v", "-B": "v", "-C": "v", "--include": "v",
             "--exclude": "v", "--color": "v", "--colour": "v", "--max-count": "v", "--regexp": "pat",
             "--file": "path", "--context": "v", "--after-context": "v", "--before-context": "v"},
    "jq": {"--arg": "v2", "--argjson": "v2", "--slurpfile": "vpath", "--rawfile": "vpath", "-f": "path",
           "--from-file": "path", "--indent": "v", "-L": "path"},
    "sed": {"-e": "sedscript", "-f": "path", "--expression": "sedscript", "--file": "path"},
    "mkdir": {"-m": "v"},
}
for _g in ("egrep", "fgrep"):
    OPTS[_g] = OPTS["grep"]
FIRST_POSITIONAL_NOT_PATH = {"grep", "egrep", "fgrep", "jq", "sed"}   # pattern / filter / script
NO_PATH_ARGS = {"tr"}
SAFE_ECHO = {"echo", "printf", "true", ":"}
LABS = {"scalardb-analytics", "bin/scalardb-analytics", "./bin/scalardb-analytics"}
SED_BAD = re.compile(r"(^|[/;{}\n\s\d$])\s*[wWrRe](\s|$)")


def check_sed_script(s: str) -> None:
    if SED_BAD.search(s):
        raise Reject("sed script with w/r/e command")


def check_simple(words: list[Word], redirs: list[tuple[str, Word | None]], env: dict, state: dict) -> None:
    cwd = state["cwd"]
    for op, target in redirs:
        if target is None:
            continue
        if op == "<<<":
            lit_or_known(target, env)
        else:
            check_path(target, env, cwd)
    if not words:
        return
    # 先頭の 代入 NAME=value
    while words and (m := re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)=(.*)", words[0].parts[0][1] if words[0].parts and words[0].parts[0][0] == "lit" else "", re.S)):
        name = m.group(1)
        w = Word()
        w.parts = [("lit", m.group(2))] + words[0].parts[1:]
        env[name] = lit_or_known(w, env)
        words = words[1:]
    if not words:
        return
    name = words[0].literal()
    if name is None:
        raise Reject("command name with variable")
    args = words[1:]
    if name in LABS or (TRIAL_DIR and os.path.isabs(name) and inside(name, cwd) and name.endswith("/bin/scalardb-analytics")):
        for k, a in enumerate(args):
            lv = a.literal()
            if lv in ("--file",) and k + 1 < len(args):
                check_path(args[k + 1], env, cwd)
            elif lv and lv.startswith("--file="):
                w = Word(); w.parts = [("lit", lv.split("=", 1)[1])]
                check_path(w, env, cwd)
        return
    if name in SAFE_ECHO:
        for a in args:
            lit_or_known(a, env)
        return
    if name == "cd":
        if not args:
            state["cwd"] = os.path.expanduser("~")
            return
        vals = lit_or_known(args[-1], env)
        if args[-1].tilde or len(vals) != 1:
            raise Reject("cd target")
        state["cwd"] = real(os.path.join(cwd, vals[0]))
        return
    if name not in OPTS:
        raise Reject(f"command not in the read-only set: {name}")
    if name == "sed" and any((a.literal() or "").startswith(("-i", "--in-place")) for a in args):
        raise Reject("sed -i")
    opts = OPTS[name]
    positional: list[Word] = []
    pattern_given = False
    k = 0
    while k < len(args):
        a = args[k]
        lv = a.literal()
        if lv is not None and lv.startswith("-") and lv not in ("-",) and not positional_only(state):
            key, eq, val = lv.partition("=")
            kind = opts.get(key)
            if kind is None and not key.startswith("--") and len(key) > 2 and opts.get(key[:2]):
                kind, val, eq = opts.get(key[:2]), key[2:], "="   # -n5, -e'pat'
            if kind:
                vals_words = []
                if eq:
                    w = Word(); w.parts = [("lit", val)]
                    vals_words = [w]
                    extra = 1 if kind in ("v2", "vpath") else 0
                else:
                    extra = 2 if kind in ("v2", "vpath") else 1
                vals_words += args[k + 1:k + 1 + extra]
                k += 1 + extra
                if kind in ("path",):
                    for w in vals_words:
                        check_path(w, env, cwd)
                elif kind == "vpath":
                    check_path(vals_words[-1], env, cwd)
                elif kind == "sedscript":
                    pattern_given = True
                    for w in vals_words:
                        check_sed_script("".join(lit_or_known(w, env)))
                elif kind == "pat":
                    pattern_given = True
                    for w in vals_words:
                        lit_or_known(w, env)
                else:
                    for w in vals_words:
                        lit_or_known(w, env)
                if name in ("grep", "egrep", "fgrep") and key in ("-f", "--file"):
                    pattern_given = True
                if name == "jq" and key in ("-f", "--from-file"):
                    pattern_given = True
                if name == "sed" and key in ("-f", "--file"):
                    pattern_given = True
                continue
            if lv == "--":
                state["dashdash"] = True
            k += 1
            continue
        positional.append(a)
        k += 1
    state.pop("dashdash", None)
    if name in FIRST_POSITIONAL_NOT_PATH and not pattern_given and positional:
        first = positional.pop(0)
        if name == "sed":
            for v in lit_or_known(first, env):
                check_sed_script(v)
        else:
            lit_or_known(first, env)
    if name in NO_PATH_ARGS:
        for a in positional:
            lit_or_known(a, env)
        return
    recursive = name in ("grep", "egrep", "fgrep", "ls") and any(
        (a.literal() or "").startswith("-") and "r" in (a.literal() or "").lstrip("-")[:6].lower() for a in args)
    if name == "ls" and not positional:
        w = Word(); w.parts = [("lit", ".")]
        positional = [w]
    if recursive and not positional:
        w = Word(); w.parts = [("lit", ".")]
        positional = [w]
    for a in positional:
        check_path(a, env, cwd)


def positional_only(state: dict) -> bool:
    return bool(state.get("dashdash"))


def evaluate(command: str, cwd: str) -> None:
    toks = tokenize(command)
    state = {"cwd": cwd}
    env: dict[str, list[str]] = {}
    loops: list[str] = []   # 未完の for の変数名
    i = 0
    n = len(toks)
    while i < n:
        # 1つの単純コマンドを、区切り演算子まで集める
        words: list[Word] = []
        redirs: list[tuple[str, Word | None]] = []
        while i < n and not (isinstance(toks[i], str) and toks[i] in (";", "|", "||", "&&", "&", "(", ")")):
            t = toks[i]
            if isinstance(t, str):   # リダイレクト
                if t in ("2>&1", "1>&2", ">&2"):
                    i += 1
                    continue
                if t in ("<<", "<<-"):
                    i += 2           # ("HEREDOC", delim) を読み飛ばす（本文は tokenize で検査済み）
                    continue
                if i + 1 >= n or not isinstance(toks[i + 1], Word):
                    raise Reject(f"redirect without target: {t}")
                redirs.append((t, toks[i + 1]))
                i += 2
                continue
            if isinstance(t, tuple):
                i += 1
                continue
            words.append(t)
            i += 1
        sep = toks[i] if i < n else None
        if sep in ("&", "(", ")"):
            raise Reject(f"operator {sep}")
        i += 1
        # 予約語
        while words and words[0].literal() in ("do", "then") and loops:
            words = words[1:]
        if words and words[0].literal() == "for":
            if len(words) < 3 or words[2].literal() != "in" or words[1].literal() is None:
                raise Reject("for syntax")
            var = words[1].literal()
            vals: list[str] = []
            for w in words[3:]:
                if w.glob:
                    raise Reject("glob in for list")
                vals += lit_or_known(w, env)
            if redirs:
                raise Reject("redirect on for header")
            env[var] = vals or [""]
            loops.append(var)
            continue
        if words and words[0].literal() == "done":
            if not loops:
                raise Reject("done without for")
            loops.pop()
            if len(words) > 1:
                raise Reject("words after done")
            check_simple([], redirs, env, state)
            continue
        if words and words[0].literal() in ("if", "then", "else", "elif", "fi", "while", "until", "case", "esac",
                                            "function", "{", "}", "do", "eval", "exec", "source", ".", "export"):
            raise Reject(f"shell keyword: {words[0].literal()}")
        check_simple(words, redirs, env, state)
    if loops:
        raise Reject("unterminated for")


def main() -> int:
    try:
        ev = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    if ev.get("tool_name") != "Bash":
        return 0
    cmd = (ev.get("tool_input") or {}).get("command") or ""
    cwd = ev.get("cwd") or os.getcwd()
    try:
        evaluate(cmd, cwd)
        decision, reason = "allow", "read-only command within the trial directory (bash_policy.py)"
    except Reject as e:
        decision, reason = "default", str(e)
    except Exception as e:  # 解析できない形は判定しない（通常の権限判定に任せる）
        decision, reason = "default", f"parser error: {type(e).__name__}: {e}"
    if LOG:
        try:
            with open(LOG, "a", encoding="utf-8") as f:
                f.write(json.dumps({"ts": time.time(), "decision": decision, "reason": reason, "cwd": cwd,
                                    "command": cmd[:4000]}, ensure_ascii=False) + "\n")
        except OSError:
            pass
    if decision == "allow":
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                                                 "permissionDecisionReason": reason}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
