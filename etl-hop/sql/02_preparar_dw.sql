-- Prepara a carga do esquema estrela: views de integração sobre a staging e dw vazio.
-- Os pipelines 03 a 08 leem estas views; recriá-las a cada execução mantém as regras num lugar só.
DROP VIEW IF EXISTS stg.v_csv_turma;
DROP VIEW IF EXISTS stg.v_componente;
DROP VIEW IF EXISTS stg.v_crud_turma;

-- Turmas dos CRUDs. PostgreSQL tem prioridade; o MongoDB entra com as turmas que só existem nele.
-- As duas bases usam IDs diferentes: a correspondência é disciplina + número + ano + período.
CREATE VIEW stg.v_crud_turma AS
SELECT DISTINCT ON (cod, num, ano, per)
       cod || '-' || num || '-' || ano || '.' || per AS id_origem, cod, num, ano, per, fonte,
       matriculados, media, aprovados, reprovados, profs
FROM (
    SELECT t.codigo_disciplina AS cod, t.numero AS num, t.ano::int AS ano, t.periodo::int AS per,
           'postgres' AS fonte,
           coalesce(nullif(m.matriculados, '')::int, 0) AS matriculados,
           nullif(m.media_notas, '')::numeric AS media,
           nullif(m.aprovados, '')::int AS aprovados,
           nullif(m.reprovados, '')::int AS reprovados,
           ARRAY(SELECT l.matricula_professor FROM stg.stg_pg_leciona l WHERE l.id_turma = t.id_turma) AS profs,
           1 AS prioridade
    FROM stg.stg_pg_turmas t
    LEFT JOIN stg.stg_pg_metricas m ON m.id_turma = t.id_turma
    UNION ALL
    SELECT d->>'cod_disc', d->>'numero', (d->>'ano')::int, (d->>'semestre')::int,
           'mongodb',
           coalesce((d->>'matriculados')::int, 0),
           (d->>'media_notas')::numeric,
           (d->>'aprovados')::int,
           (d->>'reprovados')::int,
           ARRAY(SELECT jsonb_array_elements_text(coalesce(d->'professores', '[]'::jsonb))),
           2
    FROM (SELECT documento::jsonb AS d FROM stg.stg_mongo_turma) mt
) u
ORDER BY cod, num, ano, per, prioridade;

-- Componentes da UFS, um por código + nome normalizado (o código sozinho se repete).
-- Se o mesmo par aparece em mais de um nível, prevalece o de graduação.
CREATE VIEW stg.v_componente AS
SELECT DISTINCT ON (codigo, dw.norm(nome))
       codigo, nome, dw.norm(nome) AS nn, nivel,
       CASE WHEN cr_total ~ '^\d+$' THEN cr_total::int END AS cr_total,
       departamento AS sigla
FROM stg.stg_componentes
WHERE coalesce(codigo, '') <> '' AND dw.norm(nome) IS NOT NULL
ORDER BY codigo, dw.norm(nome), (nivel = 'G') DESC, id_componente DESC;

-- Turmas de GRADUAÇÃO dos CSVs (2020–2026): componente de nível G com mesmo código e nome.
-- A UFS não publica ID de turma; cada linha é uma turma, identificada pelo md5 da linha.
CREATE VIEW stg.v_csv_turma AS
SELECT md5(t::text) AS id_origem,
       t.codigo_componente AS cod, c.nn AS nome_norm,
       t.codigo_turma AS turma, t.ano::int AS ano, t.periodo::int AS per,
       t.campus_turma AS campus, t.modalidade_educacao AS modalidade, t.situacao_turma AS situacao,
       nullif(t.capacidade_aluno, '')::int AS capacidade,
       nullif(t.matriculados, '')::int AS matriculados,
       t.docentes
FROM stg.stg_turmas t
JOIN stg.v_componente c ON c.codigo = t.codigo_componente AND c.nn = dw.norm(t.componente_curricular)
WHERE c.nivel = 'G' AND t.ano::int BETWEEN 2020 AND 2026;

-- Esquema estrela vazio antes da carga (rodar de novo dá o mesmo resultado).
TRUNCATE dw.fato_turma_professor, dw.fato_turma, dw.dim_professor,
         dw.dim_disciplina, dw.dim_semestre, dw.dim_departamento RESTART IDENTITY;
