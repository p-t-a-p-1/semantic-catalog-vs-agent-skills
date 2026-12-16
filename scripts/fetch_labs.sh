#!/usr/bin/env bash
# ScalarDB Analytics Labs の配布物（GitHub Release、Apache-2.0）と Java 25 ランタイムを .tools/ に取得する。
# 配布物は公開リポジトリ scalar-labs/scalardb-analytics-labs のリリース資産。gh CLI が必要。
set -euo pipefail
cd "$(dirname "$0")/.."
VER="${LABS_VERSION:-2026.11.24}"; PLAT="${LABS_PLATFORM:-osx_arm64}"
mkdir -p .tools/labs .tools/jdk
if [[ ! -x ".tools/labs/scalardb-analytics-$VER-$PLAT/bin/scalardb-analytics" ]]; then
  (cd .tools/labs && gh release download "v$VER" --repo scalar-labs/scalardb-analytics-labs \
      --pattern "scalardb-analytics-$VER-$PLAT.tar.gz" --clobber \
    && tar -xzf "scalardb-analytics-$VER-$PLAT.tar.gz" && rm -f "scalardb-analytics-$VER-$PLAT.tar.gz")
fi
if ! ls .tools/jdk/jdk-25*/Contents/Home/bin/java >/dev/null 2>&1 && ! ls .tools/jdk/jdk-25*/bin/java >/dev/null 2>&1; then
  case "$PLAT" in osx_arm64) OS=mac; ARCH=aarch64;; linux_arm64) OS=linux; ARCH=aarch64;; linux_amd64) OS=linux; ARCH=x64;; esac
  (cd .tools/jdk && curl -fsSL -o jdk.tar.gz "https://api.adoptium.net/v3/binary/latest/25/ga/$OS/$ARCH/jdk/hotspot/normal/eclipse" \
    && tar -xzf jdk.tar.gz && rm -f jdk.tar.gz)
fi
source scripts/labs_env.sh
"$SEMCAT_LABS_BIN" version
