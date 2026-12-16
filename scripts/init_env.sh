#!/usr/bin/env bash
# .env が無ければランダムなパスワードで生成する（.env は gitignore 済み）
# 既存の sem-cat スタックと別のコンテナ・ボリュームで動かすときは、
#   COMPOSE_PROJECT_NAME=semcat-test scripts/init_env.sh
# のように指定する（.env の COMPOSE_PROJECT_NAME に書き込まれる。ホストポートは同じなので同時には起動できない）。
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -f .env ]]; then echo ".env は既にあります（COMPOSE_PROJECT_NAME=$(sed -n 's/^COMPOSE_PROJECT_NAME=//p' .env)）"; exit 0; fi
gen() { LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 24; }
PROJECT="${COMPOSE_PROJECT_NAME:-sem-cat}"
sed -e "s/change-me-admin/$(gen)/" -e "s/change-me-ro/$(gen)/" \
    -e "s/change-me-catalog/$(gen)/" -e "s/change-me-root/$(gen)/" \
    -e "s/^COMPOSE_PROJECT_NAME=.*/COMPOSE_PROJECT_NAME=$PROJECT/" .env.example > .env
chmod 600 .env
echo ".env を生成しました（COMPOSE_PROJECT_NAME=${PROJECT}）"
