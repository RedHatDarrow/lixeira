#!/usr/bin/env bash
# 15_io_weight_diagnostics.sh
# Read-only diagnostic for cgroup v2 IOWeight effectiveness.
# Does not change schedulers, cgroups, systemd units, or IOCost settings.

set -Eeuo pipefail
export LC_ALL=C SYSTEMD_PAGER=cat SYSTEMD_COLORS=0

readonly UID_NUM="$(id -u)"
readonly CGROUP_ROOT=/sys/fs/cgroup

section() { printf '\n===== %s =====\n' "$1"; }
show_file() {
  local path="$1"
  if [[ -r "$path" ]]; then
    printf '%s\n' "--- $path"
    sed -n '1,120p' "$path"
  else
    printf '%s: unavailable\n' "$path"
  fi
}

section 'HOST'
printf 'Date: '; date --iso-8601=seconds
printf 'Kernel: '; uname -r
printf 'UID: %s (%s)\n' "$UID_NUM" "$(id -un)"
printf 'systemd: '; systemctl --no-pager --version | head -n 1 || true

section 'FILESYSTEMS BACKING ROOT AND HOME'
for target in / /home "$HOME"; do
  [[ -e "$target" ]] || continue
  printf '\nMount containing %s:\n' "$target"
  findmnt --noheadings --target "$target" --output TARGET,SOURCE,FSTYPE,MAJ:MIN,OPTIONS || true
done

section 'BLOCK DEVICE TOPOLOGY'
if command -v lsblk >/dev/null 2>&1; then
  lsblk --paths --output NAME,KNAME,TYPE,MAJ:MIN,PKNAME,ROTA,MOUNTPOINTS 2>&1 || \
    lsblk --paths --output NAME,TYPE,MAJ:MIN,PKNAME,ROTA,MOUNTPOINT 2>&1 || true
else
  echo 'lsblk not installed.'
fi

section 'ACTIVE AND AVAILABLE I/O SCHEDULERS'
found_scheduler=0
for scheduler_file in /sys/block/*/queue/scheduler; do
  [[ -r "$scheduler_file" ]] || continue
  found_scheduler=1
  device="${scheduler_file#/sys/block/}"
  device="${device%/queue/scheduler}"
  printf '%-20s ' "$device"
  cat "$scheduler_file"
  if [[ -r "/sys/block/$device/queue/rotational" ]]; then
    printf '  rotational='; cat "/sys/block/$device/queue/rotational"
  fi
done
(( found_scheduler == 1 )) || echo 'No scheduler interfaces found under /sys/block/*/queue/scheduler.'

section 'BTRFS DEVICE MEMBERS (WHEN APPLICABLE)'
if command -v btrfs >/dev/null 2>&1; then
  for target in / "$HOME"; do
    fs_type="$(findmnt -rn -T "$target" -o FSTYPE 2>/dev/null || true)"
    if [[ "$fs_type" == btrfs ]]; then
      printf '\nBtrfs filesystem containing %s:\n' "$target"
      btrfs filesystem show --raw "$target" 2>&1 || true
    fi
  done
else
  echo 'btrfs-progs not installed; skipped.'
fi

section 'CGROUP V2 IO CONTROLLER'
if [[ "$(stat -fc '%T' "$CGROUP_ROOT" 2>/dev/null || true)" != cgroup2fs ]]; then
  echo 'The unified cgroup v2 hierarchy is not mounted at /sys/fs/cgroup.'
else
  show_file "$CGROUP_ROOT/cgroup.controllers"
  show_file "$CGROUP_ROOT/cgroup.subtree_control"
  user_root="$(systemctl --user --no-pager show -p ControlGroup -- '-.slice' 2>/dev/null | sed -n 's/^ControlGroup=//p' | head -n 1 || true)"
  if [[ "$user_root" == /* ]]; then
    printf '\nUser manager root: %s\n' "$user_root"
    show_file "$CGROUP_ROOT$user_root/cgroup.controllers"
    show_file "$CGROUP_ROOT$user_root/cgroup.subtree_control"
  else
    echo 'Could not resolve the user-manager root cgroup.'
  fi
fi

section 'IO COST CONTROLLER (IOCOST) INTERFACES'
for path in "$CGROUP_ROOT/io.cost.qos" "$CGROUP_ROOT/io.cost.model"; do
  show_file "$path"
done

section 'KERNEL CONFIGURATION'
config_files=()
[[ -r "/boot/config-$(uname -r)" ]] && config_files+=("/boot/config-$(uname -r)")
[[ -r "/usr/lib/modules/$(uname -r)/build/.config" ]] && config_files+=("/usr/lib/modules/$(uname -r)/build/.config")
if [[ -r /proc/config.gz ]] && command -v zgrep >/dev/null 2>&1; then
  echo '--- /proc/config.gz'
  zgrep -E '^(CONFIG_BLK_CGROUP_IOCOST|CONFIG_IOSCHED_BFQ|CONFIG_BFQ_GROUP_IOSCHED|CONFIG_MQ_IOSCHED_KYBER)=' /proc/config.gz || true
fi
if ((${#config_files[@]})); then
  for config in "${config_files[@]}"; do
    echo "--- $config"
    grep -E '^(CONFIG_BLK_CGROUP_IOCOST|CONFIG_IOSCHED_BFQ|CONFIG_BFQ_GROUP_IOSCHED|CONFIG_MQ_IOSCHED_KYBER)=' "$config" || true
  done
else
  echo 'Kernel config file not readable; scheduler and cgroup interfaces above are the runtime evidence.'
fi

section 'SYSTEMD USER UNIT PROPERTIES AND LIVE CGROUP IO FILES'
for unit in session.slice session-graphical.slice app.slice app-graphical.slice app-interactive.slice; do
  echo "\n--- $unit ---"
  props="$(systemctl --user --no-pager show -p ControlGroup -p IOWeight -p IOAccounting -- "$unit" 2>&1 || true)"
  printf '%s\n' "$props"
  cg="$(sed -n 's/^ControlGroup=//p' <<< "$props" | head -n 1)"
  if [[ "$cg" == /* && -d "$CGROUP_ROOT$cg" ]]; then
    show_file "$CGROUP_ROOT$cg/io.weight"
    show_file "$CGROUP_ROOT$cg/io.bfq.weight"
    show_file "$CGROUP_ROOT$cg/io.stat"
  else
    echo 'Cgroup directory not currently present.'
  fi
done

section 'READ-ONLY DIAGNOSTIC NOTES'
cat <<'NOTES'
Interpretation:
- IOWeight is a systemd setting that writes the cgroup-v2 io.weight value.
- Proportional weight enforcement needs a supported policy on the backing device:
  BFQ with hierarchical cgroup support, or the kernel IOCost controller enabled
  for that device. The mere presence of io.weight / IOWeight does not prove that
  proportional scheduling is active.
- IOCost can operate independently of the selected I/O scheduler. Therefore,
  an active 'kyber' scheduler does not by itself rule out IOWeight effectiveness.
- For IOCost, check the relevant backing-device MAJ:MIN entry in io.cost.qos and
  whether it has enable=1. For BFQ, check that [bfq] is active on the backing
  device and that the cgroup exposes io.bfq.weight.
- This script is strictly read-only. It does not enable IOCost or change schedulers.
NOTES
