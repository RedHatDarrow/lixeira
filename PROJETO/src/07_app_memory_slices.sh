#!/usr/bin/env bash
# 07_app_memory_slices.sh
# setup-runner: manual
# Configure the app subtree for the experimental 4 GiB user.slice budget.
#
# Hierarchy:
#   app.slice                 MemoryLow=2G (backs its two 1G child targets)
#   app-graphical.slice       MemoryLow=1G
#   app-interactive.slice     MemoryLow=1G, CPUWeight=300, IOWeight=300
#
# Phase 08 (08_app_policy.py + ../data/app-policy.toml) assigns applications.
# Kando is deliberately classified as graphical by the current catalogue.
# This script does not move applications, alter OOMD, or change system units.
#
# Modes: --dry-run (default), --install, --status, --rollback.

set -Eeuo pipefail
umask 077

[[ -n "${HOME:-}" && -d "$HOME" ]] || { printf 'HOME is unavailable.\n' >&2; exit 1; }
(( EUID != 0 )) || { printf 'Run this script as the regular user, not root.\n' >&2; exit 1; }

readonly SCRIPT_NAME='07_app_memory_slices.sh'
readonly UID_NUM="$(id -u)"
readonly USER_SYSTEMD_DIR="$HOME/.config/systemd/user"
readonly STATE_DIR="$HOME/.local/state/hypr-setup"
readonly MANIFEST="$STATE_DIR/07_app_memory_slices_4g.manifest"
readonly LOG_FILE="$STATE_DIR/07_app_memory_slices_4g.log"
readonly LOCK_FILE="$STATE_DIR/07_app_memory_slices_4g.lock"
readonly DROPIN_NAME='30-desktop-memory-low-4g-test.conf'
readonly APP_FILE="$USER_SYSTEMD_DIR/app.slice.d/$DROPIN_NAME"
readonly GRAPHICAL_FILE="$USER_SYSTEMD_DIR/app-graphical.slice.d/$DROPIN_NAME"
readonly INTERACTIVE_FILE="$USER_SYSTEMD_DIR/app-interactive.slice.d/$DROPIN_NAME"

readonly APP_CONTENT=$'[Slice]\n# Parent budget for app-graphical.slice and app-interactive.slice (1 GiB each).\nMemoryLow=2G\n'
readonly GRAPHICAL_CONTENT=$'[Slice]\n# Experimental best-effort protection target for ordinary graphical apps.\nMemoryLow=1G\n'
readonly INTERACTIVE_CONTENT=$'[Slice]\n# Experimental best-effort protection target for interactive apps.\nMemoryLow=1G\n# Relative CPU priority against app.slice siblings (systemd default is 100).\nCPUWeight=300\n# Proportional I/O weight; enforcement depends on BFQ or enabled IOCost.\nIOWeight=300\n'
readonly APP_BYTES=2147483648
readonly CHILD_BYTES=1073741824
readonly CPU_WEIGHT=300
readonly IO_WEIGHT=300
readonly MANIFEST_FORMAT=2

MODE=${1:---dry-run}
[[ $# -le 1 ]] || { printf 'Usage: %s [--dry-run|--install|--status|--rollback]\n' "$SCRIPT_NAME" >&2; exit 2; }
case "$MODE" in --dry-run|--install|--status|--rollback) ;; *) printf 'Unknown mode: %s\n' "$MODE" >&2; exit 2 ;; esac

mkdir -p -- "$STATE_DIR"
chmod 700 -- "$STATE_DIR"
exec > >(tee -a "$LOG_FILE") 2>&1
log() { printf '[%s] %s\n' "$(date '+%F %T')" "$*"; }
die() { log "ERROR: $*" >&2; exit 1; }

export SYSTEMD_PAGER=cat SYSTEMD_COLORS=0 LC_ALL=C
exec 9>"$LOCK_FILE"
flock -n 9 || die 'Another instance of this script is already running.'

for cmd in systemctl oomctl awk cmp date dirname flock mktemp mv mkdir chmod sha256sum tee stat head id grep cat rmdir tr ln; do
  command -v "$cmd" >/dev/null 2>&1 || die "Required command not found: $cmd"
