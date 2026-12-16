#!/usr/bin/env bash
# .env が無ければランダムなパスワードで生成する（.env は gitignore 済み）
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -f .env ]]; then echo ".env は既にあります"; exit 0; fi
gen() { LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 24; }
sed -e "s/change-me-admin/$(gen)/" -e "s/change-me-ro/$(gen)/" \
    -e "s/change-me-catalog/$(gen)/" -e "s/change-me-root/$(gen)/" .env.example > .env
chmod 600 .env
echo ".env を生成しました"
