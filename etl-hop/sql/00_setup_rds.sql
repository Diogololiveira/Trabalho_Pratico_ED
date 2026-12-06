-- Preparação dos RDS (rodar UMA vez, como master, via scripts/setup_rds.sh).
-- O script roda este arquivo duas vezes, uma em cada servidor:
--   papel=origem: RDS do CRUD  -> usuário ETL com leitura no schema universidade (src_db);
--   papel=dw:     RDS do DW    -> usuário ETL e database do esquema estrela (dw_db), onde ele cria stg e dw.
-- Se origem e DW forem o mesmo servidor, as duas execuções caem no mesmo lugar sem conflito.
-- Variáveis psql: papel, etl_user, etl_password, dw_db, src_db. Idempotente.
\set ON_ERROR_STOP on

SELECT format('CREATE ROLE %I LOGIN PASSWORD %L', :'etl_user', :'etl_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'etl_user') \gexec
SELECT format('ALTER ROLE %I LOGIN PASSWORD %L', :'etl_user', :'etl_password') \gexec

SELECT :'papel' = 'dw' AS eh_dw \gset
\if :eh_dw
SELECT format('CREATE DATABASE %I', :'dw_db')
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'dw_db') \gexec
-- Só o usuário ETL (e o master) conecta; o ETL cria os próprios schemas.
REVOKE ALL ON DATABASE :"dw_db" FROM PUBLIC;
GRANT CONNECT, CREATE, TEMPORARY ON DATABASE :"dw_db" TO :"etl_user";
\echo 'DW pronto: usuário' :etl_user 'com escrita em' :dw_db
\else
-- Origem relacional: somente leitura no schema do CRUD, inclusive tabelas criadas depois.
GRANT CONNECT ON DATABASE :"src_db" TO :"etl_user";
GRANT USAGE ON SCHEMA universidade TO :"etl_user";
GRANT SELECT ON ALL TABLES IN SCHEMA universidade TO :"etl_user";
ALTER DEFAULT PRIVILEGES IN SCHEMA universidade GRANT SELECT ON TABLES TO :"etl_user";
\echo 'Origem pronta: usuário' :etl_user 'com leitura em' :src_db '(schema universidade)'
\endif
