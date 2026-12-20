#!/usr/bin/env bash
set -Eeuo pipefail

DROPIN_DIR="$HOME/.config/systemd/user/session.slice.d"
DROPIN="$DROPIN_DIR/10-desktop-responsiveness.conf"

echo "Configuring session.slice protection..."

# Ensure the user systemd manager is accessible.
systemctl --user --no-pager show session.slice >/dev/null

mkdir -p "$DROPIN_DIR"

# Never overwrite an existing configuration unexpectedly.
if [[ -e "$DROPIN" ]]; then
  if ! grep -Fxq 'MemorySwapMax=0' "$DROPIN" ||
    ! grep -Fxq 'CPUWeight=500' "$DROPIN"; then
    echo "ERROR: Existing configuration differs from expected."
    echo "Review: $DROPIN"
    exit 1
  fi

  echo "Configuration already exists."
else
  tmp=$(mktemp "$DROPIN_DIR/.session-slice.XXXXXX")

  cat >"$tmp" <<'EOF'
[Slice]
# Keep the desktop session out of swap.
MemorySwapMax=0

# Prioritize desktop responsiveness under CPU contention.
CPUWeight=500
EOF

  chmod 0644 "$tmp"
  mv "$tmp" "$DROPIN"

  echo "Configuration created."
fi

# Reload persistent configuration.
systemctl --user --no-pager daemon-reload

# Apply immediately to the currently running session.
systemctl --user --no-pager set-property --runtime session.slice \
  MemorySwapMax=0 \
  CPUWeight=500

# Verify effective unit properties.
swap=$(systemctl --user --no-pager show session.slice \
  -p MemorySwapMax --value)

cpu=$(systemctl --user --no-pager show session.slice \
  -p CPUWeight --value)

echo
echo "========== VERIFICATION =========="
echo "MemorySwapMax: $swap"
echo "CPUWeight:     $cpu"

if [[ "$swap" != "0" || "$cpu" != "500" ]]; then
  echo "ERROR: Configuration verification failed."
  exit 1
fi

echo "SUCCESS: session.slice is protected."
