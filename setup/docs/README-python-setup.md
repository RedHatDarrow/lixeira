# Python setup foundation

This is the current implementation baseline for the CachyOS + Hyprland setup.
Run the commands below from the `setup/` directory.

## Current directory layout

- `src/`: installer steps and the Python runner.
- `src/setup_core/`: shared Python installer library.
- `data/app-policy.toml`: application placement catalogue used by phase 08.
- `tests/`: automated tests.
- `tools/migration/`: migration and validation collectors.
- `tools/info/`: numbered, privacy-restricted host information collectors.
- `docs/`: normative specification, implementation guide, the consolidated baseline `docs/stats/001_estado_consolidado_setup.md`, and sequential incremental stage records `docs/stats/002_*.md`, `003_*.md`, etc.
- `log/migration/`: migration/validation execution reports.
- `log/info/`: sanitized host-information reports from `tools/info/`.

The main executables are `src/setup.py` (runner), `src/06_oomd_tuning.py`,
`src/05_memory_sysctl.py`, `src/02_session_memory_low.py`, `src/01_session_slice.py` and `src/07_app_memory_slices.py` (migrated installers),
and `src/08_app_policy.py` (specialized application-policy utility). The
application catalogue is outside `src/`, at `data/app-policy.toml`.

## Universal command contract

Every migrated Python installer component using the shared CLI accepts exactly one of:

- no option or `--dry-run`: preflight and show the plan; no configuration changes;
- `--status`: inspect managed files and effective state, read-only;
- `--install`: apply the component transaction, with visible output and any required explicit authorization;
- `--auto-install`: component-specific unattended behavior; it must never request credentials or prompts;
- `--rollback`: restore the captured pre-install file state (contents, mode, owner and group) recorded by the component manifest.

`--auto-install` must never call `pkexec`, read from stdin, inherit a terminal
for subprocesses, or request confirmation. Read-only modes also receive closed
stdin. A step needing administrative approval or explicit human approval must
fail before changing configuration. `--install` may use Polkit through an
explicit privileged helper where a later step requires it. Phase 02 is
deliberately stricter: `--auto-install` only validates when every target is
already exact; any CREATE plan is rejected before Polkit or file changes.

This component-level contract does not make the central runner unattended:
`src/setup.py` deliberately does not expose `--auto-install`. The runner's
allowlist and execution path are Python-only; every registered phase is a
`.py` file launched through `sys.executable`. Retired `.sh` entrypoints remain
as inert compatibility stubs and are never dispatched by the runner.

## Shared library

`src/setup_core/` provides command parsing, logging, process execution, file
snapshots, locks, systemd access, privilege policy and journaled transactions.
The transaction layer refuses to overwrite an existing unowned file, checks
for out-of-band edits, applies writes atomically, validates effective state,
and rolls back automatically after a failed apply/validation.

The shared-library manifest schema is new (`schema: 1`) and is not compatible
with development manifests from earlier Bash/Python scripts. The phase-05 root
journal is a deliberate transition exception: the unprivileged component can
recognize the exact historical Bash `FORMAT=2` record for read-only
verification and a no-op install, but never converts or rewrites it. Because
that format lacks device/inode identity, automatic rollback is refused.

## First migrated component

`src/06_oomd_tuning.py` manages only the three user-manager drop-ins from the
validated phase-06 policy. It does not change system-manager ancestors,
MemoryLow, CPU/I/O weights, vendor files, or `oomd.conf`.
The exact drop-in contents are preserved so an existing correct policy is
recognized as pre-existing instead of rewritten.

## Second migrated component: phase 02

`src/02_session_memory_low.py` preserves the five approved MemoryLow
drop-ins: three system-manager files and two user-manager files. The normal
user process coordinates the user transaction and a narrow root helper at
`/usr/libexec/hypr-setup/02_session_memory_low_helper.py`. That helper
accepts only `apply` and `rollback`, derives the target UID from
`PKEXEC_UID`, and owns only the three fixed system-manager destinations.

The user coordinator, user-file transaction manifest and root helper journal
are separate records because they belong to different privilege domains.
The helper is installed only when at least one system-manager file needs to
be created. Existing exact files are kept. The old
`src/02_session_memory_low.sh` is now a non-executing stub.

On the current host, the policy is already installed and verified. Do not use
`--install` to test the migration; validate only with `--status` and
`--dry-run`.

## Third migrated component: phase 01

`src/01_session_slice.py` manages only
`~/.config/systemd/user/session.slice.d/10-desktop-responsiveness.conf`.
It preserves the exact approved properties `MemorySwapMax=0` and
`CPUWeight=500`, uses the shared `FileTransaction` manifest/rollback, and
validates both the effective systemd properties and the cgroup v2 files
`memory.swap.max` and `cpu.weight`.

The phase runs as the regular user and does not call Polkit. The persistent
drop-in is the source of truth; the component reloads the user manager and
checks the effective cgroup values rather than creating a separate
`set-property --runtime` override outside its transaction journal. The old
Bash implementation did issue that runtime command. Collector 004 initially
left three loaded DropInPaths unclassified because it compared them with the
collector process's XDG paths. Collector 005 subsequently examined every
loaded DropInPath containing `user.control`, regardless of origin.

The sanitized report
`log/info/003_fase01_user_control_completo_20261221T040633_387791Z.txt`
records a successful query: `session.slice` was loaded and active,
`NeedDaemonReload=no`, `MemorySwapMax=0`, `CPUWeight=500`, and zero
`user.control` DropInPaths across all inspected origins. This closes the
provenance investigation for the state observed at that timestamp only; the
six other DropInPaths were not inspected by this collector, and the report
does not prove historical or future absence. No override was removed or
recreated, and no phase-01 install or rollback was run. The temporary root
`NEXT.sh` used for this collection was removed before the documentation
commit. `src/01_session_slice.sh` remains a non-executing compatibility stub.

## Phase 04 — zram (Python migration)

The policy remains unchanged and persistent for the next boot:

```ini
[zram0]
zram-size = min(ram / 2, 8192)
compression-algorithm = lzo-rle
swap-priority = 100
options = discard=pages
```

`src/04_zram_memory_tuning.py` implements `--dry-run`, `--status`,
`--install`, and `--rollback`. It runs as the regular user, validates the
private state/log paths, checks active `/dev/zram0` identity before and
after, confirms `lzo-rle` support, verifies the merged generator config, and
runs the real `zram-generator` with isolated `ZRAM_GENERATOR_ROOT` trees
before and after a change. It does not reset, stop, restart, resize or disable
the active zram device; the persistent setting is for the next boot only.

`src/04_zram_memory_tuning_helper.py` is a narrow privileged helper installed
through Polkit only when a new target file is needed. It accepts fixed
`apply`/`rollback` actions, uses a root-owned journal, creates the
configuration by atomic no-replace hard-link, and binds rollback to the
created inode/device, owner, mode, size and SHA-256. Existing exact config
without a journal is treated as pre-existing KEEP and never claimed by this
transaction. Divergent files and replaced objects are preserved. The legacy
`src/04_zram_memory_tuning.sh` is now a non-executing compatibility stub.

The runner registers the Python phase with explicit `--install`,
`--dry-run`, and `--status` arguments; the helper is included in the
fingerprint and Phase 05 depends on the new Python filename. Automated
isolated tests cover policy parity, create/keep, conflicts, identity-safe
rollback, symlinks, no-replace races and staging recovery. GitHub Actions validation at commit `2cdf153` completed successfully:
`compileall` passed and the full suite reported **106 tests**, including the
10 phase-04 transaction tests and six collector tests. The initial CI attempt
exposed a discovery-path issue in two existing test modules (`setup_core` was
not on `PYTHONPATH`); the workflow now sets `PYTHONPATH=setup/src`. Host
validation also passed in two separate sanitized runs: 41 Python sources
compiled in memory, all 106 tests passed, and phase-04 `--status` and
`--dry-run` both returned PASS. Neither run invoked install, rollback,
`pkexec`, daemon reload or active-zram controls. Both reports are preserved in
`log/info/`; the temporary `NEXT.sh` was removed after review.

## Phase 05 — sysctl and Udev (Python migration; host validation passed)

The persistent policy remains:

- vm.swappiness=1
- vm.page-cluster=0
- vm.watermark_boost_factor=0
- vm.watermark_scale_factor=125
- vm.dirty_background_bytes=67108864
- vm.dirty_bytes=268435456
- vm.dirty_writeback_centisecs=1500

Preserve CachyOS vm.vfs_cache_pressure=50; it is not part of the managed
payload. The Udev rule reapplies swappiness=1 only on the natural zram0
initialized event after the vendor 30-zram.rules value 150. Do not modify
vendor files, write runtime sysctls during installation, run sysctl --system,
or trigger Udev events.

src/05_memory_sysctl.py implements --dry-run, --status, --install and
--rollback, and refuses --auto-install. It runs as the regular user and
validates HOME and all private state directories before logs/locks/staging.
Read-only modes do not invoke Polkit.

src/05_memory_sysctl_helper.py is a fixed root-only helper installed through
a SHA-256-authenticated, no-replace bootstrap. It lives at
/usr/libexec/hypr-setup/05_memory_sysctl_helper.py, accepts only
apply <token> or rollback, and derives fixed destinations itself. The
root-owned journal at
/var/lib/cachyos-hypr-setup/05-memory-sysctl.manifest records CREATE/KEEP,
device/inode, uid/gid, mode, size and SHA-256, the seven runtime baselines,
and a pending Udev reload state. The helper repeats the vendor zram/Udev
and collision checks under its global lock.

CREATE uses staged payloads and atomic no-replace hard-links. Existing exact
files are KEEP and are never claimed. Rollback removes only the exact
created inode and preserves an external replacement even if its content is
identical. Runtime values are restored only when they still equal the managed
targets. Udev is reloaded without triggering events and only when the rule
was actually created or removed. The current zram device is never reset,
stopped, restarted, resized or disabled.

The previous Bash implementation left a line-based FORMAT=2 root journal.
The Python reader recognizes only its exact legacy schema, validates all
fields and hashes against the current payload, and requires both target
files to remain exact and root-owned. Status/dry-run may validate that
committed state and install is a no-op. Rollback of this legacy journal
remains blocked because it contains no device/inode identity.

src/05_memory_sysctl.sh is a non-executing compatibility stub. The runner
registers the Python implementation, includes the privileged helper in its
fingerprint, and retains the phase-04 dependency. tests/test_phase05.py
covers policy payloads, parser behavior, CREATE/KEEP, conflicts, symlinks,
no-replace races, PREPARED recovery, inode replacement, partial rollback,
conditional runtime restoration and Udev reload behavior.

**Host validation: PASS.** The newest valid report is
log/info/006_fase05_diagnostico_somente_leitura_20261221T235644_797858Z.txt
(2026-12-21 23:56:44 UTC): 153 tests passed, the legacy journal was
classified as LEGACY_FORMAT_2_VALID_COMMITTED, and both --status and
--dry-run passed. The previous 23:47:32 report recorded 14 test errors;
it is preserved as an intermediate run and is not the final evidence.
Neither report records an install, rollback, Polkit call, sysctl write,
Udev reload/trigger, active-zram control or reboot. The journal was not
converted.

## Phase 07 — application slices (Python migration)

`src/07_app_memory_slices.py` preserves the approved policy:
- `app.slice MemoryLow=2G`;
- `app-graphical.slice MemoryLow=1G`;
- `app-interactive.slice MemoryLow=1G`, `CPUWeight=300`, `IOWeight=300`.

The component validates the phase-02 ancestor/session budgets and phase-06 OOMD
topology. It does not classify or move applications. The catalogue in
`data/app-policy.toml` remains the only source for placement; Kando stays in
the interactive group and `app-interactive.slice`.

