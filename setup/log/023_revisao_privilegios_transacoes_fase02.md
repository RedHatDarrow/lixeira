# 023 — Revisão de privilégios, transações e preparação da fase 02

**Data:** 19/12/2026  
**Estado:** runner validado no host real; revisão arquitetural concluída; fase 02 ainda não migrada.  
**Escopo:** relatório 003, `setup_core/`, runner Python e `02_session_memory_low.sh`.

## 1. Resultado da validação 003

O relatório `log/migration/003_runner_setup_real.txt` foi produzido no CachyOS em 19/12/2026.

- `setup.py --status`: exit 0.
- `setup.py --dry-run`: exit 0.
- A única etapa registrada continua sendo `06_oomd_tuning.py`, explicitamente manual.
- Nenhuma execução de `--install` ou `--auto-install` ocorreu.
- O status da fase 06 confirmou os três drop-ins como `EXACT`, manifesto ausente e política efetiva coerente.
- O dry-run confirmou os três drop-ins como `KEEP` e declarou que não alterou drop-ins, propriedades de unidades ou estado do manager.

A ocorrência residual de caminhos OOMD para UID 60578 continua fora da árvore real do UID 1000 e não muda esta conclusão. Nenhuma intervenção OOMD é recomendada nesta etapa.

**Conclusão:** o runner Python passou pela validação de host para os modos somente leitura. A lista de etapas automáticas permanece vazia.

## 2. Revisão da camada de privilégios

### 2.1 O que já está correto

`setup_core/privilege.py` estabelece as seguintes barreiras:

- `--dry-run` e `--status` não podem executar comandos privilegiados.
- `--auto-install` não solicita credenciais nem chama `pkexec`.
- A elevação interativa fica restrita aos modos `--install` e `--rollback`.
- O erro de elevação em modo automático é explícito.

Essas regras devem ser preservadas.

### 2.2 Lacunas antes de usar Polkit na fase 02

`PrivilegeBroker.run_pkexec(argv)` recebe um vetor de argumentos genérico. A classe não impõe, por si só, uma lista de executáveis ou ações permitidas. Portanto, o chamador ainda precisa fornecer uma operação privilegiada estreita e fixa; não se deve transformar esse método em um executor genérico de comandos administrativos.

O broker também não oferece uma operação de alto nível para aplicar um lote de arquivos com verificação do estado anterior, restauração atômica e confirmação do reload. A simples execução de um comando via `pkexec` não constitui uma transação.

## 3. Revisão da transação compartilhada

### 3.1 O que já está implementado

`setup_core/transaction.py` oferece:

- plano `CREATE/KEEP/UPDATE/REMOVE`;
- manifesto `PREPARED` antes dos efeitos colaterais;
- snapshots do estado anterior e do estado gerenciado;
- gravação atômica e fsync;
- verificação pós-ativação;
- rollback automático;
- preservação de arquivos alterados externamente;
- estado `rollback_failed` e retenção do manifesto em recuperação incompleta;
- recuperação explícita de transações interrompidas.

`filesystem.py` preserva conteúdo, modo, UID e GID no snapshot e restaura arquivos regulares sem seguir symlinks detectados.

### 3.2 Limite funcional atual

A transação atual executa diretamente `mkdir`, `restore_snapshot`, `unlink` e `rmdir` no processo Python que a chamou. Isso funciona para os arquivos pertencentes ao usuário, mas não para os drop-ins em `/etc/systemd/system` quando o instalador roda como UID 1000.

Há também um problema de metadados: `desired_snapshot()` atribui UID/GID do processo atual a um arquivo novo. Uma transação executada como usuário normal registraria UID/GID 1000 para um drop-in de sistema que deve pertencer a root. Executar o processo inteiro como root também não resolve corretamente os drop-ins do usuário, que devem continuar pertencendo ao UID/GID da sessão.

**Conclusão:** não basta chamar `PrivilegeBroker.require_root()` antes de `FileTransaction.install()`. A transação precisa de uma fronteira explícita de execução privilegiada, capaz de aplicar e restaurar snapshots de sistema mantendo o manifesto e o log no espaço privado do usuário.

## 4. Revisão do legado `02_session_memory_low.sh`

A política funcional do script continua sendo a aprovada: ancestrais `user.slice`/UID/`user@UID.service` em 4 GiB e `session.slice`/ `session-graphical.slice` em 1 GiB. A migração não deve tocar OOMD, zram, sysctl, CPUWeight, IOWeight, posicionamento de aplicativos ou catálogo.

O script legado tem verificações úteis que devem ser preservadas: destinos conhecidos, recusa de arquivos divergentes, conteúdo exato, comparação antes de remover e verificação das propriedades efetivas.

Entretanto, ele não satisfaz integralmente o contrato transacional novo:

