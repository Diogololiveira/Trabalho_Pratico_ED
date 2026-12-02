#!/bin/bash
# Cria no RDS o database do esquema estrela e o usuário ETL (sql/00_setup_rds.sql).
# Usa as credenciais master (DB_USER/DB_PASSWORD) do ../.env só para esta preparação;
# as rotinas de ETL usam ETL_DB_USER/ETL_DB_PASSWORD. Nada é impresso além do resultado.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
env_file="$here/../.env"
[ -f "$env_file" ] || { echo "Arquivo não encontrado: $env_file" >&2; exit 1; }
for v in DB_HOST DB_PORT DB_NAME DB_USER DB_PASSWORD DW_DB_NAME ETL_DB_USER ETL_DB_PASSWORD; do
  grep -qE "^$v=.+" "$env_file" || { echo "Falta $v no .env (veja environment.example.env)" >&2; exit 1; }
done
docker run --rm -i --env-file "$env_file" -v "$here/sql:/sql:ro" postgres:16 sh -c '
  PGPASSWORD="$DB_PASSWORD" PGSSLMODE="${PGSSLMODE:-require}" psql -X -q \
    -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" \
    -v etl_user="$ETL_DB_USER" -v etl_password="$ETL_DB_PASSWORD" \
    -v dw_db="$DW_DB_NAME" -v src_db="$DB_NAME" -f /sql/00_setup_rds.sql'