Python-created files use `IdentityFileTransaction`: CREATE is promoted with a
no-replace hard link and journaled by device/inode, UID, GID, mode, size and
SHA-256. KEEP files are exact pre-existing objects and are never claimed.
Rollback verifies object identity and link count and preserves external
replacements, including files with identical bytes. Failed systemd activation
remains marked in the journal so rollback can retry reload/start later.

The Bash FORMAT=2 manifest is parsed strictly. COMMITTED state permits
read-only verification and an `--install` no-op only after all three files
and effective systemd/cgroup values pass. The legacy journal is never
converted or rewritten. PREPARED, malformed or divergent legacy state fails
closed; rollback is refused because FORMAT=2 has no device/inode identity.
Coexisting Bash/Python journals are also refused.

Phase-07 `--status` and `--dry-run` use console-only logging and do not create
the private state directory, component logs or locks. They perform no reload,
unit start or configuration writes. Status fails on missing/mismatched files
or effective properties. Installation is manual, locked, and requires any
pre-existing KEEP file to be already effective before applying CREATE files.
The Bash file is a non-executing compatibility stub. The runner requires both
phase 02 and phase 06 before phase 07; phase 08 depends on phase 07.

Automated validation passed in GitHub Actions run `50966482678`: 209 tests
passed under Python 3.12 and 209 under Python 3.14; `compileall` and Bash
syntax validation also passed. The host-side collection
`log/info/007_fase07_auditoria_somente_leitura_20261222T035453_032409Z.txt`
then reported `RESULTADO_GLOBAL: PASS`: 54 Python sources compiled, 209 tests
passed under Python 3.14.10, all three phase-07 drop-ins were exact, the
legacy manifest was `VALID_COMMITTED`, `--status` and `--dry-run` passed,
the read-only snapshot was unchanged, and OOMD/cgroup preconditions passed.
No install, rollback, Polkit, sudo, systemd reload/start or runtime-control
write was executed. The legacy FORMAT=2 rollback remains blocked because it
does not record inode identity. The temporary root `NEXT.sh` was removed
after reviewing this report.

## Phase 08 — application catalogue and identity-v3 transaction

src/08_app_policy.py remains a specialized utility. data/app-policy.toml is
the single source of truth; the catalogue CLI remains unchanged. Sync supports
--status, --dry-run, --install and --rollback.

The new sync path delegates drop-in and manifest changes to
setup_core.identity_mutation_transaction.IdentityMutationTransaction.
The journal is identity-transaction.json; the manifest carries
transaction_kind = "identity-mutation-v3". The legacy last-transaction.json
is read-only and is never written by the new path. Manifest and generated
drop-ins participate in the same transaction, including activation/reload
and validation callbacks.

Desired files are CREATE/KEEP/UPDATE according to the active device/inode
identity; formerly managed files no longer desired become REMOVE. Existing
files without a recorded identity are never adopted based on matching bytes.
Legacy content-only state is allowed only as an exact no-op after catalogue
hash, manifest, committed snapshot, every drop-in and Kando conditions match.
Drift blocks install/dry-run; legacy rollback is refused because the old
journal has no inode identity. Inconsistent mixed state fails closed.

The legacy Kando override may be removed only at the fixed historical path,
with its exact historical payload, and only when the catalogue generates the
replacement scope rule
app-menu.kando.Kando-.scope.d/90-cachyos-app-policy.conf. The same gate
applies to dry-run. If the old override is absent, it is not recreated.
Applications in non-default groups without a confirmed service/scope mapping
block install before private state creation.

After rollback, previously managed objects are re-anchored in a KEEP-only
identity-v3 generation using before-identities from the reverted journal.
CREATE objects and the external Kando object are excluded. KEEP-only rollback
is a no-op that preserves the journal.

Read-only catalogue/status/dry-run use shared advisory flock on the existing
catalogue directory; mutations use exclusive lock. No persistent lock file
is created. Read-only modes do not create the private state directory when
it is absent; first install creates it with mode 0700.

The test-harness correction was committed to main as
94cedd533ed2bcd5307ec0c82933630c42bdd0e8. GitHub Actions workflow #80
(51144945374) passed both jobs: Python 3.12 ran 307 tests in 0.993 s and
Python 3.14 ran 307 tests in 1.780 s. The NEXT entrypoint syntax check,
legacy phase-07 Bash syntax check, Python compileall and complete unittest
suite all passed in both jobs. The missing os import was the only reported
failure in the previous run; the correction is now CI-validated.

The initial phase-08 host collections were blocked by the private state-directory mode, so status and dry-run were initially NOT_RUN. The later metadata-only report established that the directory owner and private files were correct and that mode was the only divergence; the final restricted maintenance and read-only result are recorded below.
Static audit found that sync --status checked the identity-v3 manifest schema
and managed-path set but did not compare the manifest file's current identity
with the journal; an identical-content inode replacement could escape that
read-only consistency check. The shared consistency gate now verifies the
manifest through DirectoryChain/capture_object_at, and a regression test
covers replacement by a new inode. GitHub Actions workflow #82 (run 51147113070) passed both jobs: Python 3.12 ran 308 tests in 1.454 s and Python 3.14 ran 308 tests in 1.044 s. The new same-content/new-inode regression passed in both environments.
The static audit corrected two identity-v3 gaps: status now compares the
current manifest inode with the journal, and rollback persists its KEEP
recovery target before restoring managed files. Both corrections passed
the Python 3.12/3.14 CI matrix.
Do not run sync --install or sync --rollback on the host.

Collector `tools/info/010_auditar_fase08_readonly.py` is ready for host review.
It compiles Python sources in memory, runs the complete unittest suite,
invokes only `08_app_policy.py sync --status` and `sync --dry-run`, and
compares metadata snapshots of the catalogue, private state, identity
journal, manifest, and managed drop-in paths. It discards raw subprocess
output and writes a sanitized report to `log/info/`. The collector and its
tests passed workflow #86 with 319 tests in both Python 3.12 and 3.14.
It refuses root execution and unsafe private state ancestry. It never calls
install, rollback, systemctl, Polkit or sudo.

The first host report (2026-12-22) passed in-memory compilation (61 sources),
all 319 tests and before/after snapshots, but the private phase-08 state
directory failed its ownership/mode preflight. Consequently, status and
dry-run were not invoked. The revised collector reports owner and mode
separately and marks blocked commands as NOT_RUN. Its correction passed
workflow #90 with 321 tests in both Python 3.12 and Python 3.14. Do not change
ownership or permissions until the next sanitized report identifies the
mismatch.

The repository uses a periodic history-compaction cycle. Read the consolidated
baseline `docs/stats/001_estado_consolidado_setup.md` completely, followed by
all existing incremental `002+` records in numeric order. After each material
step, create the next numbered incremental record; do not overwrite previous
incrementals or routinely rewrite 001. When their volume or redundancy makes
context costly, compact the cycle by merging all still-relevant information
from 001 and the incrementals into 001, removing the absorbed incrementals
from the current tree, and restarting the sequence at 002. Git retains the
previous files and versions; original host reports remain in `log/`.

The second host collection is preserved in `log/info/010_fase08_auditoria_somente_leitura_20261222T201643_332196Z.txt`. It verified the expected owner but found a directory mode different from 0700, so phase-08 status and dry-run were not started. The report does not classify the manifest or journal metadata because the directory-mode check returns early.

Collector 011 independently inspects the metadata of the manifest and both journal filenames using `lstat` only. Static review corrected its snapshot window to bracket the full read-only collection and added a regression test for the order. Workflow #95 (`51162193457`) passed 325 tests in Python 3.12 and 325 in Python 3.14 after this correction. The host report then found the manifest and legacy journal metadata PASS, identity-v3 journal ABSENT, expected directory owner, and only the directory mode outside the exact 0700 contract. A guarded maintenance tool now applies fchmod to the directory FD only after rechecking those exact preconditions; it preserves the directory identity and confirms that the metadata of the private files is unchanged. The final handoff runs this maintenance tool and then collector 010, which invokes only `sync --status` and `sync --dry-run`. No install/rollback, systemd, Polkit, sudo, chown, or recursive permission change is included.

## Final host validation — Phase 08 (2026-12-22)

The restricted maintenance report `log/info/012_fase08_modo_privado_20261222T205649_128089Z.txt` records `RESULTADO: PASS`: it applied only `fchmod(0700)` to the private state-directory descriptor, preserved the directory identity, and left the metadata of the private files unchanged. Owner/group, file contents, systemd configuration/runtime, and managed drop-ins were not changed.

The subsequent read-only report `log/info/010_fase08_auditoria_somente_leitura_20261222T205650_352039Z.txt` records 65 Python sources compiled, 330 tests passed under Python 3.14.10, `sync --status` and `sync --dry-run` both PASS, all nine managed drop-ins EXACT, and unchanged before/after snapshots. GitHub Actions workflow #103 passed its Python 3.12 and 3.14 jobs.

At the time of that maintenance preflight, the host was still in the legacy content-only state: `last-transaction.json` was retained read-only and the identity-v3 journal was absent. That historical observation was superseded by the later migration handoff documented below. No `sync --install`, `sync --rollback`, systemd reload/start, Polkit, or sudo was run by the earlier maintenance/read-only collection.

## Transição explícita do estado legado da fase 08

Foi preparada uma operação distinta de instalação: `python src/08_app_policy.py sync --migrate-legacy`. Ela só aceita um estado legado content-only completamente exato e requer terminal interativo. O risco histórico não pode ser eliminado: como o journal antigo não guardava inode, não há prova de que arquivos com bytes idênticos nunca tenham sido substituídos. Depois de ler o aviso, a pessoa precisa digitar exatamente `REANCORAR FASE08 LEGADO`.

A transação limita-se a `KEEP` de todos os drop-ins (sem reescrita), `UPDATE` do manifesto para identity-v3 e `REMOVE` do `last-transaction.json`, cujo objeto fica em backup identity-v3. Não recarrega systemd, não instala novas regras e não altera o TOML. O rollback da geração inicial de migração restaura o manifesto/journal legados; divergência, falta de TTY, arquivo inseguro ou backup alterado abortam sem adoção automática. O mecanismo e os testes temporários estão registrados em docs/stats/001_estado_consolidado_setup.md; CI #110 (workflow 51184140972) aprovou Python 3.12 e 3.14.

O handoff 017 foi executado no host. O relatório log/info/014_fase08_migracao_identity_20261222T231718_452563608Z.txt registra legacy_migration_exit_code=1; phase08_status_exit_code e phase08_dry_run_exit_code ficaram NOT_RUN. Catálogo e drop-ins permaneceram inalterados, sem reload, install, rollback, Polkit ou sudo. Como a CLI não foi registrada, a causa histórica é desconhecida. Não repetir --migrate-legacy antes de revisar o diagnóstico 015.

## Auditoria de scopes transitórios — coleta host concluída

O coletor tools/info/012_auditar_scopes_transitorios_readonly.py fotografa scopes/serviços allowlisted do systemd --user, consultando somente Id, LoadState, ActiveState, Slice e ManagedOOMPreference. O relatório mais recente, log/info/013_auditar_scopes_transitorios_20261223T015332_081454Z.txt, passou com seis scopes e cinco serviços, sem falhas de consulta. Confirmou um scope Dolphin, dois Kitty, um Vivaldi e um Chromium da variante ORG_CHROMIUM_CAPITALIZED; Kando permaneceu alinhado. Três scopes desconhecidos foram descartados. Ghostty/Firefox não estavam carregados; processos/workers KIO não são enumerados por esse coletor.

A fotografia de 22/12 mostrou Chromium sem distinguir a variante, três Kitty, Vivaldi, Kando e scopes não classificados. O catálogo não foi alterado naquela etapa. A revisão posterior do coletor distingue variantes por códigos enumerados, sem armazenar identificadores dinâmicos. A nova coleta de 23/12 identificou Chromium como ORG_CHROMIUM_CAPITALIZED, encontrou um scope Dolphin, dois Kitty e um Vivaldi; Kando permaneceu alinhado. As quatro regras específicas foram então cadastradas no TOML e cobertas por testes do matcher real. O arquivo está versionado, mas a sincronização host ainda aguarda validação read-only do plano. KIO continua não confirmado e não é enumerado pelo coletor.

