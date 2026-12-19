#!/usr/bin/env bash
# 02_session_memory_low.sh
# setup-runner: manual
# Experimental MemoryLow hierarchy for the 4 GiB test.
#
# Targets:
#   system user.slice / user-UID.slice / user@UID.service : 4G
#   user session.slice                               : 1G
#   user session-graphical.slice                     : 1G
#
# Existing 20-*.conf files (including the previous 768M setting) are preserved.
# This script installs later 30-*.conf overrides and can remove only its own
# exact files with --rollback. No application is moved and no OOMD policy is
# changed.
#
# Modes: --dry-run (default), --install, --status, --rollback.

set -Eeuo pipefail
umask 077
: "${HOME:?HOME is required}"

readonly SCRIPT_NAME='02_session_memory_low.sh'
readonly UID_NUM="$(id -u)"
readonly USER_SLICE="user-${UID_NUM}.slice"
readonly USER_SERVICE="user@${UID_NUM}.service"
readonly SYSTEM_NAME='30-desktop-memory-low-4g-test.conf'
readonly USER_NAME='30-desktop-memory-low-4g-test.conf'
readonly STATE_DIR="$HOME/.local/state/hypr-setup"
readonly LOG_FILE="$STATE_DIR/02_session_memory_low_4g_test.log"
readonly LOCK_FILE="$STATE_DIR/02_session_memory_low_4g_test.lock"

readonly SYSTEM_USER_CONTENT=$'[Slice]\n# Experimental 4 GiB best-effort protection budget for this user tree.\nMemoryLow=4G\n'
readonly SYSTEM_UID_CONTENT=$'[Slice]\n# Propagate the 4 GiB user-tree budget to this UID slice.\nMemoryLow=4G\n'
readonly SYSTEM_MANAGER_CONTENT=$'[Service]\n# Propagate the 4 GiB budget into this user systemd manager.\nMemoryLow=4G\n'
readonly SESSION_CONTENT=$'[Slice]\n# Experimental protection target for the complete graphical session subtree.\nMemoryLow=1G\n'
readonly SESSION_GRAPHICAL_CONTENT=$'[Slice]\n# Experimental protection target for the graphical shell subtree.\nMemoryLow=1G\n'
readonly FOUR_GIB=4294967296
readonly ONE_GIB=1073741824

MODE=${1:---dry-run}
[[ $# -le 1 ]] || { printf 'Usage: %s [--dry-run|--install|--status|--rollback]\n' "$SCRIPT_NAME" >&2; exit 2; }
case "$MODE" in --dry-run|--install|--status|--rollback) ;; *) printf 'Unknown mode: %s\n' "$MODE" >&2; exit 2 ;; esac

[[ -n "${HOME:-}" && -d "$HOME" ]] || { printf 'HOME is unavailable.\n' >&2; exit 1; }
(( EUID != 0 )) || { printf 'Run as the regular user, not root.\n' >&2; exit 1; }

mkdir -p -- "$STATE_DIR"
chmod 700 -- "$STATE_DIR"
exec > >(tee -a "$LOG_FILE") 2>&1
log() { printf '[%s] %s\n' "$(date '+%F %T')" "$*"; }
die() { log "ERROR: $*" >&2; exit 1; }

export SYSTEMD_PAGER=cat SYSTEMD_COLORS=0 LC_ALL=C
exec 9>"$LOCK_FILE"
flock -n 9 || die 'Another instance is already running.'

for cmd in systemctl stat cmp install mktemp mv chmod mkdir tee date flock awk cat ln; do
    command -v "$cmd" >/dev/null 2>&1 || die "Required command not found: $cmd"
done
[[ -x /usr/bin/rm ]] || die 'Required command not found: /usr/bin/rm'
[[ "$(stat -fc '%T' /sys/fs/cgroup)" == cgroup2fs ]] || die 'Unified cgroup v2 is not active.'
systemctl --user --no-pager show-environment >/dev/null 2>&1 || die 'The systemd user manager is unavailable.'

