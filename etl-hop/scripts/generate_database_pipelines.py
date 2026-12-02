#!/usr/bin/env python3
"""Generate Hop pipelines for read-only PostgreSQL and MongoDB landing loads."""
import json
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PG_QUERIES = {
    "departamentos": ("stg_pg_departamentos", "SELECT cod_depto::text AS codigo, nome FROM universidade.departamento ORDER BY cod_depto", ["codigo", "nome"]),
    "professores": ("stg_pg_professores", "SELECT p.mat_professor::text AS matricula, u.nome, p.tipo_jornada_trabalho::text AS jornada, p.formacao::text AS formacao, p.departamento FROM universidade.professor p LEFT JOIN universidade.usuario u ON u.cpf=p.cpf ORDER BY p.mat_professor", ["matricula", "nome", "jornada", "formacao", "departamento"]),
    "disciplinas": ("stg_pg_disciplinas", "SELECT cod_disc AS codigo, nome, depto_responsavel AS departamento, creditos::text AS creditos FROM universidade.disciplina ORDER BY cod_disc", ["codigo", "nome", "departamento", "creditos"]),
    "semestres": ("stg_pg_semestres", "SELECT ano::text AS ano, semestre::text AS periodo FROM universidade.semestre ORDER BY ano, semestre", ["ano", "periodo"]),
    "turmas": ("stg_pg_turmas", "SELECT id_turma::text AS id_turma, cod_disc AS codigo_disciplina, numero::text AS numero, ano::text AS ano, semestre::text AS periodo FROM universidade.turma ORDER BY id_turma", ["id_turma", "codigo_disciplina", "numero", "ano", "periodo"]),
    "leciona": ("stg_pg_leciona", "SELECT id_turma::text AS id_turma, mat_professor::text AS matricula_professor FROM universidade.leciona ORDER BY id_turma, mat_professor", ["id_turma", "matricula_professor"]),
    "metricas_turma": ("stg_pg_metricas", "SELECT id_turma::text AS id_turma, count(*)::text AS matriculados, CASE WHEN count(nota)>0 THEN avg(nota)::text END AS media_notas, CASE WHEN count(nota)>0 THEN count(*) FILTER (WHERE nota>=5)::text END AS aprovados, CASE WHEN count(nota)>0 THEN count(*) FILTER (WHERE nota<5)::text END AS reprovados FROM universidade.cursa GROUP BY id_turma ORDER BY id_turma", ["id_turma", "matriculados", "media_notas", "aprovados", "reprovados"]),
}
MONGO_QUERIES = {
    "departamento": [{"$project": {"_id": 1, "nome": 1}}],
    "professor": [
        {"$lookup": {"from": "usuario", "localField": "cpf", "foreignField": "_id", "as": "u"}},
        {"$project": {"_id": 1, "nome": {"$arrayElemAt": ["$u.nome", 0]}, "departamento": 1, "formacao": 1, "tipo_jornada_trabalho": 1}},
    ],
    "disciplina": [{"$project": {"_id": 1, "nome": 1, "depto_responsavel": 1, "creditos": 1}}],
    "semestre": [{"$project": {"ano": 1, "semestre": 1}}],
    "turma": [
        {"$set": {"_matriculas": {"$ifNull": ["$matriculas", []]}}},
        {"$set": {"_notas": {"$filter": {"input": "$_matriculas", "as": "m", "cond": {"$ne": ["$$m.nota", None]}}}}},
        {"$project": {
            "_id": 1, "cod_disc": 1, "numero": 1, "ano": 1, "semestre": 1,
            "professores": {"$ifNull": ["$professores", []]},
            "matriculados": {"$size": "$_matriculas"},
            "media_notas": {"$cond": [{"$gt": [{"$size": "$_notas"}, 0]}, {"$avg": "$_notas.nota"}, None]},
            "aprovados": {"$cond": [{"$gt": [{"$size": "$_notas"}, 0]}, {"$size": {"$filter": {"input": "$_notas", "as": "m", "cond": {"$gte": ["$$m.nota", 5]}}}}, None]},
            "reprovados": {"$cond": [{"$gt": [{"$size": "$_notas"}, 0]}, {"$size": {"$filter": {"input": "$_notas", "as": "m", "cond": {"$lt": ["$$m.nota", 5]}}}}, None]},
        }},
    ],
}


def add(parent, tag, text=""):
    node = ET.SubElement(parent, tag)
    node.text = str(text)
    return node