## Diagnóstico após falha da tentativa de migração legacy→identity-v3

A primeira execução de NEXT.sh para o handoff 017 produziu o relatório 014 com migração exit 1 e status/dry-run NOT_RUN. O script guardou somente códigos de saída, não a mensagem de erro da CLI. Não há evidência suficiente para atribuir a falha à confirmação, ao TTY, aos metadados ou ao transactor.

O coletor tools/info/013_diagnosticar_falha_migracao_legacy_readonly.py verifica, sem mutação, ancestry e metadados privados, schema do manifesto, exatidão do estado legado, captura das identidades atuais dos arquivos privados/drop-ins, o plano transacional via IdentityMutationTransaction.dry_run() e os modos sync --status/sync --dry-run. O relatório sanitizado esperado é log/info/015_fase08_diagnostico_falha_migracao_<timestamp>.txt. Mensagens, hashes, conteúdo, caminhos reais, identificadores e saída bruta são descartados.

O novo NEXT.sh executa exclusivamente esse coletor. Ele não solicita a frase de migração, não chama --migrate-legacy, apply, install, rollback ou recover, e não modifica catálogo, drop-ins, journals ou unidades systemd. Mesmo um preflight PASS apenas permite preparar um novo handoff revisado; não repete nem autoriza a migração.


### Correção da falha de integração do coletor 013

A primeira execução do handoff de diagnóstico terminou imediatamente com `AttributeError`, antes dos comandos `sync --status` e `sync --dry-run`. A causa foi uma chamada a `BASE.inspect_private_files()`, função inexistente no coletor 010; os testes isolados anteriores não cobriam esse ponto de integração. O coletor 013 agora classifica localmente os metadados do manifesto e dos dois journals, somente por `lstat`, sem abrir seus conteúdos. Foram adicionados quatro testes; a suíte completa passou com 365 testes em Python 3.12 e 3.14 na CI #115 (run 51201916606). O handoff atualizado executa apenas o coletor corrigido e não inicia migração, instalação, rollback ou recovery.


### Resultado do relatório 015 e correção do agregador

O relatório `015_fase08_diagnostico_falha_migracao_20261222T235524_802149Z.txt` confirmou catálogo, estado privado, manifesto legado, journal, nove drop-ins, captura de identidades, plano `KEEP/UPDATE/REMOVE`, `sync --status`, `sync --dry-run` e snapshots como `PASS`. O resultado final `BLOCKED` foi causado por um erro no agregador: ele comparava `manifest_schema` com `PASS`, embora o classificador represente corretamente o schema com `EXACT_LEGACY_SCHEMA`. A função `classify_current_preflight()` agora compara essa classificação explicitamente e conserva os demais gates; quatro regressões protegem o caso válido e os bloqueios. A próxima coleta usa o prefixo `016_`; nenhuma migração foi executada ou autorizada pelo relatório 015.

### Segundo handoff legacy→identity-v3 e pós-verificação

O relatório 016 confirmou que o host continua no schema legado exato e que os nove drop-ins estão preservados por identidade; sync --status, sync --dry-run e snapshot passaram. A causa do exit 1 do relatório 014 segue desconhecida.

O novo NEXT.sh chama uma única vez src/08_app_policy.py sync --migrate-legacy em TTY, como usuário normal. A CLI exibe novamente o risco e exige a frase literal REANCORAR FASE08 LEGADO; o script não digita a frase. A saída da CLI permanece no terminal. Em seguida, o wrapper passa somente o código de saída ao coletor 013, que executa sync --status, sync --dry-run e snapshot e grava log/info/017_fase08_migracao_identity_<timestamp>.txt. Não há install, rollback, recover, systemd control, Polkit, sudo, pipes ou armazenamento de mensagens brutas. Estado PREPARED/ROLLBACK_FAILED ou divergência exige revisão manual; o wrapper nunca tenta recuperação automática.



### Resultado do handoff executado — relatório 017

O `NEXT.sh` foi executado no host e chamou uma única vez `src/08_app_policy.py sync --migrate-legacy`; em seguida passou somente o código de saída ao coletor 013, que gerou `log/info/017_fase08_migracao_identity_20261223T010732_858059Z.txt`. O relatório registra `migration_command_exit_code: 0`, manifesto `IDENTITY_V3`, journal `COMMITTED`, journal legado ausente, `sync --status`/`sync --dry-run` e snapshot `PASS`. O resultado global é `MIGRATION_COMMITTED_AND_READONLY_VERIFIED`.

O relatório também registra `identity_dry_run_plan: NOT_RUN` e `private_identity_capture: NOT_RUN`; o apply e eventuais alterações do journal durante a migração não foram medidos pelo pós-coletor. Esses limites devem ser preservados: o campo `identity_dry_run_plan` não substitui os resultados PASS dos comandos CLI `sync --status` e `sync --dry-run`, que foram executados. A causa da tentativa malsucedida do relatório 014 permanece desconhecida. Catálogo e drop-ins não foram alterados pela migração; não houve reload/controle systemd, install, rollback, Polkit ou sudo.

A transição legacy→identity-v3 está concluída segundo o resultado global do relatório 017. Não repetir `--migrate-legacy`, não usar install/rollback como teste e não assumir que regras de scopes tenham sido adicionadas. O TOML permanece inalterado. O `NEXT.sh` foi removido após a coleta; não há comando de host pendente nesta etapa.

## Runner

`src/setup.py` is the single orchestration entrypoint. It is not called by
the project itself at login or session startup; the user launches it manually.

**A manual call with no arguments starts the installation sequence.** The
runner presents every registered phase in order and asks for confirmation
before starting each one. Only an explicit affirmative answer runs a phase;
Enter or `n` skips it, and `q` stops the sequence. The runner requires both
stdin and stdout to be interactive terminals, so a call from an ordinary
non-interactive autostart cannot proceed.

Commands, from the `setup/` directory:

- `python src/setup.py`: interactive installation, with a separate prompt per phase.
- `python src/setup.py --install`: same interactive installation.
- `python src/setup.py --status`: read-only status for phases with a status mode.
- `python src/setup.py --dry-run`: dry-run for phases that implement a safe dry-run.
- `python src/setup.py --auto-install`: not supported by the central runner.
- `python src/setup.py --rollback`: not supported as a global operation.

The explicit installation registry currently contains:

1. `01_session_slice.py --install` — session responsiveness.
2. `02_session_memory_low.py --install` — session MemoryLow hierarchy (support helper is fingerprinted, not a separate phase).
3. `04_zram_memory_tuning.py --install` — persistent zram settings (privileged helper is fingerprinted, not a separate phase).
4. `05_memory_sysctl.py --install` — sysctl and Udev settings (fixed helper is fingerprinted, not a separate phase).
5. `06_oomd_tuning.py --install` — OOMD policy.
6. `07_app_memory_slices.py --install` — application slices and weights.
7. `08_app_policy.py sync --install` — synchronize the application catalogue.

The registry is an allowlist, not filesystem discovery. It excludes the
dangerous Btrfs swapfile operation, diagnostic tools, helper scripts, the
retired Bash runner, the retired Bash implementations of phases 01, 02, 04 and 05,
and the duplicate legacy `06_oomd_tuning.sh` because phases 01, 02, 04, 05 and 06
run through their Python implementations.

Some legacy phases do not implement a read-only `--status` or `--dry-run`
mode. The runner marks those modes as unavailable and does not launch those
scripts during inspection. During installation, it passes fixed arguments
for each registered phase and inherits the interactive terminal, allowing
the individual script or Polkit to request further authorization.

A failed phase stops the sequence; dependent phases are not run after a
prerequisite failure. Declining a phase does not silently count as success:
the runner lets the phase's own preflight validate whether its configuration
is already present before a dependent phase can complete.

`src/setup.sh` is a deprecated compatibility stub. It does not discover or
execute setup phases. It only prints the manual command for starting
`src/setup.py`. This stub affects only that versioned file; it does not
replace a separate older copy at `~/.config/hypr/setup/setup.sh`.

The runner does not implement global `--rollback` until it has a journal that
coordinates all registered phases. Use `--rollback` on an individual
component in the meantime.

The host startup configuration is outside the versioned project. The
autostart collector did not inspect the user's symlinked Hyprland directory,
so its empty result is not proof that no call exists. The user will remove
that local call manually; this repository does not edit the host's Hyprland
configuration. The root-level `NEXT.sh` used for the phase-01 user.control
collection was removed after report 003 was reviewed; no host command is
pending from that diagnostic. The earlier phase-02 recovery validation is
recorded in
`log/migration/008_validacao_fase02_recovery_20261221T021721Z.txt`.
That report records 23 focused phase-02 tests, 66 tests in the full suite,
compileall, `--status` and `--dry-run` all passing. No install,
auto-install or rollback mode was run on the host.

## Retired shell entrypoints and retained Bash tools

The old installation paths in `src/setup.sh` and
`src/01_session_slice.sh`, `src/02_session_memory_low.sh`,
`src/04_zram_memory_tuning.sh`, `src/05_memory_sysctl.sh`,
`src/06_oomd_tuning.sh` and `src/07_app_memory_slices.sh` are
non-installing compatibility stubs. The phase-06 stub fails with a non-zero
exit code for every invocation, including no arguments and `--install`, so
the retired Bash implementation cannot silently install policy.

The central runner rejects `.sh` registry entries and always dispatches
registered phases through Python. The compatibility stubs stay at their
original paths to make old call-sites fail with a clear message. Their former
implementations remain in Git history, not as executable copies in the
working tree.

Bash is still used by the isolated, manual
`src/dangerous/03_btrfs_swapfile.sh` operation and by standalone diagnostic
tools (`tools/15_io_weight_diagnostics.sh`, `tools/16_confirm-rofi-unit.sh`
and `tools/rofi_test.sh`). These are not installation phases and are
intentionally excluded from the runner.

## Tests

