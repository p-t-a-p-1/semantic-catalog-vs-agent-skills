# source して使う：Analytics Labs CLI と Java 25、.env の値を環境に読み込む
_root="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/.." && pwd)"
_jh="$(ls -d "$_root"/.tools/jdk/jdk-25*/Contents/Home 2>/dev/null || ls -d "$_root"/.tools/jdk/jdk-25* 2>/dev/null)"
export JAVA_HOME="$(echo "$_jh" | head -1)"
export SEMCAT_LABS_HOME="$(ls -d "$_root"/.tools/labs/scalardb-analytics-* 2>/dev/null | head -1)"
export SEMCAT_LABS_BIN="$SEMCAT_LABS_HOME/bin/scalardb-analytics"
export SEMCAT_HOME="$_root"
if [[ -f "$_root/.env" ]]; then set -a; source "$_root/.env"; set +a; fi
unset _root _jh
