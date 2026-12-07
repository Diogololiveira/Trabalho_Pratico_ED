#!/bin/bash
# Gera o arquivo de ambiente do Hop GUI instalado na máquina a partir do ../.env,
# com os caminhos locais do projeto e dos CSVs. O arquivo contém senhas: fica fora do git.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
out="$here/environment.etl.json"
set -a; . "$here/../.env"; set +a
PROJECT_HOME_PATH="$here" CSV_DIR_PATH="$(cd "$here/../csvs" && pwd)" HOP_ENVIRONMENT_FILE="$out" \
  python3 "$here/scripts/render_hop_environment.py"
echo "Gerado: $out"