Run from the `setup/` directory:

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
python -m compileall -q src
```

The `PYTHONPATH=src` prefix makes `src/setup_core/` available to test modules.
The helper tests use temporary directories and simulated failures; they do
not alter the live systemd manager or the user's configuration. The collector `003_validar_fase01_session_slice.py` is the host validation
runner for tests, in-memory compilation, and phase-01/phase-02
`--status`/`--dry-run`. The phase-01 user.control provenance diagnostic in collector 005 is complete; no root-level `NEXT.sh` remains and no host command is pending. Neither collector may run `--install`, `--auto-install`, `--rollback`, `daemon-reload` or `set-property`.

The phase-08 collector 010 now treats the legacy status marker `OK` as `EXACT` when counting managed drop-ins. This reflects the production `_legacy_status()` output without accepting free-form text or changing the phase-08 component. The dedicated regression is covered by the next CI run.

The corrected CI #101 (`51166763538`) passed 330 tests in Python 3.12 and 330 in Python 3.14. The maintenance tool passed workflow #98 (`51165813202`) with 329 tests in both versions; removal of the previous `NEXT.sh` passed workflow #99. The final handoff adds root-level `NEXT.sh` as the last commit. From the repository root, run `./NEXT.sh` as the regular user without sudo. It first applies the guarded, non-recursive directory-mode correction and then runs collector 010 for `sync --status`/`sync --dry-run`. Do not use chown, recursive chmod, install, rollback, systemd, Polkit or the central runner. No further commit will be made until the host reports are reviewed.


## Preflight read-only do catálogo de scopes

O coletor `tools/info/014_preflight_catalogo_scopes_readonly.py` valida os quatro padrões registrados no TOML com o matcher de produção, executa somente `08_app_policy.py sync --status` e `sync --dry-run`, resume o plano por contagens e compara snapshots antes/depois. Seu relatório `log/info/018_fase09_preflight_catalogo_scopes_<timestamp>.txt` não registra paths, nomes de unidade, conteúdo, hashes nem saída bruta. O contrato esperado é quatro CREATE, nove KEEP, um UPDATE do manifesto e nenhum REMOVE. Um PASS não instala política; a instalação exige um handoff separado.


A CI #132 do preflight 014 passou com 391 testes em Python 3.12 e 391 em Python 3.14, além de compileall e verificações Bash/entrypoint. O contrato do plano é quatro CREATE, nove KEEP, um UPDATE do manifesto e nenhum REMOVE. O handoff seguinte executará somente esse coletor como usuário normal; a instalação não faz parte da coleta e exigirá um handoff próprio após a revisão do relatório.

## Instalação controlada dos scopes da fase 09

O coletor tools/info/015_instalar_catalogo_scopes.py é um handoff separado da coleta read-only 014. Antes de instalar, repete o catálogo, sync --status, sync --dry-run, o contrato 4 CREATE / 9 KEEP / 1 UPDATE / 0 REMOVE, a forma esperada do catálogo e o snapshot inalterado. Exige usuário normal, terminal interativo, XDG_RUNTIME_DIR seguro e conexão confirmada por systemctl --user show-environment. Só então chama sync --install uma vez, com stdin fechado. A fase 08 executa a transação identity-v3, solicita daemon-reload do user manager e valida unidades carregadas.

O coletor faz pós-verificação por sync --status, journal, contagem dos 13 drop-ins EXACT e snapshot; grava apenas estados agregados em log/info/019_fase09_instalacao_catalogo_scopes_<timestamp>.txt. Não executa rollback/recover/migrate-legacy. A saída da CLI da instalação é exibida no terminal, mas nunca gravada no relatório. Unidades que já estavam carregadas podem exigir reinício dos aplicativos para receber as novas propriedades.

A CI #139 do instalador 015 passou em Python 3.12 e 3.14 com 402 testes por versão, compileall e verificações Bash/entrypoint. O gate inclui a consulta read-only systemctl --user --no-pager show-environment e bloqueia instalação sem conexão com o user manager. O handoff host ainda não foi publicado; nenhum sync --install foi executado.

## Correção do primeiro handoff de instalação

A primeira execução de NEXT.sh terminou com TypeError porque collect() não passava manager_connection_state à primeira chamada de install_gate_state(). A exceção acontecia antes do bloco sync --install; a tentativa não instalou drop-ins nem recarregou o user manager. O coletor foi corrigido e um teste de fluxo confirma que um gate bloqueado chama apenas sync --status e sync --dry-run e nunca sync --install. A CI e o novo handoff estão pendentes.

A correção do primeiro handoff passou na CI #142: 403 testes em Python 3.12 e 403 em Python 3.14, compileall e verificações Bash/entrypoint. O teste de fluxo confirma que a falha da consulta do user manager bloqueia a instalação e que somente sync --status/sync --dry-run são chamados. O handoff corrigido foi publicado no commit `29d0166`, com CI #144 aprovada (403 testes por versão), e executado com sucesso. O relatório `log/info/019_fase09_instalacao_catalogo_scopes_20261223T035932_854977Z.txt` confirma `RESULTADO_GLOBAL: PASS`, exit code 0, daemon-reload concluído, journal COMMITTED e 13 drop-ins EXACT. O `NEXT.sh` consumido foi removido; nenhuma ação de host adicional está pendente nesta etapa.

## CI validation — shell retirement (2026-12-23)

Commit `c6de3cf56bb1d6d45f4850ecfaeecd9bb7817738` passed GitHub Actions run
[#51255630239](https://github.com/RedHatDarrow/lixeira/actions/runs/51255630239).
The Python 3.12 and Python 3.14 jobs each passed all 405 tests. Python
`compileall` and `bash -n` over every retained `.sh` file also passed.
The CI validation did not execute installation phases or alter the host.

## Runtime evidence collection after phase 09

`tools/info/016_auditar_runtime_politica_apps_readonly.py` collects a
sanitized post-install snapshot of the live application policy. It compares
the effective user slices and OOMD topology with the approved values, then
checks loaded catalogued services/scopes against the production phase-08
matcher. It also samples cgroup memory, swap, memory events and memory PSI. CPU PSI
is rendered for the sampled slices and system-manager ancestors. The collector
exposes `memory.events.low` and allowlisted reclaim/refault counters from
`memory.stat`, retaining their cumulative/delta semantics. For active
catalogued units, the report separately aggregates the read outcomes for
`memory.current`, `cpu.stat` and `io.stat` by fixed group and result
buckets; unit names and dynamic identifiers remain discarded. The sample
window is short and read-only.

The report is `log/info/020_auditar_runtime_politica_apps_<timestamp>.txt`.
Only fixed group categories and aggregate numeric values are retained; unit
names, dynamic identifiers, PIDs, cgroup paths, device numbers, process
arguments, raw command output and raw cgroup contents are discarded. The
collector does not call phase-08/phase-07 installers or their status/dry-run
modes, and it never invokes systemd control operations, Polkit or sudo.
A PASS means the sampled runtime properties matched the configured policy;
it is not proof of long-term workload performance or absence of unobserved
workers. Any divergence is evidence for a separate review, not permission to
change the catalogue.

## Runtime audit validation and host handoff

The collector passed GitHub Actions run
[#51258818234](https://github.com/RedHatDarrow/lixeira/actions/runs/51258818234):
423 tests in Python 3.12 and 423 in Python 3.14, plus compileall and Bash
syntax checks. The audit includes the phase-02 hierarchy (4 GiB in the three
system-manager ancestors; 1 GiB in session.slice and session-graphical.slice)
as well as app slices, OOMD topology and catalogued units.

The repository-root `NEXT.sh` invokes only this read-only collector. Run
`./NEXT.sh` from the repository root as the regular user in an interactive
terminal; do not use sudo. The report is written under `setup/log/info/`.
A `REVIEW_REQUIRED` result still produces a report for analysis; it does not
mean the collector changed policy or configuration.

## Resultado da auditoria runtime (2026-12-23)

As coletas `020_auditar_runtime_politica_apps_20261223T063705_298976Z.txt` e `020_auditar_runtime_politica_apps_20261223T073128_636142Z.txt` terminaram com `RESULTADO_GLOBAL: PASS`. A hierarquia MemoryLow, as slices, a topologia OOMD e as unidades reconhecidas pelo catálogo estavam alinhadas. Nenhuma política, configuração persistente, unidade ou cgroup foi alterado.

A revisão não justificou mudanças em `app-policy.toml` nem no código de posicionamento. Permaneceram duas scopes não classificadas, cuja identidade foi descartada, e uma limitação de telemetria por unidade: o agregado `cgroup_read_failed` não identifica qual arquivo cgroup falhou. Consulte o estado consolidado antes de interpretar métricas individuais de I/O.

O handoff foi encerrado e o `NEXT.sh` consumido foi removido, pois não há outra ação host pendente nesta etapa. Uma futura avaliação de desempenho deverá usar uma janela maior e carga representativa; não se deve inferir desempenho sustentado a partir das amostras curtas.

## Current project state after the expanded runtime collection (2026-12-23)

The application catalogue sync remains installed and verified on the host.
Report `log/info/019_fase09_instalacao_catalogo_scopes_20261223T035932_854977Z.txt`
records one successful `sync --install`, a committed identity-v3 journal,
a confirmed user-manager daemon reload, and 13 exact managed drop-ins.
Do not reinstall the catalogue or change the approved memory/OOMD/CPU/I/O
policy without new evidence.

The normative inventory is `docs/SPEC.md` version 2.08. estado consolidado analyses
the latest host report:
`log/info/020_auditar_runtime_politica_apps_20261223T135454_224563Z.txt`.
The collection returned global PASS for policy/topology: all six slices and
the three system-manager ancestors were aligned, OOMD topology was expected,
and the unit scans completed without query or policy-alignment failures.

The expanded telemetry was readable for CPU PSI and allowlisted
`memory.stat` reclaim/refault fields. `memory.events.low` did not increase
during the 3.01-second sample. Among 14 active catalogued units,
`memory.current` and `cpu.stat` were readable in 14/14, while
`io.stat` was MISSING in 14/14. Therefore `cgroup_read_failed=14` is
fully explained by the per-unit I/O file being absent; it does not mean
zero I/O. The runtime collector 016 reported one unclassified scope in its own snapshot. The later, dedicated collector 012 reported two unclassified scopes at 11:06:14; the collectors and sample times differ, so these counts are not a direct trend.
No catalogue, drop-in, unit, cgroup or persistent/runtime policy was changed.

The IO-controller diagnosis is now complete. Report
`log/info/021_diagnosticar_io_controller_20261223T142753_036337Z.txt` confirms that IO is available/enabled through the user-manager
ancestors and through `app.slice`, but is not propagated to children of
`session.slice`, `app-graphical.slice` or `app-interactive.slice`.
Consequently, the two active catalogued units in `session-graphical.slice`
and eleven active units in the two app slices do not receive per-unit IO
controller interfaces. All 13 active catalogued units had their immediate
parent verified; the scans had no query failures. The previous runtime
snapshot had 14 active units, so the counts are temporal rather than a
direct inconsistency.

The result explains missing per-unit `io.stat` without proving zero I/O.
The IO controller remains enabled at `app.slice`, so the existing
slice-level weighting hierarchy is distinct from missing per-unit
accounting. No controller, IOWeight, catalogue, unit, cgroup or policy was
changed. A separate review will evaluate systemd's documented
`IOAccounting=` mechanism and its scope/overhead before proposing any
configuration change. Do not write directly to `cgroup.subtree_control`.
The unclassified scopes, Dolphin/KIO behavior, Ghostty/Firefox launch
observation, and longer representative workload sampling remain separate
pending tasks.

The handoff for the expanded runtime collection has been consumed and
removed. The scope handoff using
`tools/info/012_auditar_scopes_transitorios_readonly.py` was consumed and
reviewed. Its report
`013_auditar_scopes_transitorios_20261223T140614_249192Z.txt` found four
recognized scopes (Kitty 2, Vivaldi 1, Kando 1), three aligned services
(Kitty, Vivaldi, Kando), and two unclassified scopes. It intentionally
discarded the identities of the latter, so it cannot determine their
purpose. Do not add generic catalogue rules from this count.

The next investigation is a separate read-only diagnostic of the `io`
controller. It will compare `cgroup.controllers` and
`cgroup.subtree_control` along the user cgroup hierarchy and at the
immediate parents of active catalogued units. It must not enable a
controller, change IOWeight, or modify policies, units, slices or cgroups.


## Diagnóstico read-only do controlador IO

O coletor `tools/info/017_diagnosticar_io_controller_readonly.py` lê
`cgroup.controllers` e `cgroup.subtree_control` na raiz cgroup v2, nos
ancestrais do user manager e nas slices de sessão/aplicativos. Também usa
somente `systemctl --user list-units/show` para localizar, pelo matcher real
da fase 08, as unidades catalogadas ativas e contar seus pais diretos por
categoria fixa. A saída é agregada; nenhum nome, ID dinâmico, PID, caminho,
dispositivo, conteúdo bruto ou valor de ambiente é preservado.

O relatório
`log/info/021_diagnosticar_io_controller_20261223T142753_036337Z.txt` foi coletado com todas as leituras PASS. O ramo app tem
IO disponível e habilitado em `app.slice`, mas
`app-graphical.slice` e `app-interactive.slice` não o repassam aos
filhos. O ramo session interrompe a propagação em `session.slice`;
`session-graphical.slice` não recebe IO disponível. Os 13 cgroups de
unidades ativas tiveram pais verificados. O relatório não registra nomes,
IDs/PIDs, caminhos, dispositivos, conteúdo bruto ou ambiente e não altera
qualquer controlador, peso, unidade, cgroup ou política. CI e handoff
foram aprovados; o NEXT.sh foi consumido e removido após a revisão.

## CI e handoff do diagnóstico IO

O coletor 017 passou na CI #51355310052: 439 testes em Python 3.12 e 439
em Python 3.14, compileall e sintaxe Bash PASS. A correção de importação do
teste está documentada no estado consolidado. O handoff final na raiz executa
somente o coletor 017 e grava
`log/info/021_diagnosticar_io_controller_<timestamp>.txt`.

Atualize a branch `main` local e execute `./NEXT.sh` a
partir da raiz do repositório como usuário normal, sem sudo. Não execute o
coletor como root. O script valida o symlink `PROJETO` e a
localização do arquivo antes de executar. Após sincronizar o relatório em
`setup/log/info/`, não realize novas alterações até a revisão.
O coletor não habilita controladores, não altera IOWeight e não modifica
unidades, cgroups, catálogo ou políticas.


## Resultado da avaliação de I/O (23/12/2026)

A revisão documental da SPEC 2.09 concluiu que contabilidade e controle de
carga não são equivalentes. `IOAccounting=yes` habilita contabilidade
de bloco no cgroup v2, enquanto `IOWeight=300` define uma participação
relativa que só é aplicada quando existe um mecanismo compatível ativo
no dispositivo de backing.

O systemd documenta `IOAccounting=` desde a versão 230. O ajuste
também tem propagação implícita: ativa accounting para unidades contidas
na mesma slice, slices ancestrais e unidades contidas nelas. Por isso,
não equivale a um interruptor isolado para um único aplicativo; o alcance
na árvore do user manager deve ser medido antes de habilitá-lo. O overhead
específico ainda não foi medido.

O kernel documenta dois caminhos para enforcement proporcional:
- BFQ precisa estar ativo no dispositivo e compilado com
  `CONFIG_BFQ_GROUP_IOSCHED`.
- IOCost requer `CONFIG_BLK_CGROUP_IOCOST` e habilitação do dispositivo
  por `io.cost.qos` (`enable=1`); começa desabilitado por padrão.

No equipamento de referência, o controle efetivo de carga de I/O não está
disponível no caminho de armazenamento utilizado. Isso não é uma
limitação universal do projeto: `IOWeight=300` permanece na política
como intenção portátil para equipamentos compatíveis. A presença de
`io.weight` ou a aceitação da propriedade pelo systemd não deve ser
usada como prova de enforcement.

A próxima etapa será um diagnóstico read-only/sanitizado da capacidade
por dispositivo de backing, que diferenciará suporte ativo, mecanismo
disponível porém inativo, ausência de suporte, resultado desconhecido e
suporte parcial em sistemas multidispositivo/empilhados. Ele não trocará
scheduler nem ativará IOCost.

Uma etapa separada avaliará `IOAccounting=` em teste controlado,
incluindo a propagação implícita à árvore do user manager e o overhead.
Nenhuma configuração foi aplicada, nenhum controlador/cgroup foi alterado
e nenhum comando host está pendente.

Referências:
- https://www.freedesktop.org/software/systemd/man/latest/systemd.resource-control.html
- https://docs.kernel.org/admin-guide/cgroup-v2.html
- https://docs.kernel.org/block/bfq-iosched.html


## Diagnóstico read-only de capacidade proporcional de I/O

`tools/info/018_diagnosticar_capacidade_io_readonly.py` avalia os
dispositivos de backing dos filesystems montados. Combina mountinfo,
/sys/dev/block e a árvore sysfs para percorrer partições e dispositivos
empilhados; quando há Btrfs montado, consulta somente
`btrfs filesystem show --raw --mounted` para enumerar todos os dispositivos.
A configuração do kernel é lida somente para três opções allowlisted:
BFQ, BFQ group scheduling e IOCost.

Por dispositivo, compara o scheduler efetivamente ativo com as opções
compiladas e o estado `enable` de `io.cost.qos`. O resultado agregado
distingue `SUPPORTED`, `AVAILABLE_INACTIVE`, `UNSUPPORTED`,
`UNKNOWN` e `PARTIAL`. Topologia incompleta, loop/file-backed sem
resolução completa ou qualquer estado de dispositivo desconhecido impede
uma conclusão positiva global. O coletor não troca scheduler, não
configura IOCost, não escreve em cgroups e não altera políticas.

O relatório usa o prefixo
`022_capacidade_controle_io_<timestamp>.txt`. Grava somente contagens e
estados, sem nomes/major/minor de dispositivos, mountpoints, fontes,
UUIDs, labels, conteúdo de configuração ou saída bruta. O comando Btrfs
usado é somente de consulta. `RESULTADO_GLOBAL: PASS` significa coleta
estrutural completa, não que o enforcement esteja necessariamente ativo.
A propagação do controlador pelas slices permanece uma verificação
separada (coletor 017).


## CI e handoff do diagnóstico de capacidade de I/O

O coletor `tools/info/018_diagnosticar_capacidade_io_readonly.py` passou
na CI #51372319615: 456 testes em Python 3.12 e 456 em Python 3.14,
`compileall` e sintaxe Bash PASS. A primeira CI encontrou dois fixtures
sysfs incompletos; a correção está documentada no estado consolidado.

O `NEXT.sh` da raiz valida `PROJETO -> setup/` e executa somente o
coletor 018 com Python 3, como usuário normal. Atualize a branch `main`
e execute `./NEXT.sh` a partir da raiz do repositório, sem sudo. O
relatório será gravado como
`setup/log/info/022_capacidade_controle_io_<timestamp>.txt`.
Após sincronizar o relatório, não faça novos commits até sua revisão.
Nenhum scheduler, parâmetro IOCost, accounting, controlador, cgroup,
unidade, IOWeight, catálogo ou política é alterado.


## Análise do primeiro relatório do diagnóstico 018

O relatório 022 de 23/12/2026 13:04:42 local retornou
`backing_topology: INCOMPLETE`, capacidade `UNKNOWN` e
`RESULTADO_GLOBAL: REVIEW_REQUIRED`. Um dispositivo de backing foi
mapeado; BFQ e IOCost apareceram disponíveis/inativos, mas o agregado
não permite concluir o suporte global do hardware.

A revisão identificou dois problemas de diagnóstico: montagens lógicas
overlay/FUSE sem dispositivo de bloco direto podiam marcar a topologia
como incompleta mesmo quando o filesystem subjacente estava enumerado;
e o relatório era unido com separador literal `\\n`, ficando em uma só
linha. A correção passa a contar montagens lógicas separadamente, mantém
mounts locais desconhecidos como incompletos e registra apenas buckets
sanitizados por tipo de falha (mountinfo, Btrfs e sysfs/partição/slaves/
loop). A renderização usa newline real. IOCost com configuração do kernel
desconhecida retorna UNKNOWN, não AVAILABLE_INACTIVE.

A nova execução é necessária para validar a correção. Não alterar
scheduler, IOCost, IOAccounting, controladores, cgroups, IOWeight,
unidades, catálogo ou política.


## Segunda coleta do diagnóstico 018

A correção do coletor passou na CI #51378464753: 456 testes em Python
3.12 e 456 em Python 3.14, `compileall` e sintaxe Bash PASS. Ela conta
montagens lógicas overlay/FUSE separadamente, preserva mounts locais
desconhecidos como UNKNOWN, registra buckets sanitizados de falhas e
corrige a renderização para linhas reais.

O novo `NEXT.sh` na raiz executa somente
`tools/info/018_diagnosticar_capacidade_io_readonly.py`, sem sudo e
como usuário normal. Atualize a branch `main` e execute `./NEXT.sh`.
O relatório seguinte terá o prefixo
`022_capacidade_controle_io_<timestamp>.txt`, agora com contagens
agregadas que permitem localizar a classe de falha sem expor dados do
dispositivo. Não altere scheduler, IOCost, accounting, cgroups, unidades,
IOWeight, catálogo ou política. Após sincronizar o relatório, aguarde a
revisão antes de novos commits.

## Janela ampliada do coletor runtime (2026-12-24)

O coletor `tools/info/016_auditar_runtime_politica_apps_readonly.py` usa
uma janela-alvo fixa de 60 segundos entre snapshots cgroup. O relatório
registra `sample_target_seconds` e `sample_window_ms` (duração efetiva,
incluindo leitura dos snapshots). Os deltas de CPU, I/O, eventos de memória
e reclaim/refault cobrem a janela; memória corrente, swap corrente e
médias PSI são fotografias nos extremos. A consulta de unidades e OOMD
ocorre depois da janela e não é contínua. A coleta deve ocorrer durante uso
normal do desktop, sem carga artificial; continua sendo observação, não
benchmark nem prova de desempenho sustentado. A validação host desta versão
passou na CI #200 (471 testes em Python 3.12 e 3.14); a validação host depende do próximo handoff.

## Resultado da coleta runtime com janela de 60 segundos (2026-12-24)

O relatório `020_auditar_runtime_politica_apps_20261224T165439_050807Z.txt`
registrou `sample_target_seconds=60` e `sample_window_ms=60014`,
com `RESULTADO_GLOBAL: PASS`. As seis slices e três ancestrais do
system manager permaneceram alinhados; OOMD ficou EXPECTED (um monitor de
memória, nenhum de swap). Quatro scopes reconhecidos estavam ativos e um
estava em estado FAILED; duas scopes permaneceram não classificadas. O
relatório sanitizado não identifica nenhum desses três casos.

Nas 18 unidades ativas, `memory.current` e `cpu.stat` passaram;
`io.stat` ficou MISSING em 18/18, coerente com a propagação IO já
diagnosticada, sem significar ausência de I/O. Não houve eventos
`high`, `max`, `oom` ou `oom_kill`. `memory.events.low` e
contadores de reclaim/refault avançaram; contadores hierárquicos dos pais
incluem descendentes e não devem ser somados. PSI de memória permaneceu
em zero nas médias reportadas. Essa amostra não demonstra falha de política,
não é benchmark e não justifica alterar MemoryLow, IOWeight, controladores,
catálogo ou configuração host. A CI #203 passou com 471 testes em Python
3.12 e 471 em Python 3.14, além de `compileall` e sintaxe Bash.
O `NEXT.sh` consumido foi removido.

## Auditoria read-only de Dolphin/KIO

O coletor `tools/info/019_auditar_kio_dolphin_readonly.py` observa, por
60 segundos e em intervalos-alvo de um segundo, somente processos do usuário
atual cujo `/proc/PID/comm` seja exatamente `dolphin` ou `kioworker`.
Ele lê `comm`, `stat`, `cgroup` e `io`; não lê argumentos de linha de
comando, executável, ambiente ou caminhos da transferência. O relatório
`log/info/023_auditar_kio_dolphin_<timestamp>.txt` contém apenas buckets
fixos e contagens/deltas agregados, nunca PID, PPID, UID, nome de unidade,
caminho cgroup ou conteúdo bruto de `/proc`.

A ferramenta distingue Dolphin e worker externo, classifica os cgroups e
as unidades reconhecidas do Dolphin e calcula deltas por identidade interna
(PID + `starttime`). Não somar contadores dos dois papéis: `/proc/PID/io`
pode incluir filhos pelos quais o processo já aguardou. `rchar/wchar` são
bytes de chamadas read/write; `read_bytes/write_bytes` são bytes efetivos
de armazenamento. KIO local `file://` pode executar dentro do Dolphin e
não aparecer como worker externo. A ferramenta não inicia/controla
transferências: deve ser executada durante uma transferência normal já
iniciada pelo usuário. PASS global valida a enumeração de `/proc`, não
prova que uma transferência foi detectada nem que todos os contadores
foram lidos. A coleta host ainda depende de handoff separado.