readonly -a SYSTEM_PATHS=(
  "/etc/systemd/system/user.slice.d/$SYSTEM_NAME"
  "/etc/systemd/system/$USER_SLICE.d/$SYSTEM_NAME"
  "/etc/systemd/system/$USER_SERVICE.d/$SYSTEM_NAME"
)
readonly -a SYSTEM_CONTENTS=("$SYSTEM_USER_CONTENT" "$SYSTEM_UID_CONTENT" "$SYSTEM_MANAGER_CONTENT")
readonly -a SYSTEM_SECTIONS=(Slice Slice Service)
readonly -a USER_PATHS=(
  "$HOME/.config/systemd/user/session.slice.d/$USER_NAME"
  "$HOME/.config/systemd/user/session-graphical.slice.d/$USER_NAME"
)
readonly -a USER_CONTENTS=("$SESSION_CONTENT" "$SESSION_GRAPHICAL_CONTENT")

state_of() {
  local path="$1" expected="$2"
  if [[ -L "$path" ]]; then printf 'symlink'
  elif [[ -f "$path" ]]; then
    if cmp -s -- "$path" <(printf '%s' "$expected"); then printf 'exact'; else printf 'different'; fi
  elif [[ -e "$path" ]]; then printf 'other'
  else printf 'missing'; fi
}

get_prop() {
  local manager="$1" unit="$2" property="$3"
  if [[ "$manager" == system ]]; then
    systemctl --no-pager show "$unit" -p "$property" --value
  else
    systemctl --user --no-pager show "$unit" -p "$property" --value
  fi
}

show_values() {
  local unit val
  log 'Configured unit properties (bytes):'
  for unit in user.slice "$USER_SLICE" "$USER_SERVICE"; do
    val="$(get_prop system "$unit" MemoryLow 2>/dev/null || true)"
    printf '  system %-28s MemoryLow=%s\n' "$unit" "${val:-unavailable}"
  done
  for unit in session.slice session-graphical.slice; do
    val="$(get_prop user "$unit" MemoryLow 2>/dev/null || true)"
    printf '  user   %-28s MemoryLow=%s\n' "$unit" "${val:-unavailable}"
  done
}

install_user_file() {
  local path="$1" content="$2" state dir tmp
  state="$(state_of "$path" "$content")"
  [[ "$state" == exact ]] && { log "Already configured: $path"; return 0; }
  [[ "$state" == missing ]] || die "Refusing to overwrite unexpected path ($state): $path"
  dir="$(dirname -- "$path")"
  [[ ! -L "$dir" ]] || die "Refusing symlinked directory: $dir"
  install -d -m 0755 "$dir"
  tmp="$(mktemp "$dir/.${USER_NAME}.XXXXXX")"
  printf '%s' "$content" > "$tmp"
  chmod 0644 "$tmp"
  if ! ln -- "$tmp" "$path" 2>/dev/null; then
    /usr/bin/rm -f -- "$tmp"
    [[ "$(state_of "$path" "$content")" == exact ]] || die "Could not safely create $path"
  else
    /usr/bin/rm -f -- "$tmp"
    log "Installed: $path"
  fi
}

remove_user_file() {
  local path="$1" content="$2" state
  state="$(state_of "$path" "$content")"
  [[ "$state" == missing ]] && return 0
  [[ "$state" == exact ]] || die "Rollback refused; file was changed: $path"
  /usr/bin/rm -f -- "$path"
  log "Removed: $path"
}

