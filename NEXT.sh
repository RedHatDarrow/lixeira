#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
if [[ ! -L "$ROOT/PROJETO" || ! -d "$ROOT/setup" || -L "$ROOT/setup" ]]; then
    printf '%s\n' "ERRO: estrutura raiz PROJETO/setup inválida." >&2
    exit 1
fi

command -v realpath >/dev/null 2>&1 || {
    printf '%s\n' "ERRO: realpath não está disponível." >&2
    exit 1
}
PROJECT_REAL="$(realpath -e -- "$ROOT/PROJETO")"
SETUP_REAL="$(realpath -e -- "$ROOT/setup")"
if [[ "$PROJECT_REAL" != "$SETUP_REAL" ]]; then
    printf '%s\n' "ERRO: PROJETO não aponta para setup/." >&2
    exit 1
fi

if [[ "$EUID" -eq 0 ]]; then
    printf '%s\n' "ERRO: execute como usuário normal da sessão, sem sudo." >&2
    exit 1
fi

command -v python3 >/dev/null 2>&1 || {
    printf '%s\n' "ERRO: python3 não está disponível." >&2
    exit 1
}

APP_POLICY="$PROJECT_REAL/src/08_app_policy.py"
AUDITOR="$PROJECT_REAL/tools/info/012_auditar_scopes_transitorios_readonly.py"
for target in "$APP_POLICY" "$AUDITOR"; do
    if [[ ! -f "$target" || -L "$target" ]]; then
        printf '%s\n' "ERRO: ferramenta necessária ausente ou insegura." >&2
        exit 1
    fi
done

# Fail closed: install is never attempted unless the complete dry-run succeeds.
python3 "$APP_POLICY" sync --dry-run
python3 "$APP_POLICY" sync --install

# Post-install audit: writes only the sanitized report 013 under log/info/.
exec python3 "$AUDITOR"
