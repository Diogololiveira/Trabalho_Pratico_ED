#!/usr/bin/env python3
"""Gera os pipelines Hop que povoam o esquema estrela (03 a 08) e os workflows.

Cada pipeline lê a staging/views de integração (Table Input) e grava uma tabela do schema dw
(Table Output). As regras de integração estão nas consultas abaixo e em sql/02_preparar_dw.sql.
"""
import xml.etree.ElementTree as ET
from pathlib import Path

from generate_database_pipelines import add, base, common_transform, edge, save

ROOT = Path(__file__).resolve().parents[1]

CRUD_DEPTO = """SELECT DISTINCT ON (codigo) codigo, nome
    FROM (SELECT codigo, nome, 1 AS p FROM stg.stg_pg_departamentos
          UNION ALL
          SELECT d->>'_id', d->>'nome', 2 FROM (SELECT documento::jsonb AS d FROM stg.stg_mongo_departamento) m) u
    ORDER BY codigo, p"""

PIPELINES = [
    ("03_dim_departamento", "Departamentos: unidades acadêmicas da UFS (chave = sigla) + departamentos dos CRUDs.",
     "dim_departamento", ["sigla", "nome", "origem"], f"""
WITH csv AS (
    SELECT DISTINCT ON (sigla) sigla, nome
    FROM stg.stg_unidades WHERE coalesce(sigla, '') <> '' ORDER BY sigla, id_unidade
), crud AS (
    {CRUD_DEPTO}
)
SELECT coalesce(csv.sigla, crud.codigo) AS sigla,
       coalesce(csv.nome, crud.nome) AS nome,
       CASE WHEN csv.sigla IS NULL THEN 'crud' WHEN crud.codigo IS NULL THEN 'csv' ELSE 'csv+crud' END AS origem
FROM csv FULL JOIN crud ON crud.codigo = csv.sigla
ORDER BY 1"""),

    ("04_dim_semestre", "Semestres (ano, período) das turmas de graduação e das tabelas de semestre dos CRUDs.",
     "dim_semestre", ["ano", "periodo"], """
SELECT ano, per AS periodo FROM (
    SELECT ano, per FROM stg.v_csv_turma
    UNION SELECT ano, per FROM stg.v_crud_turma
    UNION SELECT ano::int, periodo::int FROM stg.stg_pg_semestres
    UNION SELECT (d->>'ano')::int, (d->>'semestre')::int
          FROM (SELECT documento::jsonb AS d FROM stg.stg_mongo_semestre) m
) s
WHERE ano IS NOT NULL AND per IS NOT NULL
ORDER BY 1, 2"""),

    ("05_dim_disciplina", "Disciplinas: componentes de graduação da UFS + disciplinas dos CRUDs; unidas quando código e nome normalizado coincidem.",
     "dim_disciplina", ["codigo", "nome", "nome_norm", "cr_total", "departamento_key", "origem"], """
WITH csv AS (
    SELECT codigo, nome, nn, cr_total, sigla FROM stg.v_componente WHERE nivel = 'G'
), crud AS (
    SELECT DISTINCT ON (codigo) codigo, nome, dw.norm(nome) AS nn, cr_total, sigla
    FROM (SELECT codigo, nome, nullif(creditos, '')::int AS cr_total, departamento AS sigla, 1 AS p
          FROM stg.stg_pg_disciplinas
          UNION ALL
          SELECT d->>'_id', d->>'nome', (d->>'creditos')::int, d->>'depto_responsavel', 2
          FROM (SELECT documento::jsonb AS d FROM stg.stg_mongo_disciplina) m) u
    ORDER BY codigo, p
)
SELECT coalesce(csv.codigo, crud.codigo) AS codigo,
       coalesce(csv.nome, crud.nome) AS nome,
       coalesce(csv.nn, crud.nn) AS nome_norm,
       coalesce(csv.cr_total, crud.cr_total) AS cr_total,
       dep.departamento_key,
       CASE WHEN csv.codigo IS NULL THEN 'crud' WHEN crud.codigo IS NULL THEN 'csv' ELSE 'csv+crud' END AS origem
FROM csv
FULL JOIN crud ON crud.codigo = csv.codigo AND crud.nn = csv.nn
LEFT JOIN dw.dim_departamento dep ON dep.sigla = coalesce(csv.sigla, crud.sigla)
ORDER BY 1, 3"""),

    ("06_dim_professor", "Professores: CRUD (por matrícula), docentes da UFS (por nome; SIAPE vem mascarado) e nomes citados nas turmas sem cadastro.",
     "dim_professor", ["origem", "id_origem", "nome", "jornada", "formacao", "departamento_key", "cadastrado"], """
WITH crud AS (
    SELECT DISTINCT ON (matricula) matricula, nome, jornada, formacao, departamento
    FROM (SELECT matricula, nome, jornada, formacao, departamento, 1 AS p FROM stg.stg_pg_professores
          UNION ALL
          SELECT d->>'_id', d->>'nome', d->>'tipo_jornada_trabalho', d->>'formacao', d->>'departamento', 2
          FROM (SELECT documento::jsonb AS d FROM stg.stg_mongo_professor) m) u
    ORDER BY matricula, p
), lotacao AS (
    -- lotação vem como nome da unidade; nomes repetidos preferem a unidade do tipo Departamento
    SELECT DISTINCT ON (dw.norm(nome)) dw.norm(nome) AS nn, sigla
    FROM stg.stg_unidades ORDER BY dw.norm(nome), (tipo_academica = 'Departamento') DESC, sigla
), docentes AS (
    SELECT DISTINCT ON (dw.norm(d.nome)) dw.norm(d.nome) AS nn, d.nome, d.tipo_jornada_trabalho, d.formacao, l.sigla
    FROM stg.stg_docentes d LEFT JOIN lotacao l ON l.nn = dw.norm(d.lotacao)
    WHERE dw.norm(d.nome) IS NOT NULL
    ORDER BY dw.norm(d.nome)
), citados AS (
    SELECT DISTINCT ON (dw.norm(n)) dw.norm(n) AS nn, trim(n) AS nome
    FROM stg.v_csv_turma t, unnest(string_to_array(t.docentes, ',')) AS n
    WHERE dw.norm(n) IS NOT NULL
    ORDER BY dw.norm(n)
)
SELECT 'crud' AS origem, c.matricula AS id_origem, c.nome, c.jornada, c.formacao, dep.departamento_key, true AS cadastrado
FROM crud c LEFT JOIN dw.dim_departamento dep ON dep.sigla = c.departamento
UNION ALL
SELECT 'csv', d.nn, d.nome, d.tipo_jornada_trabalho, d.formacao, dep.departamento_key, true
FROM docentes d LEFT JOIN dw.dim_departamento dep ON dep.sigla = d.sigla
UNION ALL
SELECT 'csv', c.nn, c.nome, NULL, NULL, NULL, false
FROM citados c WHERE NOT EXISTS (SELECT 1 FROM docentes d WHERE d.nn = c.nn)"""),

    ("07_fato_turma", "Fato turma: turmas dos CRUDs (com notas) e turmas de graduação da UFS 2020–2026 (sem notas), com as chaves das dimensões.",
     "fato_turma", ["origem", "fonte", "id_origem", "turma", "disciplina_key", "semestre_key", "departamento_key",
                    "campus", "modalidade", "situacao", "capacidade", "matriculados", "media_notas", "aprovados", "reprovados"], """
SELECT 'crud' AS origem, t.fonte, t.id_origem, t.num AS turma, d.disciplina_key, s.semestre_key, d.departamento_key,
       NULL::text AS campus, NULL::text AS modalidade, NULL::text AS situacao, NULL::int AS capacidade,
       t.matriculados, t.media AS media_notas, t.aprovados, t.reprovados
FROM stg.v_crud_turma t
JOIN dw.dim_disciplina d ON d.codigo = t.cod AND d.origem IN ('crud', 'csv+crud')
JOIN dw.dim_semestre s ON s.ano = t.ano AND s.periodo = t.per
UNION ALL
SELECT 'csv', 'csv', t.id_origem, t.turma, d.disciplina_key, s.semestre_key, d.departamento_key,
       t.campus, t.modalidade, t.situacao, t.capacidade,
       t.matriculados, NULL::numeric, NULL::int, NULL::int
FROM stg.v_csv_turma t
JOIN dw.dim_disciplina d ON d.codigo = t.cod AND d.nome_norm = t.nome_norm
JOIN dw.dim_semestre s ON s.ano = t.ano AND s.periodo = t.per"""),

    ("08_fato_turma_professor", "Ponte turma × professor (N:N), sem repetir as métricas da turma.",
     "fato_turma_professor", ["turma_key", "professor_key"], """
SELECT DISTINCT f.turma_key, p.professor_key
FROM stg.v_crud_turma t
JOIN dw.fato_turma f ON f.origem = 'crud' AND f.id_origem = t.id_origem
CROSS JOIN unnest(t.profs) AS m
JOIN dw.dim_professor p ON p.origem = 'crud' AND p.id_origem = m
UNION
SELECT f.turma_key, p.professor_key
FROM stg.v_csv_turma t
JOIN dw.fato_turma f ON f.origem = 'csv' AND f.id_origem = t.id_origem
CROSS JOIN unnest(string_to_array(t.docentes, ',')) AS n
JOIN dw.dim_professor p ON p.origem = 'csv' AND p.id_origem = dw.norm(n)"""),
]


