#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
cd "${ROOT_DIR}/setup"
exec python3 tools/info/011_inspecionar_metadados_fase08_readonly.py
