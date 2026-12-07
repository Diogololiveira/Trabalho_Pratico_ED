#!/usr/bin/env python3
"""Generate the CSV landing schema and Apache Hop pipeline from the bundled headers."""
import argparse
import csv
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSV = ROOT / "csvs"
OUT = ROOT / "etl-hop"
SOURCES = {
    "unidades": ("uni-csv-unidades-academicas-da-ufs.csv", "stg_unidades"),
    "componentes": ("com-csv-componentes-curriculares-da-ufs.csv", "stg_componentes"),
    "docentes": ("doc-csv-docentes-da-ufs.csv", "stg_docentes"),
}
SOURCES.update({f"turmas_{year}": (f"tur-csv-turmas-de-{year}.csv", "stg_turmas") for year in range(2020, 2027)})


def add(parent, tag, text=""):
    node = ET.SubElement(parent, tag)
    node.text = str(text)
    return node


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--years", nargs="+", type=int, default=list(range(2020, 2027)))
    parser.add_argument("--output", default="00_csv_landing.hpl")
    args = parser.parse_args()
    sources = {key: value for key, value in SOURCES.items()
               if not key.startswith("turmas_") or int(key.split("_")[1]) in args.years}
    (OUT / "pipelines").mkdir(parents=True, exist_ok=True)
    (OUT / "sql").mkdir(parents=True, exist_ok=True)
    headers = {}
    for key, (filename, _) in SOURCES.items():
        path = CSV / filename
        if not path.is_file():
            raise SystemExit(f"CSV ausente: {path}")
        with path.open(encoding="utf-8-sig", newline="") as stream:
            header = next(csv.reader(stream))
        if not header or len(header) != len(set(header)):
            raise SystemExit(f"Cabeçalho vazio ou duplicado: {filename}")
        headers[key] = header

    # Landing is deliberately text-only: transformations/casts belong in SQL after extraction.
    ddl = ["CREATE SCHEMA IF NOT EXISTS stg;"]
    created = set()
    for key, (_, table) in SOURCES.items():
        if table in created:  # os 7 arquivos anuais de turmas compartilham stg_turmas
            continue
        created.add(table)
        cols = ", ".join(f'"{name}" text' for name in headers[key])
        ddl.append(f"CREATE TABLE IF NOT EXISTS stg.{table} ({cols});")
    ddl.extend([
        "CREATE TABLE IF NOT EXISTS stg.stg_pg_departamentos (codigo text, nome text);",
        "CREATE TABLE IF NOT EXISTS stg.stg_pg_professores (matricula text, nome text, jornada text, formacao text, departamento text);",
        "CREATE TABLE IF NOT EXISTS stg.stg_pg_disciplinas (codigo text, nome text, departamento text, creditos text);",
        "CREATE TABLE IF NOT EXISTS stg.stg_pg_semestres (ano text, periodo text);",
        "CREATE TABLE IF NOT EXISTS stg.stg_pg_turmas (id_turma text, codigo_disciplina text, numero text, ano text, periodo text);",
        "CREATE TABLE IF NOT EXISTS stg.stg_pg_leciona (id_turma text, matricula_professor text);",
        "CREATE TABLE IF NOT EXISTS stg.stg_pg_metricas (id_turma text, matriculados text, media_notas text, aprovados text, reprovados text);",
        "CREATE TABLE IF NOT EXISTS stg.stg_mongo_departamento (documento text);",
        "CREATE TABLE IF NOT EXISTS stg.stg_mongo_professor (documento text);",
        "CREATE TABLE IF NOT EXISTS stg.stg_mongo_disciplina (documento text);",
        "CREATE TABLE IF NOT EXISTS stg.stg_mongo_semestre (documento text);",
        "CREATE TABLE IF NOT EXISTS stg.stg_mongo_turma (documento text);",
    ])
    tables = [line.split()[5].split("(")[0] for line in ddl if line.startswith("CREATE TABLE")]
    ddl.extend(["", "-- Staging é recarregada a cada execução (idempotente).", f"TRUNCATE TABLE {', '.join(tables)};"])
    (OUT / "sql/00_landing.sql").write_text("\n".join(ddl) + "\n", encoding="utf-8")

    pipeline = ET.Element("pipeline")
    info = ET.SubElement(pipeline, "info")
    for tag, text in (("name", "00_csv_landing"), ("name_sync_with_filename", "Y"), ("description", "Importa os CSVs UFS para staging sem conversões implícitas."), ("extended_description", ""), ("pipeline_version", ""), ("pipeline_type", "Normal")):
        add(info, tag, text)
    add(info, "parameters")
    for tag, value in (("capture_transform_performance", "N"), ("transform_performance_capturing_delay", "1000"), ("transform_performance_capturing_size_limit", "100"), ("created_user", ""), ("created_date", ""), ("modified_user", ""), ("modified_date", "")):
        add(info, tag, value)
    add(pipeline, "notepads")
    order = ET.SubElement(pipeline, "order")

    # One output per logical CSV type. Hop fans the seven year files into one table output.
    outputs = {}
    for i, table in enumerate(("stg_unidades", "stg_componentes", "stg_docentes", "stg_turmas")):
        name = f"Gravar {table}"
        outputs[table] = name
        hop = ET.SubElement(order, "hop")
        add(hop, "from", name)  # replaced below when input transforms are added
        add(hop, "to", name)
        add(hop, "enabled", "N")

    # Remove placeholders and create enabled edges.
    for hop in list(order):
        order.remove(hop)

    transforms = []
    positions = {}
    for index, (key, (filename, table)) in enumerate(sources.items()):
        name = f"CSV {key}"
        x, y = 80 + (index % 4) * 230, 80 + (index // 4) * 170
        tr = ET.Element("transform")
        add(tr, "name", name); add(tr, "type", "CSVInput")
        for tag, value in (("description", ""), ("distribute", "Y"), ("custom_distribution", ""), ("copies", "1")):
            add(tr, tag, value)
        part = ET.SubElement(tr, "partitioning"); add(part, "method", "none"); add(part, "schema_name", "")
        for tag, value in (("filename", f"${{CSV_DIR}}/{filename}"), ("filename_field", ""), ("rownum_field", ""), ("include_filename", "N"), ("separator", ","), ("enclosure", '"'), ("header", "Y"), ("buffer_size", "50000"), ("lazy_conversion", "N"), ("add_filename_result", "N"), ("parallel", "N"), ("newline_possible", "N"), ("encoding", "UTF-8")):
            add(tr, tag, value)
        fields = ET.SubElement(tr, "fields")
        for field in headers[key]:
            node = ET.SubElement(fields, "field")
            for tag, value in (("name", field), ("type", "String"), ("format", ""), ("currency", ""), ("decimal", "."), ("group", ","), ("length", "-1"), ("precision", "-1"), ("trim_type", "none")):
                add(node, tag, value)
        add(tr, "attributes")
        gui = ET.SubElement(tr, "GUI"); add(gui, "xloc", x); add(gui, "yloc", y)
        transforms.append(tr)
        positions[name] = (x, y)
        h = ET.SubElement(order, "hop"); add(h, "from", name); add(h, "to", outputs[table]); add(h, "enabled", "Y")

    for index, (table, name) in enumerate(outputs.items()):
        sample_key = next(k for k, (_, t) in sources.items() if t == table)
        tr = ET.Element("transform")
        add(tr, "name", name); add(tr, "type", "TableOutput")
        for tag, value in (("description", ""), ("distribute", "Y"), ("custom_distribution", ""), ("copies", "1")):
            add(tr, tag, value)
        part = ET.SubElement(tr, "partitioning"); add(part, "method", "none"); add(part, "schema_name", "")
        for tag, value in (("commit", "1000"), ("connection", "DW_Warehouse")):
            add(tr, tag, value)
        field_list = ET.SubElement(tr, "fields")
        for col in headers[sample_key]:
            f = ET.SubElement(field_list, "field"); add(f, "column_name", col); add(f, "stream_name", col)
        for tag, value in (("return_field", ""), ("ignore_errors", "N"), ("partitioning_daily", "N"), ("partitioning_enabled", "N"), ("partitioning_field", ""), ("partitioning_monthly", "N"), ("return_keys", "N"), ("schema", "stg"), ("specify_fields", "Y"), ("table", table), ("tablename_field", ""), ("tablename_in_field", "N"), ("tablename_in_table", "Y"), ("truncate", "Y"), ("use_batch", "Y")):
            add(tr, tag, value)
        add(tr, "attributes")
        gui = ET.SubElement(tr, "GUI"); add(gui, "xloc", 1120); add(gui, "yloc", 100 + index * 160)
        transforms.append(tr)
    for tr in transforms:
        pipeline.append(tr)
    add(pipeline, "transform_error_handling")
    add(pipeline, "attributes")
    ET.indent(pipeline, space="  ")
    ET.ElementTree(pipeline).write(OUT / "pipelines" / args.output, encoding="UTF-8", xml_declaration=True)


if __name__ == "__main__":
    main()
