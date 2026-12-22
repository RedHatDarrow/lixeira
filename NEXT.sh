#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
cd "${ROOT_DIR}/setup"
python3 tools/maintenance/001_reparar_modo_diretorio_fase08.py
exec python3 tools/info/010_auditar_fase08_readonly.py