A documentação da auditoria KIO/Dolphin passou na CI #208
(`51635307981`): 486 testes em Python 3.12 e 486 em Python 3.14,
`compileall` e sintaxe Bash PASS. Nenhuma coleta foi feita no host.
O handoff seguinte executará somente o coletor 019 e deverá ocorrer durante
transferência real já iniciada pelo usuário.



## Telemetria runtime por unidade — deltas de intervalo

A versão atual do coletor 016 faz duas varreduras de unidades allowlisted,
uma antes e outra depois da janela runtime. Os contadores cgroup por unidade
só são subtraídos quando o nome interno da unidade, o `ControlGroup` e o
`InvocationID` permanecem iguais. Unidades novas, encerradas ou recriadas
são contadas separadamente; quando a identidade não pode ser confirmada,
nenhum delta é calculado. O relatório mantém os estados de leitura por métrica
e nunca converte `MISSING`/falha em zero. `unit_sample_window_ms` registra
o envelope das duas varreduras, incluindo o custo das consultas; não é uma
janela perfeitamente simultânea por unidade.

Os deltas por unidade são cumulativos de cgroup e podem incluir descendentes.
Não devem ser somados aos deltas de slices/ancestrais nem interpretados como
enforcement de IOWeight. A consulta continua somente leitura e não altera
unidades, cgroups, controladores, catálogo ou políticas.

