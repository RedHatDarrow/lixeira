# Registro de andamento 044 — validação host da fase 07 e fechamento da auditoria

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit de preparação validado:** `18f86dc8c1c521fd12d6623f4dac6dc04341af83`  
**Commit da coleta:** `7a58ca8254d318dc33a0886d8605e2a16581e017`  
**Relatório:** `log/info/007_fase07_auditoria_somente_leitura_20261222T013332_679100Z.txt`

## 1. Resultado final no CachyOS

A coleta de 22/12/2026 às 01:33:32 UTC concluiu com `RESULTADO_GLOBAL: PASS`:
- Python 3.14.10; 50 fontes compiladas; zero falhas de compilação;
- suíte completa: **176 testes, exit code 0, zero erros**;
- sintaxe Bash da fase 07: PASS;
- catálogo Kando: grupo `interactive`, destino `app-interactive.slice`;
- três drop-ins da fase 07: EXACT;
- manifesto Bash FORMAT=2: VALID_COMMITTED;
- dry-run e preflights privado/runtime: PASS;
- OOMD da fase 06: PASS;
- `memory.low` e `io.weight` ativos: PASS;
- drop-ins Kando service/scope: EXACT; override scope legado: MISSING.

O relatório confirma que não houve escrita de configuração persistente, escrita de controle runtime, daemon-reload/start, install/rollback ou chamada de sudo/pkexec. O dry-run Bash ainda pode escrever estado privado local (diretório/log/lock), conforme documentado; a próxima implementação Python não deve repetir esses efeitos em status/dry-run.

## 2. Encerramento dos quatro erros unittest

A coleta anterior de 01:23:32 UTC classificou quatro falhas como `ConflictError`. A revisão dos fixtures encontrou uma dependência do modo padrão dos arquivos criados: os cenários esperavam `0644`, mas `Path.write_text()/write_bytes()` respeitam o umask do processo. A correção fixa `0644` explicitamente nos fixtures, sem enfraquecer as verificações de produção.

A CI do commit intermediário `ba8134e894d9d3394bf2db1b6f2878294a14cbc0`, workflow `50945429959`, passou os 176 testes em Python 3.12 e 3.14 sob `umask 077`. A CI do commit final `18f86dc8c1c521fd12d6623f4dac6dc04341af83`, workflow `50945694817`, também passou os dois jobs, incluindo `bash -n NEXT.sh`. O relatório host confirma que os quatro erros desapareceram. O coletor não registrou o valor real do umask do host; nenhum valor específico é atribuído à máquina.

## 3. Estado da política instalada

A política funcional permanece inalterada:
- `app.slice MemoryLow=2G`;
- `app-graphical.slice MemoryLow=1G`;
- `app-interactive.slice MemoryLow=1G`, `CPUWeight=300`, `IOWeight=300`.

Os três drop-ins estão exatos, o manifesto legado está comprometido, os valores efetivos de cgroup estão corretos e a topologia OOMD permanece compatível. Kando continua em `app-interactive.slice` segundo a fonte de verdade `data/app-policy.toml`; os comentários antigos do Bash não devem orientar a migração. Não habilitar BFQ/IOCost nem alterar scheduler.

## 4. Próxima etapa: migração Python da fase 07

A auditoria host está encerrada; a fase continua no runner como Bash até a migração e as validações seguintes. Requisitos obrigatórios:

1. Preservar byte a byte os três payloads e todos os valores aprovados.
2. Reconhecer o manifesto FORMAT=2 por parser estrito. Um estado legado COMMITTED só permite status/dry-run e install no-op, após verificar arquivos e estado efetivo; não converter nem regravar o manifesto. PREPARED, inválido ou divergente falha fechado.
3. Recusar rollback legado: o formato não registra device/inode e não prova identidade do objeto. Nunca inferir ownership apenas por hash/conteúdo ou flags CREATE.
4. Para transações Python novas, registrar device/inode, owner, group, mode, size e hash de cada arquivo criado. CREATE deve ser no-replace; KEEP exato preexistente nunca é reivindicado.
5. Rollback e recuperação PREPARED removem apenas os mesmos objetos cuja identidade esteja provada; substituições externas, inclusive com bytes idênticos, devem ser preservadas. Diretórios criados também exigem identidade.
6. Status e dry-run devem ser estritamente somente leitura: sem mkdir/chmod, log persistente, lock criado/truncado, daemon-reload, start ou controle runtime. Status retorna falha se qualquer propriedade efetiva ou arquivo divergir.
7. Atualizar o runner para a implementação Python, manter o Bash como stub não-executável e preservar a dependência da fase 02 e da fase 06.
8. Manter a política de Kando exclusivamente em `data/app-policy.toml`; não duplicar nem modificar a fase 08 nesta migração.

Nenhuma instalação ou reversão da fase 07 foi executada durante esta auditoria.

**Estado:** auditoria somente leitura host PASS e encerrada; correção da suíte validada em CI/host; política instalada preservada; migração Python continua pendente.

---

**Fim do registro 044.**
