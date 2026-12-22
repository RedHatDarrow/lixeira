# Registro de andamento 033 — correção do ambiente systemd do coletor 009

**Data:** 22/12/2026 (UTC)
**Branch-base:** main  
**HEAD-base:** 6de1a7358362e05e886922198dd44d6d0bd9a0cb
**Resultado host:** nova coleta pendente

## 1. Revisão da primeira auditoria da fase 07

O relatório `log/info/007_fase07_auditoria_somente_leitura_20261222T001437_315627Z.txt` registra compilação, sintaxe Bash, catálogo e 172 testes aprovados. O resultado global foi FAIL porque o dry-run legado retornou `USER_MANAGER_UNAVAILABLE` e as consultas de runtime, cgroup e OOMD ficaram `UNAVAILABLE`.

A releitura integral do relatório também confirma:
- os três drop-ins da fase 07 estavam com conteúdo EXATO;
- o manifesto estava em `VALID_COMMITTED`, não ausente;
- os drop-ins do serviço e scope Kando estavam EXATOS, e o override legado estava ausente;
- o manifesto legado não registra device/inode. Essa limitação permanece e continua impedindo qualquer rollback seguro baseado apenas em conteúdo.

O relatório é preservado como evidência histórica. Seu resultado não deve ser usado isoladamente como prova de que o user manager do host estava indisponível.

## 2. Causa provável identificada no coletor

A função `minimal_environment()` do coletor 009 remove deliberadamente o ambiente herdado, mas não fornecia `XDG_RUNTIME_DIR` nem `DBUS_SESSION_BUS_ADDRESS`. O mesmo ambiente era passado a `systemctl --user` e ao `--dry-run` Bash legado. Assim, o cliente não recebia os dados necessários para localizar o barramento D-Bus do gerenciador systemd do usuário.

A omissão é um defeito concreto do coletor e torna inconclusivas as falhas de conexão da primeira coleta. A confirmação do estado real do gerenciador depende de uma nova execução corrigida no CachyOS.

## 3. Correção implementada

- `minimal_environment()` passa a receber o UID explicitamente.
- Define `XDG_RUNTIME_DIR=/run/user/<uid>`.
- Define `DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/<uid>/bus`.
- Mantém o ambiente allowlist mínimo; não copia variáveis arbitrárias do processo e não registra os caminhos/valores no relatório.
- A chamada em `collect()` fornece o UID real do processo normal que executa o coletor.

Nenhuma política, payload, drop-in, manifesto ou modo do instalador foi alterado.

## 4. Teste de regressão

Foi adicionado um teste que verifica os dois valores derivados do UID e a composição exata do ambiente allowlist. O teste também garante que `DISPLAY` e `WAYLAND_DISPLAY` não sejam herdados. A suíte completa e o GitHub Actions serão executados após o commit de preparação.

## 5. Segurança e escopo

A alteração só corrige o ambiente dos subprocessos. Continuam valendo os limites do coletor: usuário normal, stdin fechado, timeouts, vetores argv, `shell=False`, stdout/stderr não publicados e escrita apenas do relatório sanitizado. O Bash legado só é chamado em `--dry-run` depois do preflight privado existente.

Não houve execução de `--install`, `--rollback`, Polkit, sudo, daemon-reload, restart, set-property, alteração de cgroup, escrita persistente ou controle do zram.

## 6. Estado de validação e continuidade

- Código e teste atualizados; CI pendente.
- `NEXT.sh` removido durante a etapa intermediária de preparação, conforme o protocolo da raiz.
- Após CI aprovada, o commit final reintroduzirá `NEXT.sh` apontando somente para o coletor 009 corrigido.
- Esse commit final será o último antes de solicitar a execução no host. Não haverá commits posteriores enquanto o relatório estiver pendente.
- Após a nova coleta, revisar todos os relatórios 007 pela hora interna UTC e só então decidir a migração Python da fase 07.

---

**Fim do registro 033.**