1. Os dois drop-ins do user manager são escritos antes da operação privilegiada do system manager. Se a elevação, a escrita do lote de sistema, o reload ou a verificação falhar, as alterações anteriores do user manager podem permanecer.
2. O helper privilegiado preflighta os três destinos antes de escrever, mas não oferece rollback de todo o lote se uma escrita posterior ou `daemon-reload` falhar.
3. O helper testa se o destino final é symlink, mas não percorre e valida todos os diretórios-pai antes de escrever.
4. `--status` imprime estados e propriedades, porém não retorna falha quando encontra arquivos ausentes/divergentes ou valores efetivos incorretos.
5. A reversão compara os conteúdos antes de remover, mas as operações dos dois managers não são coordenadas por um único journal recuperável.

Esses pontos justificam a migração para Python; não justificam alterar agora os arquivos que já estão instalados.

## 5. Desenho obrigatório para a fase 02 em Python

A fase 02 deverá continuar sendo uma etapa manual e independente. O desenho de implementação deve atender aos seguintes requisitos:

### 5.1 Uma transação coordenada

Um único manifesto da fase 02 deve registrar os cinco destinos, seus snapshots anteriores, os conteúdos pretendidos, metadados esperados, os diretórios criados e a fase de aplicação.

O manifesto permanece no estado privado do usuário. Não executar todo o instalador como root e não criar logs/manifests root-owned dentro de `~/.local/state/hypr-setup`.

### 5.2 Escrita privilegiada estreita

A operação Polkit deverá ser um helper específico de arquivos de sistema, não um executor arbitrário de shell.

O helper deverá:

- receber um lote estruturado de operações e snapshots;
- aceitar somente os três destinos de sistema da fase 02, derivados do UID validado;
- recusar caminhos fora da allowlist, symlinks no destino ou em qualquer diretório-pai e tipos de arquivo inesperados;
- validar o snapshot atual antes de cada alteração para detectar concorrência;
- criar somente os diretórios necessários, com permissões explícitas;
- escrever arquivos temporários no mesmo filesystem, fazer fsync e substituir atomicamente;
- garantir UID/GID root e modo 0644 nos drop-ins de sistema;
- executar `systemctl --no-pager daemon-reload` somente se houve mudança;
- em falha, restaurar todo o lote, recarregar novamente e verificar a restauração;
- retornar erro inequívoco e preservar evidência quando a restauração não puder ser comprovada.

O processo principal continua responsável pelo manifesto, log, lock, coordenação com os arquivos do user manager e validação global. O helper não deverá aceitar caminhos arbitrários fornecidos pelo chamador.

### 5.3 Coordenação dos dois managers

A sequência deverá ser:

1. preflight de todos os cinco destinos e das propriedades efetivas;
2. classificação CREATE/KEEP, sem reivindicar arquivos divergentes ou desconhecidos;
3. gravação do manifesto PREPARED;
4. aplicação das alterações locais do user manager e do lote privilegiado do system manager;
5. reload somente dos managers que tiveram arquivos alterados;
6. validação das cinco propriedades efetivas e dos valores cgroup;
7. manifesto COMMITTED somente depois da validação completa.

Se qualquer etapa falhar após o primeiro efeito colateral, reverter os dois grupos em ordem inversa, recarregar os managers necessários e verificar o estado anterior. Se qualquer parte da restauração falhar, manter `rollback_failed` e os snapshots.

### 5.4 Modos CLI

- Sem argumento e `--dry-run`: somente plano, sem autenticação nem escrita de configuração.
- `--status`: somente leitura; divergências precisam produzir exit code diferente de zero.
- `--install`: pode solicitar Polkit pelo helper específico.
- `--auto-install`: nunca chama Polkit. Se houver necessidade de alteração privilegiada e o processo não estiver em contexto já autorizado, falhar no preflight antes de qualquer escrita. Se tudo já estiver exato, pode apenas validar e registrar o estado.
- `--rollback`: restaurar somente os snapshots da transação da fase 02, com a mesma fronteira privilegiada e as mesmas verificações.

### 5.5 Testes obrigatórios

Antes de integrar a fase 02:

- criação, atualização e KEEP com preservação de metadados;
- conflito com arquivo desconhecido ou alterado externamente;
- recusa de symlink no destino e em cada diretório-pai;
- rollback após falha de escrita local;
- rollback após falha do helper privilegiado;
- falha de reload em qualquer manager;
- falha de validação efetiva após reload;
- falha durante rollback e retenção de `rollback_failed`;
- recuperação de manifesto PREPARED;
- `--auto-install` sem qualquer invocação de `pkexec`;
- status/dry-run sem alterações de configuração;
- lote de sistema simulado em diretório temporário, sem escrita real em `/etc`.

## 6. Preservação e estado da migração

- Não executar novamente a fase 02 antiga em modo de instalação para testar a migração.
- Não alterar os drop-ins já aplicados.
- Não mudar os valores 4 GiB/1 GiB.
- Não alterar OOMD, zram, sysctl, CPUWeight, IOWeight nem política de aplicativos.
- Não registrar a fase 02 no runner automático.
- Não executar a fase 03 dangerous.
- A fase 06 permanece manual e sem alterações.

**Próximo passo:** implementar e testar a fronteira transacional privilegiada e, sobre ela, portar `02_session_memory_low.sh` para `02_session_memory_low.py`. Depois, executar somente `--status` e `--dry-run` no CachyOS e comparar o resultado com o estado já aplicado antes de considerar qualquer instalação real.
