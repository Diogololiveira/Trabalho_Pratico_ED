#!/bin/bash
# Prepara os RDS para o ETL (sql/00_setup_rds.sql), usando o master só aqui:
#   1. RDS do CRUD (DB_*): cria o usuário ETL com leitura no schema universidade;
#   2. RDS do DW (DW_DB_*): cria o usuário ETL e o database do esquema estrela.
# Master do DW: DW_DB_USER/DW_DB_PASSWORD; se ausentes, usa DB_USER/DB_PASSWORD.
# As rotinas de ETL usam ETL_DB_USER/ETL_DB_PASSWORD. Nenhum segredo é impresso.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
env_file="$here/../.env"
[ -f "$env_file" ] || { echo "Arquivo não encontrado: $env_file" >&2; exit 1; }
for v in DB_HOST DB_PORT DB_NAME DB_USER DB_PASSWORD DW_DB_HOST DW_DB_PORT DW_DB_NAME ETL_DB_USER ETL_DB_PASSWORD; do
  grep -qE "^$v=.+" "$env_file" || { echo "Falta $v no .env (veja environment.example.env)" >&2; exit 1; }
done
docker run --rm -i --env-file "$env_file" -v "$here/sql:/sql:ro" postgres:18 sh -c '
  set -e
  run() { PGPASSWORD="$5" PGSSLMODE="${PGSSLMODE:-require}" psql -X -q -h "$2" -p "$3" -U "$4" -d "$6" \
    -v papel="$1" -v etl_user="$ETL_DB_USER" -v etl_password="$ETL_DB_PASSWORD" \
    -v dw_db="$DW_DB_NAME" -v src_db="$DB_NAME" -f /sql/00_setup_rds.sql; }
  echo "== RDS do CRUD (origem)"
  run origem "$DB_HOST" "$DB_PORT" "$DB_USER" "$DB_PASSWORD" "$DB_NAME"
  echo "== RDS do esquema estrela (DW)"
  run dw "$DW_DB_HOST" "$DW_DB_PORT" "${DW_DB_USER:-$DB_USER}" "${DW_DB_PASSWORD:-$DB_PASSWORD}" "${DW_DB_ADMIN_DB:-postgres}"'