done
[[ -x /usr/bin/rm ]] || die 'Required command not found: /usr/bin/rm'
[[ "$(stat -fc '%T' /sys/fs/cgroup 2>/dev/null || true)" == cgroup2fs ]] || die 'Unified cgroup v2 is not active.'
version_line="$(systemctl --no-pager --version | head -n 1)"
version_num="$(awk '{print $2}' <<< "$version_line")"
[[ "$version_num" =~ ^[0-9]+$ ]] && (( version_num >= 240 )) || die "systemd >= 240 is required; found: $version_line"
systemctl --user --no-pager show-environment >/dev/null 2>&1 || die 'The systemd user manager is unavailable.'

readonly -a FILES=("$APP_FILE" "$GRAPHICAL_FILE" "$INTERACTIVE_FILE")
readonly -a CONTENTS=("$APP_CONTENT" "$GRAPHICAL_CONTENT" "$INTERACTIVE_CONTENT")
readonly -a FILE_LABELS=('app.slice parent' 'app-graphical.slice' 'app-interactive.slice')
sha_content() { printf '%s' "$1" | sha256sum | awk '{print $1}'; }
readonly APP_SHA="$(sha_content "$APP_CONTENT")"
readonly GRAPHICAL_SHA="$(sha_content "$GRAPHICAL_CONTENT")"
readonly INTERACTIVE_SHA="$(sha_content "$INTERACTIVE_CONTENT")"

file_state() {
  local path="$1" expected="$2"
  if [[ -L "$path" ]]; then printf 'symlink'
  elif [[ -f "$path" ]]; then
    if cmp -s -- "$path" <(printf '%s' "$expected"); then printf 'exact'; else printf 'different'; fi
  elif [[ -e "$path" ]]; then printf 'other'
  else printf 'missing'; fi
}

get_property() {
  local manager="$1" unit="$2" property="$3" output
  # Put systemctl options before --, then pass the unit name literally.
  # The delimiter is essential for the user-manager root unit "-.slice";
  # without it systemctl parses the leading dash as an option.
  if [[ "$manager" == system ]]; then
    output="$(systemctl --no-pager show -p "$property" -- "$unit")" || return 1
  else
    output="$(systemctl --user --no-pager show -p "$property" -- "$unit")" || return 1
  fi
  awk -F= -v key="$property"     '$1 == key { print substr($0, index($0, "=") + 1); found=1; exit }
     END { if (!found) exit 1 }' <<< "$output"
}

