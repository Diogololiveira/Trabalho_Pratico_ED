#!/usr/bin/env python3
"""Render Hop's variable environment from container env without logging secrets."""
import json
import os
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

VARIABLES = (
    # DB_* = RDS do CRUD (origem); DW_DB_* = RDS do esquema estrela (pode ser outra instância).
    # As rotinas de ETL usam o usuário dedicado ETL_DB_USER (DB_USER é o master, só para o setup).
    "DB_HOST", "DB_PORT", "DB_NAME", "DW_DB_HOST", "DW_DB_PORT", "DW_DB_NAME",
    "ETL_DB_USER", "ETL_DB_PASSWORD",
)

REQUIRED = VARIABLES + ("MONGO_URI",)


def missing_variables(env) -> list[str]:
    """Names of required variables that are absent or blank (values never returned)."""
    return [key for key in REQUIRED if not env.get(key, "").strip()]


def mongo_variables(uri: str, database: str) -> dict[str, str]:
    # connectionType e authenticationMechanism são enums no metadata do Hop e não aceitam
    # variáveis; MongoDB_Source.json fixa STANDARD + SCRAM_SHA_256, então só aceitamos isso.
    parsed = urlsplit(uri)
    if parsed.scheme != "mongodb" or not parsed.hostname:
        raise ValueError("MONGO_URI must be a valid mongodb:// URI (mongodb+srv is not supported)")
    if "," in parsed.netloc.split("@")[-1]:
        raise ValueError("MONGO_URI with multiple hosts is not supported by this Hop metadata")
    query = parse_qs(parsed.query)
    mechanism = query.get("authMechanism", ["SCRAM-SHA-256"])[0]
    if mechanism != "SCRAM-SHA-256":
        raise ValueError("MONGO_URI authMechanism must be SCRAM-SHA-256")
    db_name = database or parsed.path.lstrip("/").split("/", 1)[0]
    if not db_name:
        raise ValueError("MONGO_DB or a database path in MONGO_URI is required")
    return {
        "HOP_MONGO_HOST": parsed.hostname,
        "HOP_MONGO_PORT": str(parsed.port or 27017),
        "HOP_MONGO_DATABASE": db_name,
        "HOP_MONGO_USER": unquote(parsed.username or ""),
        "HOP_MONGO_PASSWORD": unquote(parsed.password or ""),
        "HOP_MONGO_AUTH_SOURCE": query.get("authSource", [db_name or "admin"])[0],
        "HOP_MONGO_APP_NAME": query.get("appName", [""])[0],
    }


def main() -> None:
    missing = missing_variables(os.environ)
    if missing:
        raise SystemExit(
            "Variáveis obrigatórias ausentes ou vazias no .env: " + ", ".join(missing)
            + ". Preencha-as em ../.env (veja environment.example.env)."
        )
    variables = {key: os.environ[key] for key in VARIABLES if key in os.environ}
    uri = os.environ.get("MONGO_URI", "")
    if uri:
        variables.update(mongo_variables(uri, os.environ.get("MONGO_DB", "")))
    # Caminhos do container por padrão; o render_hop_gui_env.sh troca pelos da máquina (Hop GUI).
    variables["PROJECT_HOME"] = os.environ.get("PROJECT_HOME_PATH", "/files/etl-hop")
    variables["CSV_DIR"] = os.environ.get("CSV_DIR_PATH", "/files/csvs")
    destination = Path(os.environ.get("HOP_ENVIRONMENT_FILE", "/tmp/hop-environment.json"))
    destination.write_text(
        json.dumps({"variables": [{"name": k, "value": v, "description": ""} for k, v in variables.items()]}, ensure_ascii=False),
        encoding="utf-8",
    )
    destination.chmod(0o600)


if __name__ == "__main__":
    main()