def base(name, description):
    root = ET.Element("pipeline")
    info = ET.SubElement(root, "info")
    for tag, value in (("name", name), ("name_sync_with_filename", "Y"), ("description", description), ("extended_description", ""), ("pipeline_version", ""), ("pipeline_type", "Normal")):
        add(info, tag, value)
    add(info, "parameters")
    for tag, value in (("capture_transform_performance", "N"), ("transform_performance_capturing_delay", "1000"), ("transform_performance_capturing_size_limit", "100"), ("created_user", ""), ("created_date", ""), ("modified_user", ""), ("modified_date", "")):
        add(info, tag, value)
    add(root, "notepads")
    add(root, "order")
    return root


def common_transform(parent, name, kind, x, y):
    tr = ET.SubElement(parent, "transform")
    add(tr, "name", name); add(tr, "type", kind)
    for tag, value in (("description", ""), ("distribute", "Y"), ("custom_distribution", ""), ("copies", "1")):
        add(tr, tag, value)
    partition = ET.SubElement(tr, "partitioning"); add(partition, "method", "none"); add(partition, "schema_name", "")
    return tr


def table_output(parent, label, table, fields, x, y):
    tr = common_transform(parent, label, "TableOutput", x, y)
    add(tr, "commit", "1000"); add(tr, "connection", "DW_Warehouse")
    mapping = ET.SubElement(tr, "fields")
    for field in fields:
        f = ET.SubElement(mapping, "field"); add(f, "column_name", field); add(f, "stream_name", field)
    for tag, value in (("return_field", ""), ("ignore_errors", "N"), ("partitioning_daily", "N"), ("partitioning_enabled", "N"), ("partitioning_field", ""), ("partitioning_monthly", "N"), ("return_keys", "N"), ("schema", "stg"), ("specify_fields", "Y"), ("table", table), ("tablename_field", ""), ("tablename_in_field", "N"), ("tablename_in_table", "Y"), ("truncate", "Y"), ("use_batch", "Y")):
        add(tr, tag, value)
    add(tr, "attributes"); gui = ET.SubElement(tr, "GUI"); add(gui, "xloc", x); add(gui, "yloc", y)
    return tr


def edge(root, src, dst):
    hop = ET.SubElement(root.find("order"), "hop")
    add(hop, "from", src); add(hop, "to", dst); add(hop, "enabled", "Y")


def save(root, filename):
    add(root, "transform_error_handling"); add(root, "attributes")
    ET.indent(root, space="  ")
    ET.ElementTree(root).write(ROOT / "pipelines" / filename, encoding="UTF-8", xml_declaration=True)


def main():
    (ROOT / "pipelines").mkdir(parents=True, exist_ok=True)
    pg = base("01_postgres_landing", "Lê tabelas do esquema universidade em modo somente leitura e grava staging.")
    for i, (name, (target, sql, fields)) in enumerate(PG_QUERIES.items()):
        y = 80 + i * 125
        inp = common_transform(pg, f"Ler {name}", "TableInput", 100, y)
        add(inp, "connection", "Postgres_Source"); add(inp, "sql", sql); add(inp, "limit", "0"); add(inp, "lookup", ""); add(inp, "execute_each_row", "N"); add(inp, "variables_active", "N")
        add(inp, "attributes"); gui = ET.SubElement(inp, "GUI"); add(gui, "xloc", 100); add(gui, "yloc", y)
        out = table_output(pg, f"Gravar {target}", target, fields, 520, y)
        edge(pg, f"Ler {name}", f"Gravar {target}")
    save(pg, "01_postgres_landing.hpl")

    mongo = base("02_mongodb_landing", "Lê projeções MongoDB e agrega métricas sem copiar identificadores de estudantes para staging.")
    for i, (collection, query) in enumerate(MONGO_QUERIES.items()):
        y = 80 + i * 145
        inp = common_transform(mongo, f"Ler Mongo {collection}", "MongoDbInput", 100, y)
        for tag, value in (("connection", "MongoDB_Source"), ("fields_name", ""), ("collection", collection), ("json_field_name", "documento"), ("json_query", json.dumps(query, ensure_ascii=False)), ("output_json", "Y"), ("query_is_pipeline", "Y"), ("execute_for_each_row", "N")):
            add(inp, tag, value)
        add(inp, "mongo_fields"); add(inp, "attributes"); gui = ET.SubElement(inp, "GUI"); add(gui, "xloc", 100); add(gui, "yloc", y)
        out = table_output(mongo, f"Gravar stg_mongo_{collection}", f"stg_mongo_{collection}", ["documento"], 520, y)
        edge(mongo, f"Ler Mongo {collection}", f"Gravar stg_mongo_{collection}")
    save(mongo, "02_mongodb_landing.hpl")


if __name__ == "__main__":
    main()
