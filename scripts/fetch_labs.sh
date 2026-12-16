#!/usr/bin/env bash
# ScalarDB Analytics Labs の配布物（GitHub Release、Apache-2.0）と Java 25 ランタイムを .tools/ に取得する。
# 配布物は公開リポジトリ scalar-labs/scalardb-analytics-labs のリリース資産。curl で取得する（gh も認証も不要）。
# プラットフォームは uname から判定する。配布物があるのは osx_arm64、linux_amd64、linux_arm64 の3つ。
# 判定を上書きするときは LABS_PLATFORM=linux_amd64 のように指定する。
set -euo pipefail
cd "$(dirname "$0")/.."
VER="${LABS_VERSION:-2026.11.24}"
if [[ -z "${LABS_PLATFORM:-}" ]]; then
  case "$(uname -s)/$(uname -m)" in
    Darwin/arm64)                 LABS_PLATFORM=osx_arm64 ;;
    Linux/x86_64|Linux/amd64)     LABS_PLATFORM=linux_amd64 ;;
    Linux/aarch64|Linux/arm64)    LABS_PLATFORM=linux_arm64 ;;
    *) echo "この環境（$(uname -s)/$(uname -m)）向けの Analytics Labs 配布物はありません（osx_arm64、linux_amd64、linux_arm64 のみ）" >&2; exit 1 ;;
  esac
fi
PLAT="$LABS_PLATFORM"
mkdir -p .tools/labs .tools/jdk
if [[ ! -x ".tools/labs/scalardb-analytics-$VER-$PLAT/bin/scalardb-analytics" ]]; then
  echo "Analytics Labs $VER ($PLAT) を取得します" >&2
  (cd .tools/labs && curl -fSL --retry 3 -o "scalardb-analytics-$VER-$PLAT.tar.gz" \
      "https://github.com/scalar-labs/scalardb-analytics-labs/releases/download/v$VER/scalardb-analytics-$VER-$PLAT.tar.gz" \
    && tar -xzf "scalardb-analytics-$VER-$PLAT.tar.gz" && rm -f "scalardb-analytics-$VER-$PLAT.tar.gz")
fi
if ! ls .tools/jdk/jdk-25*/Contents/Home/bin/java >/dev/null 2>&1 && ! ls .tools/jdk/jdk-25*/bin/java >/dev/null 2>&1; then
  case "$PLAT" in osx_arm64) OS=mac; ARCH=aarch64;; linux_arm64) OS=linux; ARCH=aarch64;; linux_amd64) OS=linux; ARCH=x64;; esac
  echo "JDK 25（Eclipse Temurin）を取得します" >&2
  (cd .tools/jdk && curl -fsSL --retry 3 -o jdk.tar.gz "https://api.adoptium.net/v3/binary/latest/25/ga/$OS/$ARCH/jdk/hotspot/normal/eclipse" \
    && tar -xzf jdk.tar.gz && rm -f jdk.tar.gz)
fi
source scripts/labs_env.sh
"$SEMCAT_LABS_BIN" version
