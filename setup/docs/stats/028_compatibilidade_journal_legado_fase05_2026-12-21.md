# Registro de andamento 028 — compatibilidade segura do journal Bash legado da fase 05

**Data:** 21/12/2026  
**Branch:** `main`  
**HEAD-base:** `ad86f41e93a8cd5fd48c9211ede77b5d26fbc223`  
**Estado da CI:** pendente neste commit  
**Validação host da compatibilidade:** pendente

## Evidência usada

Os relatórios mais recentes de `tools/info/008_diagnosticar_fase05.py` mostram:

- `log/info/006_fase05_diagnostico_somente_leitura_20261221T233532_459799Z.txt`: 143 testes, quatro erros de teste; journal classificado como `LEGACY_FORMAT_2_VALID_COMMITTED`.
- `log/info/006_fase05_diagnostico_somente_leitura_20261221T233843_195194Z.txt`: 143 testes aprovados; journal novamente `LEGACY_FORMAT_2_VALID_COMMITTED`.
- Em ambas as coletas, `--status` e `--dry-run` falharam com `ROOT_JOURNAL_INVALID`. Não houve escrita persistente/runtime, ação Udev, controle zram, Polkit, instalação ou rollback.

A origem histórica foi confirmada no Bash pré-migração: o mesmo destino era gravado como texto com `FORMAT=2`, estado `PREPARED/COMMITTED`, flags `SYSCTL_CREATED`/`UDEV_CREATED`, hashes dos payloads, sete valores `BEFORE_*` e sete `TARGET_*`. A implementação Python atual esperava JSON. Esta é uma incompatibilidade real de formato, não evidência de journal corrompido.

## Compatibilidade implementada

`src/05_memory_sysctl.py` agora tem um leitor de transição para o formato Bash:

- reconhece apenas o cabeçalho exato `FORMAT=2`;
- exige o conjunto exato dos 20 campos, sem duplicatas ou campos vazios;
- aceita somente estado `COMMITTED` ou `PREPARED` e flags CREATE/KEEP válidas;
- valida todos os sete valores baseline como números e os sete targets contra a política atual;
- compara ambos os SHA-256 do journal com os payloads atuais, byte a byte;
- só permite que o plano seja `KEEP_LEGACY_COMMITTED` se os dois arquivos alvo estiverem presentes, regulares, exatos e com owner/mode root:root/0644;
- `--status` e `--dry-run` podem validar o estado legado; `--install` trata o estado como no-op, sem reescrever configuração ou converter journal.

O formato legado não guarda device/inode. Por essa razão, `--rollback` detecta a estrutura legada e recusa a operação antes de invocar Polkit ou o helper root. O journal e os arquivos existentes são preservados. Um journal PREPARED, inválido, com hash de política diferente ou com qualquer alvo ausente/divergente continua falhando fechado.

O helper root e o formato JSON atual não foram enfraquecidos; a compatibilidade fica no processo sem privilégio e não cria uma identidade inode fictícia. A SPEC foi atualizada para 1.29 porque essa é uma decisão explícita do contrato de transição e de rollback.

## Testes adicionados

Foram adicionados testes para parser COMMITTED, flags KEEP, hash/payload divergente, campos/targets inválidos, aceitação do plano somente com os dois arquivos exatos, recusa de PREPARED, status sem conversão, rollback bloqueado antes do helper e install no-op sem elevação.

## Segurança e efeitos no host

Nenhum comando foi executado no host nesta etapa. Nenhum journal real foi lido ou escrito pela implementação nova durante o desenvolvimento. Não houve `--install`, `--rollback`, Polkit, sysctl write, `sysctl --system`, Udev reload/trigger, alteração zram ou reboot.

## Próxima etapa

Aguardar CI PASS. Depois de sincronizar `main`, executar `bash NEXT.sh` como usuário normal para repetir a suíte, `--status` e `--dry-run` no CachyOS. Espera-se que o journal COMMITTED seja aceito sem conversão e os modos somente leitura validem os arquivos e política reais. Só então decidir o encerramento da fase 05.

A fase 07 continua bloqueada até a nova validação host PASS.

---

**Fim do registro 028.**
