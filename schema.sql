\set ON_ERROR_STOP on
\if :{?schema_postgres}
\else
\set schema_postgres streaming_lab
\endif
\if :{?usuario_postgres}
\else
\echo 'Informe -v usuario_postgres com o usuario de escrita ja criado.'
\endif

BEGIN;
CREATE SCHEMA IF NOT EXISTS :"schema_postgres";
CREATE TABLE IF NOT EXISTS :"schema_postgres".transacoes (
    transaction_id uuid PRIMARY KEY,
    job_id uuid NOT NULL,
    cliente text NOT NULL,
    valor numeric(18, 2) NOT NULL CHECK (valor > 0),
    regiao text NOT NULL,
    status text NOT NULL CHECK (status IN ('APPROVED', 'REJECTED'))
);
GRANT USAGE ON SCHEMA :"schema_postgres" TO :"usuario_postgres";
GRANT INSERT ON :"schema_postgres".transacoes TO :"usuario_postgres";
GRANT SELECT (transaction_id) ON :"schema_postgres".transacoes TO :"usuario_postgres";
\if :{?usuario_leitura}
GRANT USAGE ON SCHEMA :"schema_postgres" TO :"usuario_leitura";
GRANT SELECT ON :"schema_postgres".transacoes TO :"usuario_leitura";
\endif
COMMIT;