def gui(tr, x, y):
    add(tr, "attributes"); g = ET.SubElement(tr, "GUI"); add(g, "xloc", x); add(g, "yloc", y)


def dw_pipeline(name, description, table, fields, sql):
    root = base(name, description)
    read, write = f"Ler staging para {table}", f"Gravar dw.{table}"
    inp = common_transform(root, read, "TableInput", 100, 100)
    for tag, value in (("connection", "DW_Warehouse"), ("sql", sql.strip()), ("limit", "0"), ("lookup", ""),
                       ("execute_each_row", "N"), ("variables_active", "N")):
        add(inp, tag, value)
    gui(inp, 100, 100)
    out = common_transform(root, write, "TableOutput", 420, 100)
    add(out, "commit", "1000"); add(out, "connection", "DW_Warehouse")
    mapping = ET.SubElement(out, "fields")
    for field in fields:
        f = ET.SubElement(mapping, "field"); add(f, "column_name", field); add(f, "stream_name", field)
    # truncate = N: o dw é esvaziado antes, em 02_preparar_dw.sql (há chaves estrangeiras entre as tabelas).
    for tag, value in (("return_field", ""), ("ignore_errors", "N"), ("partitioning_daily", "N"), ("partitioning_enabled", "N"),
                       ("partitioning_field", ""), ("partitioning_monthly", "N"), ("return_keys", "N"), ("schema", "dw"),
                       ("specify_fields", "Y"), ("table", table), ("tablename_field", ""), ("tablename_in_field", "N"),
                       ("tablename_in_table", "Y"), ("truncate", "N"), ("use_batch", "Y")):
        add(out, tag, value)
    gui(out, 420, 100)
    edge(root, read, write)
    save(root, f"{name}.hpl")


