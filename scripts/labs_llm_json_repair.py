"""labs_llm_command.sh 用：モデルの答え（標準入力）を、プロンプトが求めた形に読めるか確かめ、最小限だけ直す。

  labs_llm_json_repair.py [--drop-malformed]
  終了コード 0: 読める（直したものを標準出力へ）、1: JSON として読めない、2: JSON だが求められた形でない

(1) Haiku 5.5 は入れ子の深い JSON（field-meaning-inference など）で、閉じ括弧 `}` を1つ多く書くことがある
    （例: `..."}}}}}, {"ref": ...`）。パーサが「区切りの , が来るはずの位置」で余分な `}` や `]` を見つけたときだけ
    それを1文字削る（最大20回）。文字列の中身は変えない。
(2) `{"targets": [{"ref": ..., "values": {"<predicate>": {"value": ..., "basis": ...}}}]}` 形式の答えで、
    predicate の中身が value と basis を持たない（citation を predicate と同じ階層に書く、time-meaning の中身を
    value で包まない、など）ときは形の誤りとして 2 を返す。呼び出し側はモデルを呼び直す。
    --drop-malformed のときは、その predicate だけを取り除いて 0 を返す（プロンプトの「推論できない predicate は省く」
    と同じ扱い）。最後の試行でだけ使う。
(3) JSON の前後に説明文が付いた答えは、最初の `{` から最後の `}` までを読む。
"""
import json
import sys

drop = "--drop-malformed" in sys.argv
s = sys.stdin.read()
doc = None
for _ in range(20):
    try:
        doc = json.loads(s)
        break
    except json.JSONDecodeError as e:
        if e.msg.startswith("Expecting ',' delimiter") and e.pos < len(s) and s[e.pos] in "}]":
            s = s[:e.pos] + s[e.pos + 1:]
            continue
        break
if doc is None:
    # (3) 2026-12-17（r2）：JSON の前後に説明文が付いたときは、最初の `{` から最後の `}` までだけを読む（中身は変えない）
    i, j = s.find("{"), s.rfind("}")
    if 0 <= i < j:
        try:
            doc = json.loads(s[i:j + 1])
        except json.JSONDecodeError:
            doc = None
if doc is None:
    sys.exit(1)

bad = 0
if isinstance(doc, dict) and isinstance(doc.get("targets"), list):
    for t in doc["targets"]:
        vals = t.get("values") if isinstance(t, dict) else None
        if not isinstance(vals, dict):
            continue
        for k in list(vals):
            v = vals[k]
            ok = isinstance(v, dict) and v.get("value") not in (None, "") and bool(v.get("basis"))
            if not ok:
                bad += 1
                if drop:
                    del vals[k]
if bad and not drop:
    sys.exit(2)
if bad:
    sys.stderr.write(f"dropped {bad} malformed predicate value(s)\n")
sys.stdout.write(json.dumps(doc, ensure_ascii=False))
