#!/bin/bash
# 読み取り専用ユーザー semcat_ro（SELECT のみ）。実行時間上限は mysqld の --max-execution-time で全体に設定済み
set -euo pipefail
mysql -uroot -p"${MYSQL_ROOT_PASSWORD}" <<SQL
CREATE USER 'semcat_ro'@'%' IDENTIFIED BY '${SEMCAT_RO_PASSWORD}' WITH MAX_USER_CONNECTIONS 8;
GRANT SELECT, SHOW VIEW ON store_db.* TO 'semcat_ro'@'%';
FLUSH PRIVILEGES;
SQL
touch /var/lib/mysql/.semcat_seeded