install_system_files() {
  local need_root=0 path
  for path in "${SYSTEM_PATHS[@]}"; do [[ -e "$path" ]] || need_root=1; done
  if (( need_root == 0 )); then log 'System ancestor drop-ins already match; no Polkit authorization needed.'; return 0; fi
  command -v pkexec >/dev/null 2>&1 || die 'pkexec is required to install the system-manager ancestor drop-ins.'
  pkexec /usr/bin/bash -s -- "${SYSTEM_PATHS[@]}" <<'ROOT_SCRIPT'
set -Eeuo pipefail
export SYSTEMD_PAGER=cat SYSTEMD_COLORS=0 LC_ALL=C
paths=("$@")
contents=(
  $'[Slice]\n# Experimental 4 GiB best-effort protection budget for this user tree.\nMemoryLow=4G\n'
  $'[Slice]\n# Propagate the 4 GiB user-tree budget to this UID slice.\nMemoryLow=4G\n'
  $'[Service]\n# Propagate the 4 GiB budget into this user systemd manager.\nMemoryLow=4G\n'
)
# Preflight every destination before writing any of them.
for i in "${!paths[@]}"; do
  p="${paths[$i]}"
  [[ ! -L "$p" ]] || { printf 'Refusing symlink: %s\n' "$p" >&2; exit 1; }
  if [[ -e "$p" ]]; then
    [[ -f "$p" ]] && cmp -s -- "$p" <(printf '%s' "${contents[$i]}") || {
      printf 'Refusing to overwrite a different file: %s\n' "$p" >&2; exit 1;
    }
  fi
done
changed=0
for i in "${!paths[@]}"; do
  p="${paths[$i]}"; content="${contents[$i]}"
  [[ -e "$p" ]] && continue
  d="$(dirname -- "$p")"
  install -d -m 0755 "$d"
  tmp="$(mktemp "$d/.30-desktop-memory-low.XXXXXX")"
  printf '%s' "$content" > "$tmp"
  chmod 0644 "$tmp"
  if ! mv -n -- "$tmp" "$p"; then rm -f -- "$tmp"; exit 1; fi
  if [[ -e "$tmp" ]]; then
    rm -f -- "$tmp"
    [[ -f "$p" ]] && cmp -s -- "$p" <(printf '%s' "$content") || exit 1
  else
    changed=1
  fi
  printf 'Installed: %s\n' "$p"
done
if (( changed )); then systemctl --no-pager daemon-reload; fi
ROOT_SCRIPT
}

remove_system_files() {
  local any=0 path
  for path in "${SYSTEM_PATHS[@]}"; do [[ -e "$path" ]] && any=1; done
  if (( any == 0 )); then log 'No system ancestor test drop-ins to remove.'; return 0; fi
  command -v pkexec >/dev/null 2>&1 || die 'pkexec is required to roll back the system-manager ancestor drop-ins.'
  pkexec /usr/bin/bash -s -- "${SYSTEM_PATHS[@]}" <<'ROOT_SCRIPT'
set -Eeuo pipefail
export SYSTEMD_PAGER=cat SYSTEMD_COLORS=0 LC_ALL=C
paths=("$@")
contents=(
  $'[Slice]\n# Experimental 4 GiB best-effort protection budget for this user tree.\nMemoryLow=4G\n'
  $'[Slice]\n# Propagate the 4 GiB user-tree budget to this UID slice.\nMemoryLow=4G\n'
  $'[Service]\n# Propagate the 4 GiB budget into this user systemd manager.\nMemoryLow=4G\n'
)
for i in "${!paths[@]}"; do
  p="${paths[$i]}"
  [[ ! -e "$p" ]] && continue
  [[ -f "$p" && ! -L "$p" ]] && cmp -s -- "$p" <(printf '%s' "${contents[$i]}") || {
    printf 'Rollback refused; preserving changed file: %s\n' "$p" >&2; exit 1;
  }
done
changed=0
for p in "${paths[@]}"; do
  if [[ -f "$p" ]]; then rm -f -- "$p"; printf 'Removed: %s\n' "$p"; changed=1; fi
done
if (( changed )); then systemctl --no-pager daemon-reload; fi
ROOT_SCRIPT
}

verify_values() {
  local unit value
  for unit in user.slice "$USER_SLICE" "$USER_SERVICE"; do
    value="$(get_prop system "$unit" MemoryLow)" || return 1
    printf 'system %-28s MemoryLow=%s\n' "$unit" "$value"
    [[ "$value" == "$FOUR_GIB" ]] || return 1
  done
  for unit in session.slice session-graphical.slice; do
    value="$(get_prop user "$unit" MemoryLow)" || return 1
    printf 'user   %-28s MemoryLow=%s\n' "$unit" "$value"
    [[ "$value" == "$ONE_GIB" ]] || return 1
  done
  return 0
}