# ---------------------------------------------------------------- workflows

def sql_action(name, file, one_statement=False):
    return ("SQL", name, f"<sql/><useVariableSubstitution>N</useVariableSubstitution><sqlfromfile>T</sqlfromfile>"
            f"<sqlfilename>${{PROJECT_HOME}}/sql/{file}</sqlfilename><sendOneStatement>{'T' if one_statement else 'F'}</sendOneStatement>"
            f"<connection>DW_Warehouse</connection>")


def pipeline_action(name, file):
    return ("PIPELINE", name, "<add_date>N</add_date><add_time>N</add_time><clear_files>N</clear_files><clear_rows>N</clear_rows>"
            "<create_parent_folder>N</create_parent_folder><exec_per_row>N</exec_per_row>"
            f"<filename>${{PROJECT_HOME}}/pipelines/{file}</filename><logext/><logfile/><loglevel>Basic</loglevel>"
            "<parameters><pass_all_parameters>Y</pass_all_parameters></parameters><params_from_previous>N</params_from_previous>"
            "<run_configuration>local</run_configuration><set_append_logfile>N</set_append_logfile><set_logfile>N</set_logfile>"
            "<wait_until_finished>Y</wait_until_finished>")


START = ("SPECIAL", "Start", "<DayOfMonth>1</DayOfMonth><hour>12</hour><intervalMinutes>60</intervalMinutes><intervalSeconds>0</intervalSeconds>"
         "<minutes>0</minutes><repeat>N</repeat><schedulerType>0</schedulerType><weekDay>1</weekDay>")

