# Python setup foundation

This is the new implementation baseline for the CachyOS + Hyprland setup.
The previous scripts and manifests are development artifacts; this foundation
intentionally starts with a clean manifest schema and a new CLI contract.

## Universal command contract

Every installer step accepts exactly one of:

- no option or `--dry-run`: preflight and show the plan; no configuration changes;
- `--status`: inspect managed files and effective state, read-only;
- `--install`: apply the same transaction used by unattended installation, with visible output;
- `--auto-install`: same transaction as `--install`, but no terminal output or prompts;
- `--rollback`: restore the captured pre-install file state (contents, mode, owner and group) recorded by the component manifest.

`--auto-install` must never call `pkexec`, read from stdin, inherit a terminal
for subprocesses, or request confirmation. Read-only modes also receive closed
stdin. A step needing administrative approval or explicit human approval must
fail before changing configuration. `--install` may use Polkit through an
explicit privileged helper where a later step requires it.

## Shared library

`setup_core/` provides command parsing, logging, process execution, file
snapshots, locks, systemd access, privilege policy and journaled transactions.
The transaction layer refuses to overwrite an existing unowned file, checks
for out-of-band edits, applies writes atomically, validates effective state,
and rolls back automatically after a failed apply/validation.

The manifest schema is new (`schema: 1`) and is not compatible with development
manifest formats from the earlier Bash/Python scripts. No compatibility layer
is maintained by design.

## First migrated component

`06_oomd_tuning.py` manages only the three user-manager drop-ins from the
validated phase-06 policy. It does not change system-manager ancestors,
MemoryLow, CPU/I/O weights, vendor files, or `oomd.conf`.
The exact drop-in contents are preserved so an existing correct policy is
recognized as pre-existing instead of rewritten.

## Runner

`setup.py` uses an explicit registry. It never discovers scripts by scanning
the directory and never executes `.sh` files. Only steps deliberately migrated
to Python may be registered. Phase 06 is currently registered as manual and
also rejects direct `--auto-install`; its OOMD kill policy requires an explicit
`--install` call.
The runner does not implement global `--rollback` until it has a journal that
coordinates every registered step. Use `--rollback` on an individual component
in the meantime.

At this stage, no step is registered for automatic installation. Therefore,
`setup.py --install` and `setup.py --auto-install` do not install phase 06 or
change setup configuration yet. Invoke that step directly with
`python 06_oomd_tuning.py --install` only after reviewing its dry-run.

## Tests

Run from this directory:

```sh
python -m unittest discover -s tests -v
python -m compileall -q setup_core setup.py 06_oomd_tuning.py
```

The tests use temporary directories and simulated failures; they do not alter
the live systemd manager or the user's configuration.