log "Starting $SCRIPT_NAME (mode=$MODE, uid=$UID_NUM)"
log 'Targets: user.slice ancestry=4 GiB; session.slice=1 GiB; session-graphical.slice=1 GiB.'

case "$MODE" in
  --status)
    for i in "${!SYSTEM_PATHS[@]}"; do printf '%-100s %s\n' "${SYSTEM_PATHS[$i]}" "$(state_of "${SYSTEM_PATHS[$i]}" "${SYSTEM_CONTENTS[$i]}")"; done
    for i in "${!USER_PATHS[@]}"; do printf '%-100s %s\n' "${USER_PATHS[$i]}" "$(state_of "${USER_PATHS[$i]}" "${USER_CONTENTS[$i]}")"; done
    show_values
    exit 0
    ;;
  --rollback)
    for i in "${!USER_PATHS[@]}"; do remove_user_file "${USER_PATHS[$i]}" "${USER_CONTENTS[$i]}"; done
    remove_system_files
    systemctl --user --no-pager daemon-reload
    log 'Rollback complete; previous 20-*.conf settings are now effective again.'
    exit 0
    ;;
  --dry-run|--install) ;;
esac

# Refuse all unknown or modified destinations before changing anything.
for i in "${!SYSTEM_PATHS[@]}"; do
  state="$(state_of "${SYSTEM_PATHS[$i]}" "${SYSTEM_CONTENTS[$i]}")"
  [[ "$state" == missing || "$state" == exact ]] || die "System drop-in conflict ($state): ${SYSTEM_PATHS[$i]}"
done
for i in "${!USER_PATHS[@]}"; do
  state="$(state_of "${USER_PATHS[$i]}" "${USER_CONTENTS[$i]}")"
  [[ "$state" == missing || "$state" == exact ]] || die "User drop-in conflict ($state): ${USER_PATHS[$i]}"
done

if [[ "$MODE" == --dry-run ]]; then
  log 'DRY-RUN: no settings changed.'
  for i in "${!SYSTEM_PATHS[@]}"; do printf '\n%s\n%s' "${SYSTEM_PATHS[$i]}" "${SYSTEM_CONTENTS[$i]}"; done
  for i in "${!USER_PATHS[@]}"; do printf '\n%s\n%s' "${USER_PATHS[$i]}" "${USER_CONTENTS[$i]}"; done
  show_values
  log 'Install only after reviewing this output: bash 02_session_memory_low.sh --install'
  exit 0
fi

# Install user-manager drop-ins first, then system-manager ancestors.
for i in "${!USER_PATHS[@]}"; do install_user_file "${USER_PATHS[$i]}" "${USER_CONTENTS[$i]}"; done
install_system_files || die 'System ancestor drop-ins could not be installed.'
systemctl --user --no-pager daemon-reload || die 'User manager daemon-reload failed.'
verify_values || die 'MemoryLow verification failed; inspect --status before proceeding.'

# Show the live cgroup values as an additional check; paths come from systemd.
for spec in "system:user.slice" "system:$USER_SLICE" "system:$USER_SERVICE" "user:session.slice" "user:session-graphical.slice"; do
  manager="${spec%%:*}"; unit="${spec#*:}"
  cg="$(get_prop "$manager" "$unit" ControlGroup 2>/dev/null || true)"
  [[ "$cg" == /* ]] || die "Cannot resolve ControlGroup for $unit"
  value_path="/sys/fs/cgroup${cg%/}/memory.low"
  [[ -r "$value_path" ]] || die "Cannot read $value_path"
  value="$(cat "$value_path")"
  printf '%-36s memory.low=%s bytes\n' "$unit" "$value"
done

log 'SUCCESS: 4 GiB user.slice ancestor budget and 1 GiB session/session-graphical targets are configured.'
log 'Note: session-graphical.slice is nested inside session.slice; these two 1 GiB values are not additive.'
log 'No application placement, OOMD policy, swap policy, CPU weight or IO weight was changed.'