DW_STEPS = [sql_action("Criar esquema DW", "01_schema.sql"),
            sql_action("Preparar DW", "02_preparar_dw.sql"),
            pipeline_action("Dim departamento", "03_dim_departamento.hpl"),
            pipeline_action("Dim semestre", "04_dim_semestre.hpl"),
            pipeline_action("Dim disciplina", "05_dim_disciplina.hpl"),
            pipeline_action("Dim professor", "06_dim_professor.hpl"),
            pipeline_action("Fato turma", "07_fato_turma.hpl"),
            pipeline_action("Ponte turma professor", "08_fato_turma_professor.hpl"),
            sql_action("Validar DW", "03_validar_dw.sql", one_statement=True)]


def workflow(name, description, rows):
    """rows: lista de linhas do desenho; cada linha é uma lista de ações executadas em sequência."""
    actions, hops, previous = [], [], None
    for r, row in enumerate(rows):
        for c, (kind, label, body) in enumerate(row):
            x, y = 80 + c * 170, 100 + r * 170
            actions.append(f"    <action>\n      <name>{label}</name><type>{kind}</type><attributes/>\n      {body}"
                           f"<parallel>N</parallel><xloc>{x}</xloc><yloc>{y}</yloc><attributes_hac/>\n    </action>")
            if previous:
                unconditional = "Y" if previous == "Start" else "N"
                hops.append(f"    <hop><from>{previous}</from><to>{label}</to><enabled>Y</enabled><evaluation>Y</evaluation>"
                            f"<unconditional>{unconditional}</unconditional></hop>")
            previous = label
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<workflow>
  <name>{name}</name>
  <name_sync_with_filename>Y</name_sync_with_filename>
  <description>{description}</description>
  <extended_description/>
  <workflow_version/>
  <created_user/>
  <created_date/>
  <modified_user/>
  <modified_date/>
  <parameters/>
  <actions>
{chr(10).join(actions)}
  </actions>
  <hops>
{chr(10).join(hops)}
  </hops>
  <notepads/>
  <attributes/>
</workflow>
"""
    (ROOT / "workflows" / f"{name}.hwf").write_text(xml, encoding="utf-8")


def main():
    for args in PIPELINES:
        dw_pipeline(*args)
    landing = [START, sql_action("Preparar staging", "00_landing.sql"),
               pipeline_action("Importar CSVs", "00_csv_landing.hpl"),
               pipeline_action("Importar PostgreSQL", "01_postgres_landing.hpl"),
               pipeline_action("Importar MongoDB", "02_mongodb_landing.hpl")]
    workflow("etl_universidade",
             "ETL completo: CSVs da UFS, PostgreSQL e MongoDB para a staging e dela para o esquema estrela (database universidade_dw).",
             [landing, DW_STEPS])
    workflow("carga_dw",
             "Só a carga do esquema estrela a partir da staging já carregada (pipelines 03 a 08 + validação).",
             [[START] + DW_STEPS[:4], DW_STEPS[4:]])
    workflow("etl_2026_local",
             "Teste local: CSVs com turmas de 2026 e carga do esquema estrela num PostgreSQL local.",
             [[START, sql_action("Preparar staging", "00_landing.sql"), pipeline_action("Importar CSVs 2026", "00_csv_landing_2026.hpl")],
              DW_STEPS])


if __name__ == "__main__":
    main()