get_user_root_cgroup() {
  local value
  value="$(get_property user '-.slice' ControlGroup)" || return 1
  [[ "$value" == /* ]] || return 1
  printf '%s' "${value%/}"
}

check_controllers() {
  local root dir available enabled controller
  root="$(get_user_root_cgroup)" || { log 'Cannot resolve user-manager root cgroup (systemctl could not read ControlGroup for -.slice).'; return 1; }
  dir="/sys/fs/cgroup$root"
  [[ -r "$dir/cgroup.controllers" && -r "$dir/cgroup.subtree_control" ]] || return 1
  available="$(cat "$dir/cgroup.controllers")"
  enabled="$(cat "$dir/cgroup.subtree_control")"
  log "User-manager controllers: available=[$available] enabled=[$enabled]"

  # Check availability here, not pre-enabled state. systemd enables a
  # controller automatically along the required ancestry when a unit is
  # configured with a resource-control property such as IOWeight=.
  for controller in cpu io memory; do
    grep -qw "$controller" <<< "$available" || {
      log "Required controller '$controller' is not available to the user manager."; return 1;
    }
  done

  for controller in cpu io memory; do
    if grep -qw "$controller" <<< "$enabled"; then
      log "Controller '$controller' is already enabled in the user-manager subtree."
    else
      log "Controller '$controller' is available but not yet enabled; systemd should enable it when the corresponding unit resource settings are applied."
    fi
  done
  return 0
}

check_memory_ancestors() {
  local unit value
  log 'Checking 4 GiB system-manager ancestor budget and 1 GiB session branch.'
  for unit in user.slice "user-${UID_NUM}.slice" "user@${UID_NUM}.service"; do
    value="$(get_property system "$unit" MemoryLow)" || return 1
    log "system $unit MemoryLow=$value bytes"
    [[ "$value" == 4294967296 ]] || {
      log "Expected 4 GiB (4294967296 bytes) on $unit; run 02_session_memory_low.sh --install first."; return 1;
    }
  done
  for unit in session.slice session-graphical.slice; do
    value="$(get_property user "$unit" MemoryLow)" || return 1
    log "user $unit MemoryLow=$value bytes"
    [[ "$value" == "$CHILD_BYTES" ]] || {
      log "Expected 1 GiB (1073741824 bytes) on $unit; run 02_session_memory_low.sh --install first."; return 1;
    }
  done
}

check_oomd_phase06() {
  local swap pressure limit duration root expected dump section path line count=0 swap_count=0 bad=0
  log 'Checking phase 06 OOMD state (must remain unchanged).'
  swap="$(get_property user app.slice ManagedOOMSwap)" || return 1
  pressure="$(get_property user app.slice ManagedOOMMemoryPressure)" || return 1
  limit="$(get_property user app.slice ManagedOOMMemoryPressureLimit)" || return 1
  duration="$(get_property user app.slice ManagedOOMMemoryPressureDurationUSec)" || return 1
  log "app.slice OOMD: swap=$swap pressure=$pressure limit=$limit duration=$duration"
  [[ "$swap" == auto && "$pressure" == kill && "$limit" == 2576980377 ]] || return 1
  case "$duration" in 10s|10000000) ;; *) return 1 ;; esac
  root="$(get_user_root_cgroup)" || return 1
  expected="${root%/}/app.slice"
  dump="$(oomctl --no-pager dump)" || return 1
  section=''
  while IFS= read -r line; do
    case "$line" in
      *'Swap Monitored CGroups:'*) section=swap; continue ;;
      *'Memory Pressure Monitored CGroups:'*) section=memory; continue ;;
    esac
    [[ "$line" == *'Path:'* && -n "$section" ]] || continue
    path="${line#*Path: }"
    case "$path" in
      "$root"|"$root"/*)
        if [[ "$section" == memory ]]; then
          ((count += 1)); [[ "$path" == "$expected" ]] || bad=1
        else
          ((swap_count += 1)); bad=1
        fi
        ;;
    esac
  done <<< "$dump"
  log "OOMD topology: memory monitors=$count; swap monitors=$swap_count; expected only $expected"
  (( bad == 0 && count == 1 && swap_count == 0 ))
}

show_memory_chain() {
  local root p unit cg f mount_line
  root="$(get_user_root_cgroup)" || return 1
  log 'Configured cgroup memory.low values:'
  for unit in app.slice app-graphical.slice app-interactive.slice session.slice session-graphical.slice; do
    cg="$(get_property user "$unit" ControlGroup 2>/dev/null || true)"
    if [[ "$cg" == /* && -r "/sys/fs/cgroup${cg%/}/memory.low" ]]; then
      f="/sys/fs/cgroup${cg%/}/memory.low"
      printf '  %-30s %s bytes (%s)\n' "$unit" "$(cat "$f")" "$f"
    else
      printf '  %-30s [cgroup not created]\n' "$unit"
    fi
  done
  mount_line="$(awk '$3 == "cgroup2" {print; exit}' /proc/mounts)"
  if [[ "$mount_line" == *memory_recursiveprot* ]]; then
    log 'cgroup2 mount: memory_recursiveprot enabled.'
  else
    log 'cgroup2 mount: memory_recursiveprot not listed; explicit parent/child MemoryLow targets are configured.'
  fi
}

write_manifest() {
  local state="$1" app_action="$2" graphical_action="$3" interactive_action="$4" tmp
  tmp="$(mktemp "$STATE_DIR/.07-app-memory.XXXXXX")" || return 1
  {
    printf 'FORMAT=%s\nSTATE=%s\n' "$MANIFEST_FORMAT" "$state"
    printf 'APP_ACTION=%s\nGRAPHICAL_ACTION=%s\nINTERACTIVE_ACTION=%s\n' "$app_action" "$graphical_action" "$interactive_action"
    printf 'APP_SHA256=%s\nGRAPHICAL_SHA256=%s\nINTERACTIVE_SHA256=%s\n' "$APP_SHA" "$GRAPHICAL_SHA" "$INTERACTIVE_SHA"
  } > "$tmp" || { /usr/bin/rm -f -- "$tmp"; return 1; }
  chmod 600 "$tmp" && mv -f -- "$tmp" "$MANIFEST"
}

load_manifest() {
  [[ -f "$MANIFEST" && ! -L "$MANIFEST" ]] || return 1
  local key value
  local -A fields=()
  while IFS='=' read -r key value || [[ -n "${key:-}" ]]; do
    [[ -n "${key:-}" ]] || continue
    [[ -z "${fields[$key]+present}" ]] || return 1
    fields["$key"]="$value"
  done < "$MANIFEST"
  [[ "${fields[FORMAT]:-}" == "$MANIFEST_FORMAT" ]] || return 1
  [[ "${fields[STATE]:-}" == PREPARED || "${fields[STATE]:-}" == COMMITTED ]] || return 1
  [[ "${fields[APP_ACTION]:-}" == CREATE || "${fields[APP_ACTION]:-}" == KEEP ]] || return 1
  [[ "${fields[GRAPHICAL_ACTION]:-}" == CREATE || "${fields[GRAPHICAL_ACTION]:-}" == KEEP ]] || return 1
  [[ "${fields[INTERACTIVE_ACTION]:-}" == CREATE || "${fields[INTERACTIVE_ACTION]:-}" == KEEP ]] || return 1
  [[ "${fields[APP_SHA256]:-}" == "$APP_SHA" && "${fields[GRAPHICAL_SHA256]:-}" == "$GRAPHICAL_SHA" && "${fields[INTERACTIVE_SHA256]:-}" == "$INTERACTIVE_SHA" ]] || return 1
  printf '%s\n%s\n%s\n%s\n' "${fields[STATE]}" "${fields[APP_ACTION]}" "${fields[GRAPHICAL_ACTION]}" "${fields[INTERACTIVE_ACTION]}"
}

install_file() {
  local path="$1" content="$2" dir tmp current
  dir="$(dirname -- "$path")"
  [[ ! -L "$dir" ]] || { log "Refusing symlinked directory: $dir"; return 1; }
  mkdir -p -m 0755 -- "$dir"
  tmp="$(mktemp "$dir/.07-app-memory.XXXXXX")"
  printf '%s' "$content" > "$tmp"
  chmod 0644 "$tmp"
  if ! ln -- "$tmp" "$path" 2>/dev/null; then
    current="$(file_state "$path" "$content")"
    /usr/bin/rm -f -- "$tmp"
    [[ "$current" == exact ]] || { log "Could not safely create $path (state=$current)"; return 1; }
    return 2
  fi
  /usr/bin/rm -f -- "$tmp"
  [[ "$(file_state "$path" "$content")" == exact ]]
}

remove_created_file() {
  local path="$1" action="$2" content="$3" state
  [[ "$action" == CREATE ]] || return 0
  state="$(file_state "$path" "$content")"
  [[ "$state" == missing ]] && return 0
  [[ "$state" == exact ]] || { log "Rollback refused; preserving modified file: $path"; return 1; }
  /usr/bin/rm -f -- "$path"
  log "Removed script-created file: $path"
}

rollback() {
  local values state app_action graphical_action interactive_action failed=0
  values="$(load_manifest)" || die 'Manifest absent/invalid; refusing rollback.'
  mapfile -t fields <<< "$values"
  state="${fields[0]}"; app_action="${fields[1]}"; graphical_action="${fields[2]}"; interactive_action="${fields[3]}"
  log "Rolling back app memory slices (state=$state)."
  remove_created_file "$INTERACTIVE_FILE" "$interactive_action" "$INTERACTIVE_CONTENT" || failed=1
  remove_created_file "$GRAPHICAL_FILE" "$graphical_action" "$GRAPHICAL_CONTENT" || failed=1
  remove_created_file "$APP_FILE" "$app_action" "$APP_CONTENT" || failed=1
  (( failed == 0 )) || die 'Rollback incomplete; manifest retained.'
  systemctl --user --no-pager daemon-reload || die 'daemon-reload failed after file removal.'
  /usr/bin/rm -f -- "$MANIFEST"
  rmdir "$(dirname -- "$INTERACTIVE_FILE")" 2>/dev/null || true
  rmdir "$(dirname -- "$GRAPHICAL_FILE")" 2>/dev/null || true
  rmdir "$(dirname -- "$APP_FILE")" 2>/dev/null || true
  log 'Rollback complete. Existing application processes were not stopped or moved.'
}

verify_effective() {
  local value slice cpu io oom_swap oom_pressure root cg expected io_weight_file io_weight_value
  value="$(get_property user app.slice MemoryLow)" || return 1
  printf 'app.slice MemoryLow=%s bytes\n' "$value"
  [[ "$value" == "$APP_BYTES" ]] || return 1
  for unit in app-graphical.slice app-interactive.slice; do
    value="$(get_property user "$unit" MemoryLow)" || return 1
    slice="$(get_property user "$unit" Slice)" || return 1
    printf '%s MemoryLow=%s bytes Slice=%s\n' "$unit" "$value" "$slice"
    [[ "$value" == "$CHILD_BYTES" && "$slice" == app.slice ]] || return 1
  done
  cpu="$(get_property user app-interactive.slice CPUWeight)" || return 1
  io="$(get_property user app-interactive.slice IOWeight)" || return 1
  [[ "$cpu" == "$CPU_WEIGHT" && "$io" == "$IO_WEIGHT" ]] || return 1

  # Confirm that IOWeight was not only accepted as a unit property but also
  # reached the cgroup v2 io.weight interface after systemd enabled the
  # controller on the required ancestry.
  cg="$(get_property user app-interactive.slice ControlGroup)" || return 1
  [[ "$cg" == /* ]] || return 1
  io_weight_file="/sys/fs/cgroup${cg%/}/io.weight"
  [[ -r "$io_weight_file" ]] || {
    log "ERROR: IO controller was not activated for app-interactive.slice (missing $io_weight_file)."; return 1;
  }
  io_weight_value="$(awk '$1 == "default" { print $2; found=1; exit } END { if (!found) exit 1 }' "$io_weight_file")" || return 1
  printf 'app-interactive.slice io.weight default=%s
' "$io_weight_value"
  [[ "$io_weight_value" == "$IO_WEIGHT" ]] || {
    log "ERROR: expected cgroup io.weight default=$IO_WEIGHT, found $io_weight_value."; return 1;
  }

  oom_swap="$(get_property user app-interactive.slice ManagedOOMSwap)" || return 1
  oom_pressure="$(get_property user app-interactive.slice ManagedOOMMemoryPressure)" || return 1
  [[ "$oom_swap" == auto && "$oom_pressure" == auto ]] || return 1

  root="$(get_user_root_cgroup)" || return 1
  for spec in 'app.slice:2147483648' 'app-graphical.slice:1073741824' 'app-interactive.slice:1073741824'; do
    unit="${spec%%:*}"; expected="${spec#*:}"
    cg="$(get_property user "$unit" ControlGroup)" || return 1
    [[ "$cg" == /* && -r "/sys/fs/cgroup${cg%/}/memory.low" ]] || return 1
    value="$(cat "/sys/fs/cgroup${cg%/}/memory.low")"
    printf 'cgroup %-24s memory.low=%s bytes\n' "$unit" "$value"
    [[ "$value" == "$expected" ]] || return 1
  done
  check_oomd_phase06 || return 1
  return 0
}

show_effective() {
  local unit
  for unit in app.slice app-graphical.slice app-interactive.slice; do
    printf '\n--- %s ---\n' "$unit"
    systemctl --user --no-pager show "$unit" \
      -p LoadState -p ActiveState -p Slice -p ControlGroup \
      -p MemoryLow -p CPUWeight -p IOWeight \
      -p ManagedOOMSwap -p ManagedOOMMemoryPressure -p DropInPaths || return 1
  done
  printf '\n'
  show_memory_chain
}

preflight_files() {
  local state current
  for i in "${!FILES[@]}"; do
    state="$(file_state "${FILES[$i]}" "${CONTENTS[$i]}")"
    [[ "$state" == missing || "$state" == exact ]] || die "Refusing unexpected drop-in ($state): ${FILES[$i]}"
  done
  if [[ -e "$MANIFEST" ]]; then load_manifest >/dev/null || die 'Existing manifest is invalid or belongs to another version.'; fi

  # Permit the exact previous 512M phase-07 values as migration inputs;
  # do not silently adopt unrelated external settings.
  current="$(get_property user app.slice MemoryLow 2>/dev/null || printf '0')"
  [[ "$current" == 0 || "$current" == 536870912 || "$current" == "$APP_BYTES" ]] || die "External app.slice MemoryLow=$current; refusing to replace it."
  current="$(get_property user app-graphical.slice MemoryLow 2>/dev/null || printf '0')"
  [[ "$current" == 0 || "$current" == "$CHILD_BYTES" ]] || die "External app-graphical.slice MemoryLow=$current; refusing to replace it."
  current="$(get_property user app-interactive.slice MemoryLow 2>/dev/null || printf '0')"
  [[ "$current" == 0 || "$current" == 536870912 || "$current" == "$CHILD_BYTES" ]] || die "External app-interactive.slice MemoryLow=$current; refusing to replace it."
  # systemd can report an unset resource-weight property as the literal
  # "[not set]" for a unit without an explicit override. That is not an
  # external customization: it means the manager's default weight applies.
  # Treat that state like the default 100, while still refusing any explicit
  # non-default value that this script does not own.
  current="$(get_property user app-interactive.slice CPUWeight 2>/dev/null || true)"
  case "$current" in ''|'[not set]') current=100 ;; esac
  [[ "$current" == 100 || "$current" == "$CPU_WEIGHT" ]] || die "External app-interactive.slice CPUWeight=$current; refusing to replace it."
  current="$(get_property user app-interactive.slice IOWeight 2>/dev/null || true)"
  case "$current" in ''|'[not set]') current=100 ;; esac
  [[ "$current" == 100 || "$current" == "$IO_WEIGHT" ]] || die "External app-interactive.slice IOWeight=$current; refusing to replace it."
}

log "Starting $SCRIPT_NAME (mode=$MODE, uid=$UID_NUM)"
log 'Target subtree: app.slice=2 GiB; app-graphical.slice=1 GiB; app-interactive.slice=1 GiB.'
log 'This is best-effort MemoryLow, not a hard reservation or MemoryMax.'

case "$MODE" in
  --status)
    for i in "${!FILES[@]}"; do printf '%-100s %s\n' "${FILES[$i]}" "$(file_state "${FILES[$i]}" "${CONTENTS[$i]}")"; done
    if [[ -f "$MANIFEST" ]]; then load_manifest || die 'Manifest is invalid.'; cat "$MANIFEST"; else log 'Manifest absent.'; fi
    show_effective || log 'Some effective properties are not currently available.'
    exit 0
    ;;
  --rollback) rollback; exit 0 ;;
  --dry-run|--install) ;;
esac

check_controllers || die 'Could not verify required cpu/io/memory controllers; see the preceding diagnostic.'
check_memory_ancestors || die 'The 4 GiB ancestors and 1 GiB session branch must be installed first.'
check_oomd_phase06 || die 'Phase 06 OOMD is not in the expected installed state; do not continue.'
preflight_files

if [[ "$MODE" == --dry-run ]]; then
  log 'DRY-RUN: no systemd drop-in or unit was changed.'
  for i in "${!FILES[@]}"; do printf '\n%s\n%s' "${FILES[$i]}" "${CONTENTS[$i]}"; done
  log 'app.slice will retain the phase-06 OOMD monitor (60%/10s); no OOMD property is changed.'
  log 'No app is moved by this phase. Phase 08 applies the catalogue, including Kando -> app-graphical.slice.'
  show_memory_chain
  exit 0
fi

if [[ -e "$MANIFEST" ]]; then
  mapfile -t fields < <(load_manifest)
  [[ "${fields[0]}" == COMMITTED ]] || die 'A PREPARED transaction exists; inspect and roll back before retrying.'
  for i in "${!FILES[@]}"; do [[ "$(file_state "${FILES[$i]}" "${CONTENTS[$i]}")" == exact ]] || die "Managed file changed: ${FILES[$i]}"; done
  verify_effective || die 'Existing 4 GiB app slice configuration failed verification.'
  show_effective
  log 'SUCCESS: existing 4 GiB app subtree configuration verified.'
  exit 0
fi

app_action=CREATE; graphical_action=CREATE; interactive_action=CREATE
[[ "$(file_state "$APP_FILE" "$APP_CONTENT")" == exact ]] && app_action=KEEP
[[ "$(file_state "$GRAPHICAL_FILE" "$GRAPHICAL_CONTENT")" == exact ]] && graphical_action=KEEP
[[ "$(file_state "$INTERACTIVE_FILE" "$INTERACTIVE_CONTENT")" == exact ]] && interactive_action=KEEP
write_manifest PREPARED "$app_action" "$graphical_action" "$interactive_action" || die 'Could not create transaction manifest.'

failed=0
for i in "${!FILES[@]}"; do
  case "$i" in
    0) action="$app_action" ;;
    1) action="$graphical_action" ;;
    2) action="$interactive_action" ;;
  esac
  [[ "$action" == CREATE ]] || continue
  if install_file "${FILES[$i]}" "${CONTENTS[$i]}"; then :
  else
    status=$?
    if (( status == 2 )); then
      case "$i" in 0) app_action=KEEP ;; 1) graphical_action=KEEP ;; 2) interactive_action=KEEP ;; esac
      write_manifest PREPARED "$app_action" "$graphical_action" "$interactive_action" || true
    else failed=1; break
    fi
  fi
done
if (( failed )); then
  log 'A drop-in could not be installed; attempting rollback.'
  remove_created_file "$INTERACTIVE_FILE" "$interactive_action" "$INTERACTIVE_CONTENT" || true
  remove_created_file "$GRAPHICAL_FILE" "$graphical_action" "$GRAPHICAL_CONTENT" || true
  remove_created_file "$APP_FILE" "$app_action" "$APP_CONTENT" || true
  die 'Could not install the three app slice drop-ins.'
fi

systemctl --user --no-pager daemon-reload || die 'User-manager daemon-reload failed; inspect files and manifest.'
for unit in app.slice app-graphical.slice app-interactive.slice; do
  systemctl --user --no-pager start "$unit" || die "Could not start $unit; inspect files and manifest."
done

if ! verify_effective; then
  log 'Verification failed; attempting safe rollback.'
  remove_created_file "$INTERACTIVE_FILE" "$interactive_action" "$INTERACTIVE_CONTENT" || true
  remove_created_file "$GRAPHICAL_FILE" "$graphical_action" "$GRAPHICAL_CONTENT" || true
  remove_created_file "$APP_FILE" "$app_action" "$APP_CONTENT" || true
  systemctl --user --no-pager daemon-reload || true
  die 'The effective app slice configuration did not match the requested targets.'
fi

write_manifest COMMITTED "$app_action" "$graphical_action" "$interactive_action" || die 'Active configuration verified but could not commit manifest.'
show_effective
log 'SUCCESS: app.slice=2 GiB; app-graphical.slice=1 GiB; app-interactive.slice=1 GiB.'
log 'Kando will move to app-graphical.slice when phase 08 sync --install applies the updated catalogue and the Kando scope is recreated/restarted.'
log 'Phase-06 OOMD policy remains unchanged.'
