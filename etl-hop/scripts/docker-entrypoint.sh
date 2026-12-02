#!/bin/bash
set -euo pipefail
python3 /files/etl-hop/scripts/render_hop_environment.py
export HOP_ENVIRONMENT_NAME=etl
export HOP_ENVIRONMENT_CONFIG_FILE_NAME_PATHS=/tmp/hop-environment.json

# Hop Web: registra projeto e ambiente e os marca como padrão, para a interface já abrir
# no projeto "universidade" (sem isso abre no projeto "default"). O run-web.sh pula o que já existe.
if [ -n "${HOP_WEB_CONF:-}" ]; then
  "$HOP_WEB_CONF" --project="$HOP_PROJECT_NAME" --project-create --project-home="$HOP_PROJECT_FOLDER" \
    --project-config-file="$HOP_PROJECT_CONFIG_FILE_NAME" --project-keep-config-file >/dev/null
  "$HOP_WEB_CONF" --environment="$HOP_ENVIRONMENT_NAME" --environment-create --environment-project="$HOP_PROJECT_NAME" \
    --environment-purpose="Apache Hop docker container" \
    --environment-config-files="$HOP_ENVIRONMENT_CONFIG_FILE_NAME_PATHS" >/dev/null
  "$HOP_WEB_CONF" --default-project="$HOP_PROJECT_NAME" --default-environment="$HOP_ENVIRONMENT_NAME" >/dev/null
  # A sessão da interface não ativa o ambiente, então as mesmas variáveis vão também para a
  # configuração global do Hop dentro do container (nunca para o repositório).
  python3 - "$HOP_CONFIG_FOLDER/hop-config.json" "$HOP_ENVIRONMENT_CONFIG_FILE_NAME_PATHS" <<'PY'
import json, sys
cfg_path, env_path = sys.argv[1], sys.argv[2]
cfg = json.load(open(cfg_path, encoding="utf-8"))
new = json.load(open(env_path, encoding="utf-8"))["variables"]
names = {v["name"] for v in new}
cfg["variables"] = [v for v in cfg.get("variables", []) if v.get("name") not in names] + new
json.dump(cfg, open(cfg_path, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
PY
fi

# HOP_START_SCRIPT permite reutilizar este entrypoint no Hop Web (/tmp/run-web.sh).
exec /bin/bash "${HOP_START_SCRIPT:-/opt/hop/run.sh}"