## Janela configurável do coletor runtime 016 (2026-12-24)

O coletor `tools/info/016_auditar_runtime_politica_apps_readonly.py` aceita
`--duration-seconds SECONDS`. O padrão passou a 300 segundos (cinco minutos);
o intervalo aceito é de 60 a 1800 segundos. A duração é validada antes de
qualquer consulta ao host. Sem argumento, a execução usa o padrão de cinco
minutos. O handoff deve passar explicitamente `--duration-seconds 300`.

O relatório mantém `sample_target_seconds`, `sample_window_ms` e
`unit_sample_window_ms`. A janela efetiva inclui o custo de leitura dos
snapshots cgroup; o envelope por unidade inclui as varreduras inicial/final
e suas consultas. Os deltas PSI `total_delta_usec` já fazem parte do
relatório e medem a diferença do contador cumulativo entre os extremos;
médias PSI continuam fotografias das médias móveis disponíveis no momento
de cada snapshot.

A coleta continua sendo uma comparação de dois extremos, não amostragem
contínua nem benchmark. As unidades e OOMD são consultados depois da janela.
Executar como usuário normal, durante uso comum e representativo do desktop;
não gerar carga artificial nem iniciar operações apenas para produzir
métricas. Nenhuma propriedade, unidade, cgroup, controlador, catálogo,
drop-in ou política é alterada. A CI #219 foi aprovada com 489 testes em Python 3.12 e 489 em Python
3.14, `compileall` e sintaxe Bash PASS. A validação host da nova duração foi concluída; veja os resultados registrados na seção seguinte. O handoff foi consumido e `NEXT.sh` foi removido.

## Resultado da coleta runtime com janela de cinco minutos (2026-12-24)

A coleta do coletor 016 foi concluída no relatório
`log/info/020_auditar_runtime_politica_apps_20261225T002219_012050Z.txt`.
O alvo foi 300 s, a janela efetiva 300.011 ms e o envelope das varreduras
de unidades 300.292 ms; o resultado global foi PASS. As seis slices e os
três ancestrais do system manager permaneceram alinhados. O OOMD ficou
EXPECTED, com um monitor de memória e nenhum de swap.

O `memory.current` do user manager caiu 5.033.734.144 bytes e o de
`app.slice` caiu 5.038.612.480 bytes. Os contadores de reclaim avançaram
5.141.764 páginas em `pgscan` e 5.045.527 em `pgsteal`; o
`workingset_refault_file` avançou 3.366.292 páginas. São contadores de
páginas e não foram convertidos em bytes. Houve +2.309 em
`memory.events.low` na hierarquia do user manager, mas nenhum evento
`high`, `max`, `oom` ou `oom_kill`. As médias PSI de memória
terminaram em 0,0; PSI CPU `some.avg300` terminou em 0,14 no user
manager e 0,10 em `app.slice`, com `full.avg300` em 0,0. Médias são
fotografias de janelas móveis, não medidas diretas de responsividade.

As varreduras de unidades passaram: 18 unidades ativas ao final, 17
pareadas pela mesma identidade/ControlGroup e uma unidade nova no bucket
graphical. `memory.current` e `cpu.stat` foram lidos em 18/18 unidades;
`io.stat` foi MISSING em 18/18, sem ser convertido em zero. Quatro scopes
continuaram não classificados e sem identidade; não há evidência para
generalizar regras no TOML.

A amostra confirma alinhamento e ausência de OOM, mas não mede latência da
interface nem prova ausência/presença de lentidão percebida. Não justifica
mudar MemoryLow, OOMD, IOWeight, IOAccounting, BFQ/IOCost ou o catálogo.
O relatório completo, as limitações e a interpretação dos contadores estão
em [004 — resultado da coleta runtime](stats/004_resultado_coleta_runtime_5min_2026-12-24.md).
O handoff foi consumido; `NEXT.sh` foi removido e não há ação host pendente.



## Avaliação observacional contínua de responsividade

O coletor tools/info/020_observar_responsividade_readonly.py complementa
a comparação de extremos do coletor 016. Ele amostra, por padrão durante
15 minutos a cada 10 segundos, as seis categorias fixas de slice do
user manager: ROOT, SESSION, APP, APP_GRAPHICAL, APP_INTERACTIVE e
SESSION_GRAPHICAL. A duração pode ser configurada entre 300 e 1800 segundos;
o intervalo, entre 5 e 30 segundos.

Cada amostra lê somente arquivos cgroup v2 allowlisted: memory.current,
memory.swap.current, memory.events e memory.events.local, memory.stat,
memory.pressure, cpu.stat, cpu.pressure, io.pressure e io.stat. Os arquivos
são abertos com a validação de caminho e descritores nofollow do coletor 016.
Os relatórios usam o prefixo 024_observar_responsividade_<timestamp>.txt e
contêm série temporal por grupo, estados de leitura e deltas entre amostras
consecutivas.

Durante a janela, o usuário pode registrar sua percepção no próprio
terminal com uma linha numérica seguida de Enter: 0 (normal), 1 (pequeno
atraso), 2 (lentidão perceptível) ou 3 (travamento severo). A linha q
encerra a janela antecipadamente. Somente o código, tempo transcorrido e
índice da última amostra são preservados; texto livre é descartado. Não há
captura global de teclado, enumeração de processos ou coleta de nomes
dinâmicos.

O coletor consulta propriedades/slices e OOMD antes e depois da janela,
sem alterar o estado do host. A série não é benchmark nem mede FPS, frame
time ou latência da interface. PSI avg10/avg300 são médias móveis; deltas
de PSI total, eventos, CPU, I/O e reclaim/refault são intervalos entre
amostras. memory.current/swap são fotografias; memory.stat permanece em
páginas. Métricas de pais e filhos podem se sobrepor e não devem ser somadas.
Estados MISSING/UNAVAILABLE/INVALID não são convertidos em zero.

A coleta deve ocorrer durante uso habitual e representativo do desktop,
sem gerar carga artificial nem iniciar operações apenas para produzir
métricas. COMPLETE indica que a janela e as verificações estruturais
terminaram; não significa que a experiência foi responsiva nem que uma
coincidência entre pressão e marcador prove causalidade. Nenhuma política,
catálogo, drop-in, unidade, cgroup, controlador ou peso é modificado.


