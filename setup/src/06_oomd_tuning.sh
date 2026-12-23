#!/usr/bin/env bash
# Retired compatibility entrypoint. The Bash installer is no longer executable.
cat >&2 <<'EOF'
ERRO: o instalador Bash da fase 06 foi aposentado; nenhuma ação foi executada.
Consulte o estado com: python3 src/06_oomd_tuning.py --status
Para instalar, use: python3 src/06_oomd_tuning.py --install
EOF
exit 2
