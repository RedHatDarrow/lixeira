#!/usr/bin/env bash
set -Eeuo pipefail

wait_seconds="${1:-30}"
if ! [[ "$wait_seconds" =~ ^[0-9]+$ ]] || (( wait_seconds < 5 || wait_seconds > 120 )); then
  printf 'Uso: %s [segundos: 5-120]\n' "$0" >&2
  exit 2
fi

if ! command -v pgrep >/dev/null 2>&1; then
  echo 'ERRO: pgrep não encontrado.' >&2
  exit 1
fi

before="$(pgrep -x rofi 2>/dev/null || true)"
if [[ -n "$before" ]]; then
  echo 'Rofi já está aberto. Feche-o com o atalho atual e execute este diagnóstico novamente.' >&2
  exit 1
fi

echo "Aguardando um novo processo Rofi por até ${wait_seconds}s."
echo 'Agora pressione SUPER+S ou SUPER+SHIFT+S.'

pid=''
for (( elapsed=0; elapsed<wait_seconds*10; elapsed++ )); do
  current="$(pgrep -x rofi 2>/dev/null || true)"
  if [[ -n "$current" ]]; then
    while IFS= read -r candidate; do
      [[ -n "$candidate" ]] || continue
      if ! grep -qxF "$candidate" <<< "$before"; then
        pid="$candidate"
        break
      fi
    done <<< "$current"
  fi
  [[ -n "$pid" ]] && break
  sleep 0.1
done

if [[ -z "$pid" ]]; then
  echo "ERRO: nenhum novo processo Rofi foi detectado em ${wait_seconds}s." >&2
  exit 1
fi

if [[ ! -r "/proc/$pid/cgroup" ]]; then
  echo "ERRO: processo Rofi $pid terminou antes da leitura do cgroup." >&2
  exit 1
fi

cgroup="$(awk -F: '$1 == "0" { print $3; exit }' "/proc/$pid/cgroup")"
unit="${cgroup##*/}"

printf '\n===== PROCESSO ROFI =====\n'
printf 'PID: %s\n' "$pid"
ps -p "$pid" -o pid=,ppid=,comm=,args= || true
printf '\n===== CGROUP =====\n'
printf '%s\n' "$cgroup"

case "$unit" in
  *.service|*.scope)
    printf '\n===== UNIDADE SYSTEMD DETECTADA =====\n'
    printf 'Unit: %s\n' "$unit"
    systemctl --user --no-pager show "$unit" \
      -p Id \
      -p LoadState \
      -p ActiveState \
      -p Slice \
      -p ControlGroup \
      -p ManagedOOMPreference \
      -p CPUWeight \
      -p IOWeight
    ;;
  *)
    printf '\nAVISO: o último componente do cgroup não é uma unidade .service/.scope: %s\n' "$unit"
    echo 'O Rofi pode não ter sido iniciado pelo runapp.'
    exit 1
    ;;
esac

printf '\nDiagnóstico somente de leitura concluído. Nenhuma configuração foi alterada.\n'