A implementação inicial da observação contínua foi aprovada na CI #224
(https://github.com/RedHatDarrow/lixeira/actions/runs/51707217349):
501 testes em Python 3.12 e 501 em Python 3.14, compileall e sintaxe Bash
PASS. Esse resultado valida código e testes, não coleta host nem desempenho
do desktop. O handoff permanece separado e será publicado em commit isolado.


## Handoff host da observação de responsividade

O handoff read-only está publicado no NEXT.sh da raiz do repositório.
Após sincronizar o commit, execute-o a partir de uma sessão gráfica normal
com terminal interativo, sem sudo:

    ./NEXT.sh

O script valida o symlink PROJETO e chama somente o coletor 020 com janela
de 900 segundos e intervalo de 10 segundos. Use o desktop como de costume;
não crie carga artificial. No terminal do coletor, os marcadores são:
0 normal, 1 pequeno atraso, 2 lentidão perceptível, 3 travamento severo;
q encerra cedo. Digite o código seguido de Enter. Texto livre não é salvo.

O resultado será gravado em log/info/ com prefixo
024_observar_responsividade_. O resultado parcial será identificado como
STOPPED_EARLY. Retorne o arquivo 024 para revisão. O handoff aguarda a
execução; não há alterações de política nem configuração no host.


## Análise do relatório 024 e próxima localização de PSI I/O

O relatório 024, coletado por 900.014 ms com 91 ciclos e 546 linhas,
terminou COMPLETE. Pré/pós-política ficaram ALIGNED e OOMD EXPECTED.
Nenhum marcador subjetivo foi registrado. As medianas de io.pressure
avg10 foram 95,13% some/full em app-interactive, 92,49%/91,51% em
session, 85,58%/81,72% na raiz e 81,14%/77,72% em app.slice.
app-graphical e session-graphical ficaram próximas de zero. PSI CPU e
memória foram pequenas; eventos high/max/OOM/oom_kill não avançaram.
Isso sinaliza espera de I/O nos escopos amostrados, mas não identifica
processo, operação, dispositivo nem prova atraso percebido, pois não houve
marcador subjetivo.

O próximo diagnóstico é o coletor
tools/info/021_diagnosticar_psi_io_unidades_readonly.py. Ele compara PSI
global em /proc/pressure, PSI de I/O nas seis slices e PSI de I/O nos
cgroups das unidades ativas já catalogadas. O relatório agrega por
SERVICE/SCOPE e grupo fixo, com contagens, medianas, P95, máximos e
disponibilidade. Nomes de unidade, InvocationID e ControlGroup só existem
em memória para validação/pareamento; não aparecem no relatório. Cgroups
duplicados por aliases são deduplicados por tipo e conflitos de grupo vão
para OTHER. Métricas hierárquicas ou sobrepostas não devem ser somadas.

Duração padrão de 600 s e intervalo de 10 s, com limites de 300–900 s
e 5–30 s. O usuário poderá registrar 0–3 ou q; texto livre não é salvo.
PSI full de CPU é NOT_APPLICABLE. O coletor não modifica políticas,
cgroups, unidades, pesos, controladores, scheduler ou workloads.


## Handoff host do diagnóstico PSI de I/O

A CI #228 aprovou o coletor 021 e sua suíte: 513 testes em Python 3.12
e 513 em Python 3.14, compileall e sintaxe Bash PASS. Essa CI valida código
e testes, não coleta nem mede o estado do host.

O handoff é publicado no NEXT.sh da raiz. Após sincronizar a branch main,
execute na sessão gráfica normal, em terminal interativo, sem sudo:

    ./NEXT.sh

O script valida o symlink PROJETO e chama somente o coletor
021_diagnosticar_psi_io_unidades_readonly.py com duração de 600 segundos e
intervalo de 10 segundos. Use o desktop normalmente; não gere carga
artificial nem inicie operações apenas para produzir métricas.

Os marcadores opcionais são 0 normal, 1 pequeno atraso, 2 lentidão
perceptível, 3 travamento severo; q encerra cedo. Digite o código seguido
de Enter. Texto livre não é preservado. O relatório esperado é
log/info/025_diagnosticar_psi_io_unidades_<timestamp>.txt. Retorne esse
arquivo para análise. Enquanto a coleta aguarda execução e retorno, não
haverá novos commits.


## Estado incremental da auditoria Ghostty/Firefox — 2026-12-28

A coleta host registrada em `docs/stats/014_resultado_auditoria_ghostty_firefox.md` encontrou cinco scopes Ghostty com o prefixo transitório `app-ghostty-surface-transient-`. Esse prefixo foi adicionado ao grupo `interactive`; o catálogo passa a ter seis regras de scope e 14 drop-ins desejados (incluindo a regra Kando já existente). A instalação inicial de 13 drop-ins permanece como evidência histórica. O novo plano identity-v3 deve ser exatamente `CREATE=1, KEEP=13, UPDATE=1, REMOVE=0`. A instalação só poderá ocorrer após o preflight e os gates do coletor 015; depois, Ghostty precisa ser fechado e reaberto para novas instâncias receberem a política. Firefox teve zero unidades allowlisted na fotografia e permanece sem regra.


## Correção da primeira CI do preflight incremental — 2026-12-28

A primeira CI após o cadastro do prefixo Ghostty identificou uma única falha em `test_info_collector_014`: a fixture de `render_report` ainda usava as contagens históricas 4 CREATE/9 KEEP, embora o contrato incremental fosse 1 CREATE/13 KEEP/UPDATE=1/REMOVE=0. As duas frases interpretativas do coletor 014 também foram atualizadas. Nenhum código de instalação, catálogo, matcher ou estado do host foi alterado nesta correção. O resultado da nova CI será registrado antes do handoff final.


## Correção do renderer e ordenação da pendência — 2026-12-28

A revisão posterior à CI aprovada de 193f3a02 encontrou duas strings adjacentes sem vírgula no renderer 014; Python as concatenava em uma linha. As vírgulas foram acrescentadas e o teste agora verifica que cada item interpretativo é uma linha separada. A pendência de instalação foi recolocada na sequência da seção 16.1 da SPEC. Nenhuma alteração host/política foi executada.


## Handoff host — sincronização incremental Ghostty (2026-12-28)

A CI #237 aprovou a base (513 testes em Python 3.12 e 513 em Python 3.14, compileall e Bash PASS). O último commit da etapa publica `NEXT.sh`. Execute `./NEXT.sh` na raiz do clone, como usuário normal, em terminal interativo diferente do Ghostty (por exemplo, Kitty). O script executa primeiro o preflight read-only 014; exige o plano incremental `CREATE=1/KEEP=13/UPDATE=1/REMOVE=0`. Só então chama o instalador 015, que repete os gates identity-v3 e executa a sincronização uma vez. Se algum gate falhar, a execução para. Depois de instalação PASS, feche/reabra todas as janelas do Ghostty manualmente, mantenha o Firefox aberto se possível e confirme no terminal para executar o coletor read-only 012. Retorne os relatórios 018, 019 e 013. O script não controla processos; não feche o terminal que o executa. Nenhum commit adicional deve ser publicado até a análise desses relatórios.


## Auditoria read-only de processos Firefox

`tools/info/022_auditar_firefox_proc_cgroups_readonly.py` correlaciona processos do usuário atual cujo `/proc/PID/comm` seja exatamente `firefox` ou `firefox-bin` com o cgroup v2. A coleta pontual lê somente `comm`, `stat` e `cgroup`, valida PID/starttime antes/depois e mantém nomes exatos de unidades somente em memória. O relatório 026 contém apenas contagens e buckets fixos. A unidade associada aparece temporariamente no terminal local, sem PID ou caminho de cgroup, nunca no relatório. Não lê cmdline, environ, executáveis, perfil ou histórico e não altera processos, unidades, cgroups, catálogo ou política.


## Resultado da auditoria Firefox por /proc

As duas fotografias 026 encontraram um processo Firefox em `app-graphical.slice`, associado a um serviço da família Firefox já coberta pelo drop-in genérico `app-.service.d` do grupo `graphical`. Os relatórios não persistem o identificador completo da unidade nem distinguem os dois templates Firefox conhecidos. Não foi adicionada regra explícita ao catálogo; a evidência e seus limites estão em `docs/stats/020_resultado_auditoria_firefox_proc.md`. O `NEXT.sh` foi consumido e removido.


## Auditoria read-only de scopes não classificados

`tools/info/023_auditar_scopes_process_cgroups_readonly.py` investiga scopes ativos do user manager que não correspondem à allowlist atual. A correlação não usa semelhança de nomes: consulta `Id`, `ActiveState`, `ControlGroup`, `Slice` e `ManagedOOMPreference` de cada scope candidato e compara o caminho com o cgroup unificado observado em `/proc`. A associação aceita o cgroup exato ou um descendente; caminhos duplicados, fora da árvore do usuário ou inconsistentes ficam sem atribuição.

Para processos associados, o coletor lê `stat` e `cgroup`, o alvo do symlink `/proc/PID/exe` duas vezes e a assinatura de modo em `/proc/PID/cmdline` duas vezes. A linha de comando é lida de forma minimizada: argv[0] é descartado byte a byte sem ser armazenado, somente argv[1] é comparado com o token fixo `--background-update`, e um único byte adicional verifica se há argumentos extras. Nenhum caminho, argumento ou conteúdo bruto é mantido ou persistido. A classificação exige estabilidade do PID/starttime, do cgroup, do alvo executável e do resultado do sinal de modo. O coletor não abre o executável nem lê `comm`, environ, PPID, conteúdo de arquivos do usuário, perfil ou histórico.

O relatório `027_auditar_scopes_process_cgroups_<timestamp>.txt` continua autossuficiente e registra, por candidato, ordinal, família/prefixo fixos, estado da consulta, Slice/OOM categorizados, quantidade de processos, origem executável e `appmanager_background_update_mode` em buckets fixos. As categorias de origem continuam `APPIMAGE_UPDATE_TOOL`, `APPMANAGER_APPIMAGE_MOUNT`, `APPIMAGE_MOUNT`, `APPIMAGE_FILE`, `OTHER`, `UNAVAILABLE`, `UNVERIFIED` e `INVALID`. O novo modo só retorna YES quando a assinatura possui exatamente dois argumentos e o segundo é `--background-update`, conforme a implementação upstream do AppManager; argv bruto nunca é gravado. YES comprova apenas que o daemon foi iniciado nesse modo, não que havia download/instalação ativo: o daemon pode aguardar o intervalo ou operar em modo de notificação. `APPIMAGE_UPDATE_TOOL` continua sendo uma allowlist de binários externos, portanto sua ausência não exclui o daemon interno do AppManager. Caminhos, basenames, nomes dinâmicos de unidades, PIDs, starttimes, argumentos e saída bruta não são gravados. Não é necessário copiar saída de terminal.

A associação continua sendo evidência pontual de localização no cgroup, não de função do processo. A categoria app-prefix compara a política atual com graphical/none, sem afirmar que a regra genérica de scopes já esteja instalada. Não acrescentar padrões ao TOML sem identificar a finalidade e revisar a preservação das políticas atuais.

## Resultado do relatório 027 — 29/12/2026

A fotografia de 23:50:24 UTC registrou 9 scopes enumerados, 4 reconhecidos e 4 candidatos desconhecidos; as quatro consultas de propriedades passaram, sem falha de consulta, cgroup inválido, caminho duplicado ou falha de leitura de /proc. Os quatro candidatos tiveram processos associados (cinco associações no total): `DESKTOP_PLUS`/prefixo APP em bucket de Slice OTHER (1 processo), `APP_OTHER`/prefixo APP em APP (1), `TMUX_SPAWN`/SESSION (2) e `APP_MANAGER_FUSE_RUNTIME`/APP (1). Todos os quatro tinham preferência OOM `NONE`.

Os dois candidatos com prefixo `app-*` estavam fora de `app-graphical.slice`: Desktop Plus estava em Slice OTHER e o candidato genérico em `app.slice`. Nenhum dos dois tinha política gráfica comprovada. A prova temporária 002 voltou a ser bloqueada por `EXISTING_APP_SCOPE_WOULD_CHANGE` antes de qualquer criação, scope temporário ou `daemon-reload`. Portanto, a regra genérica `app-.scope` permanece suspensa e o TOML não deve mudar por inferência.

## Handoff host — classificação da origem executável

A coleta 027 de 30/12/2026 01:32 UTC foi analisada. A extensão para reconhecer o daemon próprio do AppManager passou na CI #306 (execução 52657336763): 570 testes aprovados em Python 3.12 e 570 em Python 3.14, compileall e sintaxe Bash PASS. O handoff read-only será publicado em NEXT.sh como commit isolado final após a validação documental; execute-o somente depois de sincronizar esse commit. Não é necessário fechar AppManager, o daemon, Desktop Plus ou processos auxiliares.

Não execute a prova mutável `tools/maintenance/002_validar_dropin_app_scope.py` nesta investigação. A nova coleta deve apenas identificar o modo daemon associado aos scopes anônimos; não autoriza inferir que uma atualização estava ativa, alterar catálogo/política ou relaxar o gate de preservação. O NEXT.sh final chamará exclusivamente o coletor 023, como usuário normal e sem sudo.


## Correção do preflight do NEXT.sh — symlink PROJETO

A árvore Git versiona `PROJETO` como symlink com alvo literal `setup` (sem barra final). O NEXT.sh não deve comparar a string retornada por `readlink` com uma grafia fixa. A validação correta resolve `PROJETO` e `setup/` com `realpath -e` e compara os caminhos canônicos, mantendo a exigência de que `PROJETO` seja symlink e `setup/` seja um diretório real, não symlink. A primeira tentativa de execução foi interrompida no preflight, antes de executar o coletor; nenhum estado do host foi alterado.


## Prova temporária de drop-ins em scopes — systemd 262

A ferramenta tools/maintenance/002_validar_dropin_app_scope.py é uma prova temporária e controlada, não um coletor read-only. Ela verifica se o diretório genérico app-.scope.d é carregado para scopes transitórios app-* e se o drop-in mais específico de um prefixo interativo prevalece.

A ferramenta exige usuário normal, terminal TTY, systemd major 262, user manager ativo, slices de destino carregadas e ~/.config/systemd/user presente no unit search path. Antes de qualquer escrita, captura em memória as propriedades das unidades app-*.scope ativas. Se uma unidade existente puder ser afetada sem um drop-in específico, a prova é bloqueada. Depois do daemon-reload, verifica que Slice e ManagedOOMPreference dessas unidades não mudaram.

Após confirmação literal TESTAR SCOPES APP, cria somente dois drop-ins temporários: regra graphical em app-.scope.d e override interactive em app-scopeprobe-interactive-.scope.d. Em seguida inicia três comandos sleep em scopes temporários: app-* padrão, app-* com exceção interactive e controle com nome fora de app-. Consulta DropInPaths, Slice e ManagedOOMPreference efetivos.

A limpeza para somente os scopes gerados pela própria ferramenta, remove arquivos apenas se device/inode continuam iguais aos objetos criados e remove diretórios somente quando foram criados pela ferramenta e continuam vazios. Executa daemon-reload após a limpeza e compara novamente as propriedades das unidades app-* que já existiam. Se não puder confirmar a parada/limpeza/preservação, marca FAIL e preserva objetos que não pode remover com segurança.

O relatório agregado esperado é log/info/028_validar_dropin_generico_app_scope_<timestamp>.txt. Não registra nomes de unidades, PIDs, caminhos, saída de comandos, ambiente ou credenciais. A execução não altera app-policy.toml, drop-ins persistentes, o código de produção ou aplicativos existentes. Pode executar daemon-reload do user manager e iniciar/parar apenas scopes transitórios próprios. O handoff host deve ser publicado por NEXT.sh somente após a CI.


## Correção do preflight da prova app-.scope

Os relatórios 028 registraram uma tentativa sem TTY e outra com comando obrigatório ausente. A ferramenta agora lê a versão via `systemctl --version`, sem exigir o binário `systemd` no PATH. Exige os clientes `systemctl`, `systemd-run`, `systemd-analyze` e `sleep`, identificando individualmente o que faltar. TTY de stdin e stdout são verificados separadamente.

Quando o preflight bloqueia antes de criar artefatos, a limpeza aparece como NOT_REQUIRED, e não PASS. Nenhuma das duas tentativas anteriores alterou o host; a regra app-.scope ainda não foi validada.


## Análise da coleta de 30/12/2026 01:32 UTC — daemon do AppManager

A fotografia registrou 9 scopes, 4 reconhecidos e 4 candidatos desconhecidos, com quatro consultas bem-sucedidas e cinco associações de processos sem falhas de leitura, identidade ou cgroup. Os candidatos DESKTOP_PLUS/APP e APP_OTHER/APP estavam fora de app-graphical.slice: um em Slice OTHER e o outro em app.slice; ambos tinham OOM NONE e uma associação cada com origem APPIMAGE_MOUNT. O candidato APP_MANAGER_FUSE_RUNTIME tinha um processo OTHER. Nenhum processo correspondia aos basenames externos AppImageUpdate/appimageupdatetool.

A ausência desses dois binários não descartava o atualizador do AppManager. O código upstream escreve um autostart cujo Exec termina em --background-update, chama spawn_daemon() com essa mesma invocação e trata a opção localmente para iniciar run_daemon(). O daemon verifica em intervalos, após reconexão de rede e retorno da suspensão; quando auto-update-apps está habilitado chama update_all(), caso contrário apenas consulta atualizações e notifica. Fontes: [autostart e spawn](https://github.com/kem-a/AppManager/blob/727d2419c1b5960a67cec110bc73712173f6211f/src/core/background_update_service.vala#L52-L130), [assinatura exata](https://github.com/kem-a/AppManager/blob/727d2419c1b5960a67cec110bc73712173f6211f/src/core/background_update_service.vala#L144-L149), [modo de atualização](https://github.com/kem-a/AppManager/blob/727d2419c1b5960a67cec110bc73712173f6211f/src/core/background_update_service.vala#L238-L309), [entrada do daemon](https://github.com/kem-a/AppManager/blob/727d2419c1b5960a67cec110bc73712173f6211f/src/application.vala#L125-L135).

A extensão do coletor compara apenas a assinatura exata de dois argumentos e nunca persiste argv. Um match confirma que o daemon foi iniciado nesse modo na fotografia, mas não que houvesse download/instalação ativa. Nenhum TOML, drop-in ou política será alterado nesta investigação.


## AppManager — scope específico do daemon de atualização

A coleta `027_auditar_scopes_process_cgroups_20261230T020530_345769Z.txt` confirmou o daemon em segundo plano no candidato anônimo 02: a assinatura minimizada do modo daemon retornou YES, a origem foi APPIMAGE_MOUNT e a política efetiva observada era `app.slice`/`none`. Os demais candidatos não corresponderam ao modo daemon. A associação permaneceu estável e o relatório terminou em PASS.

O código upstream do AppManager cria o arquivo de autostart `com.github.AppManager.desktop`. O systemd documenta a convenção XDG `app-<AppID>-<RANDOM>.scope`; o desktop ID determina AppID `com.github.AppManager`. Portanto, o catálogo recebe somente o prefixo específico `app-com.github.AppManager-.scope`, no grupo padrão `graphical`. A regra não alcança o Desktop Plus (`app-desktop\\x2dplus-*`), o runtime `uruntime-fuse-AppManager-*` nem qualquer outro `app-*.scope`. O padrão genérico `app-.scope` continua inativo.

O auditor 012 também passa a reconhecer essa família e a comparar a política efetiva com o catálogo. O próximo handoff executará, em ordem, `sync --dry-run`, a transação `sync --install` e o auditor 012. O instalador da fase 08 preserva objetos não gerenciados, usa journal identity-v3 e valida a política de unidades já carregadas; scopes que já estavam carregados podem permanecer temporariamente na Slice antiga até a próxima inicialização. Não encerrar nem reiniciar o AppManager automaticamente. Envie somente o relatório sanitizado `013_auditar_scopes_transitorios_<timestamp>.txt`.


### Correção da CI #310 e aprovação #311

A primeira CI da inclusão AppManager falhou em dois testes nos dois runtimes. O fixture de auditoria tinha separadores de linha Python duplamente escapados; o fixture agora produz cinco linhas de propriedades reais. O preflight 014 também mantinha os totais históricos do catálogo; suas expectativas foram atualizadas para 12 aplicações, 7 regras de scope e 15 drop-ins desejados. A CI #311 (execução 52661405596) aprovou as correções: 571 testes em Python 3.12 e 571 em Python 3.14, compileall e sintaxe Bash PASS.


## Handoff host — instalação específica do AppManager

O NEXT.sh isolado executará, como usuário normal, `08_app_policy.py sync --dry-run`; somente se o preflight terminar com sucesso, `sync --install`; e, após sucesso da transação, `012_auditar_scopes_transitorios_readonly.py`. Um conflito de identidade ou destino não gerenciado bloqueia a instalação. O auditor gera `log/info/013_auditar_scopes_transitorios_<timestamp>.txt`; envie somente esse relatório.

O sync poderá executar `daemon-reload` do user manager. Não encerra nem reinicia AppManager. Como o daemon já está ativo, a unidade antiga pode permanecer temporariamente em `app.slice` até ser criada novamente; o auditor registrará a política efetiva e o alinhamento. Não é preciso fechar o AppManager nesta etapa. Desktop Plus, TMUX e o runtime FUSE do AppManager permanecem inalterados; `app-.scope` global continua inativa.


## Regra genérica de scopes app-* — estado após a prova host 028

A prova temporária app-.scope foi concluída em 30/12/2026 com resultado global PASS no user manager systemd do host. O relatório 028 confirma carregamento do drop-in genérico, política gráfica/none, precedência das exceções interativas, exclusão de unidades fora de app-, tratamento de nome escapado, preservação dos scopes app-* ativos e do drop-in OOMD da fase 06, além de limpeza e segundo daemon-reload aprovados.

A implementação de produção usa dois defaults paralelos: app-.service.d/10-cachyos-app-defaults.conf e app-.scope.d/10-cachyos-app-defaults.conf. O catálogo mantém quatro exceções explícitas de scope: Dolphin, Ghostty, Kando e Kitty. AppManager, Chromium e Vivaldi usam o default graphical; uruntime-* e tmux-spawn-* continuam fora do prefixo app-. Kando permanece app-interactive.slice/avoid. O antigo 20-session-graphical.conf do Kando já foi removido na migração identity-v3 da fase 08 e não deve ser recriado.

A sincronização ainda não foi aplicada ao host. O preflight 014 e o instalador guardado 015 exigem 12 aplicações, quatro regras específicas, 13 drop-ins desejados e o plano exato CREATE=1/KEEP=12/UPDATE=1/REMOVE=2. A remoção no host corresponde somente às regras explícitas gráficas Chromium e Vivaldi; a regra AppManager não constava do manifesto instalado. NEXT.sh permanece ausente até a CI completa aprovar esta preparação.


## Integração entre generic_scope e auditoria de identidade

A CI #342 (execução 52787364581) identificou que o auditor 012 passou a classificar scopes app-* sem padrão específico como generic_scope, mas o coletor 023 ainda interpretava qualquer família reconhecida pelo 012 como identidade funcional allowlisted. Isso era incorreto: generic_scope indica somente que a política graphical padrão se aplica, não qual aplicativo criou a unidade.

O coletor 023 continua tratando generic_scope como candidato sem identidade e faz correlação read-only com processos/cgroups. Isso preserva sua função investigativa e não contradiz DEFAULT_SCOPE nos auditores de política. A fixture do relatório 014 foi alinhada à interpretação atual de quatro exceções explícitas mais o fallback gráfico.


## Handoff final — instalação genérica app-*.scope

A CI #343 (execução 52788265645) aprovou 589 testes em Python 3.12 e 589 em Python 3.14, compileall e sintaxe Bash. O NEXT.sh foi publicado como commit isolado final: valida o symlink PROJETO, usuário normal, terminal e ferramentas; executa o preflight read-only 014, o instalador guardado 015 e a auditoria read-only 012. Não chama sudo/Polkit, não pede frase de confirmação e não encerra/reinicia aplicativos. A instalação no host ainda depende da execução manual do NEXT.sh pelo usuário.

O plano exigido é CREATE=1, KEEP=12, UPDATE=1 e REMOVE=2, com 13 drop-ins gerenciados ao final. Os relatórios esperados são 018_fase09_preflight_catalogo_scopes_*, 019_fase09_instalacao_catalogo_scopes_* e 013_auditar_scopes_transitorios_*. Unidades já carregadas antes da sincronização não são movidas retroativamente; leia a auditoria antes de decidir se alguma aplicação precisa ser recriada naturalmente.

## Resultado da instalação genérica de app-*.scope

A instalação host foi concluída em 30/12/2026: preflight PASS, plano CREATE=1/KEEP=12/UPDATE=1/REMOVE=2, journal identity-v3 COMMITTED, daemon-reload confirmado e 13 drop-ins EXACT. A auditoria 013 terminou PASS. Não houve avisos de unidades carregadas que exigissem reinício e nenhum aplicativo foi encerrado/reiniciado.

Dois scopes foram classificados como `generic_scope` e alinhados em `app-graphical.slice`/OOM `none`. Outros dois scopes continuam sem família conhecida; `scope_unclassified_total=2` não inclui os genéricos. Contagem zero de outra família é somente ausência de match naquela fotografia.

Próxima etapa: executar, via novo NEXT.sh isolado, somente `tools/info/023_auditar_scopes_process_cgroups_readonly.py`, para investigar identidade/cgroups sem alterar política. Não repetir a instalação nem a prova mutável 002.


## Próxima auditoria de identidade de scopes

A instalação genérica foi concluída; não repetir sync/install. A auditoria 012 encontrou dois scopes generic_scope (fallback graphical/none) e outros dois sem família conhecida. Para investigar a identidade sem inferir aplicativos, o próximo passo é o coletor read-only 023, que correlaciona ControlGroup e processos/cgroups e grava somente categorias/contagens sanitizadas no relatório 027. A CI da preparação foi aprovada e o NEXT.sh final foi publicado como último commit do handoff. Depois de sincronizá-lo, execute `./NEXT.sh` como usuário normal em terminal interativo; ele chama exclusivamente o coletor 023 e produz o relatório sanitizado 027. Não repetir a instalação, a prova 002 ou qualquer ação de controle.


O handoff final está registrado em `docs/stats/076_handoff_auditoria_identidade_scopes_023.md`. Não realizar novos commits até o relatório 027 ser analisado.


## Auditoria de identidade pós-instalação — 30/12/2026

O relatório 027 terminou PASS: cinco scopes candidatos consultados e nove associações com processos/cgroups, sem falhas. Desktop Plus e o daemon AppManager background, ambos no prefixo `app-`, agora estão em `app-graphical.slice`/none. O daemon foi identificado pelo marcador de modo `--background-update` no candidato APP_OTHER; o padrão específico `app-com.github.AppManager-` não foi observado e não é necessário, pois o default genérico já atende a política. O runtime FUSE continua em app.slice, TMUX em session.slice e um candidato OTHER permanece sem identidade; nenhuma regra foi inferida para eles.

## Próxima avaliação de responsividade

A próxima etapa é o coletor read-only 020, com janela de 900 segundos e intervalo de 10 segundos, durante uso habitual e sem carga artificial. Ele observa PSI CPU/memória, eventos de memória, reclaim/refault, swap, métricas cgroup e alinhamento da política antes/depois. Os marcadores numéricos 0–3 são percepção global do desktop; não identificam a aplicação causadora nem medem FPS/frame time. I/O continua fora de qualquer proposta de alteração enquanto não houver balanceamento proporcional ativo.


## Handoff de observação de responsividade pós-regra genérica

A CI da preparação (52794360358) passou em Python 3.12/3.14 com 589 testes por runtime, `compileall` e sintaxe Bash PASS. O NEXT.sh final chama somente `020_observar_responsividade_readonly.py` com 900 segundos/10 segundos. Após sincronizar o commit, execute `./NEXT.sh` como usuário normal em terminal interativo. Use o desktop normalmente, sem carga artificial. Os marcadores 0–3 são voluntários e representam percepção global; `q` encerra cedo. Relatório esperado: `024_observar_responsividade_<timestamp>.txt`. Não fazer commits enquanto aguarda esse relatório.
