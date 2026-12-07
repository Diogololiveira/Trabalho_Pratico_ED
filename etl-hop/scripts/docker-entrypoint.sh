#!/bin/bash
set -euo pipefail
python3 /files/etl-hop/scripts/render_hop_environment.py
export HOP_ENVIRONMENT_NAME=etl
export HOP_ENVIRONMENT_CONFIG_FILE_NAME_PATHS=/tmp/hop-environment.json

exec /bin/bash /opt/hop/run.sh
