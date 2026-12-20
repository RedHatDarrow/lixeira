#!/usr/bin/env bash
# Legacy compatibility stub.
# This file intentionally does not discover or execute setup steps.
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"

printf '%s\n' 'setup.sh is deprecated and no longer executes setup steps.'
printf 'To run the Hyprland setup manually, use:\n  python3 "%s/setup.py" --install\n' "$SCRIPT_DIR"
exit 0
