#!/usr/bin/env bash
# Legacy entry point retained only to fail safely when an old reference remains.

set -eu

printf '%s\n' "The phase-01 legacy installer is retired and no longer executes setup steps."
printf '%s\n' "Run the Python implementation manually: python3 src/01_session_slice.py --status"
exit 0
