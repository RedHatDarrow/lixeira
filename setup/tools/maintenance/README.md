# Manutenção pontual do host

Esta pasta contém ações de manutenção explicitamente delimitadas, distintas dos coletores read-only em `tools/info/`.

## Fase 08 — modo do diretório privado

`001_reparar_modo_diretorio_fase08.py` é uma correção pontual e idempotente do modo do diretório privado de app-policy. Só aplica `0700` quando:
- execução é de usuário normal;
- toda a ancestry é segura e sem symlinks;
- owner do diretório é o usuário atual;
- a única divergência do diretório é o modo;
- `manifest.json` e `last-transaction.json` são arquivos regulares privados válidos por metadados (owner, modo 0600, link count 1 e tamanho permitido);
- `identity-transaction.json` está ausente, como no relatório 011 revisado.

A ferramenta abre a cadeia por `DirectoryChain`/no-follow e usa `fchmod` apenas no descritor do diretório. Preserva owner, grupo e inode. Não altera os arquivos internos, não lê seus conteúdos, não percorre subdiretórios, não chama systemd, Polkit, sudo, install ou rollback. Se qualquer pré-condição divergir, aborta sem tentar corrigir.

A execução cria um relatório sanitizado `log/info/012_fase08_modo_privado_<timestamp>.txt`. O entrypoint raiz `NEXT.sh` executa esta manutenção e, somente se ela terminar com sucesso, roda o coletor 010 para avaliar `sync --status` e `sync --dry-run`.


## Fase 09 — prova temporária do drop-in genérico de scopes

`002_validar_dropin_app_scope.py` verifica se `app-.scope.d` é carregado para scopes `app-*` e se um prefixo específico prevalece sobre a regra gráfica. Não é read-only: cria dois drop-ins temporários, executa `daemon-reload`, inicia três comandos `sleep` em scopes próprios, consulta `DropInPaths/Slice/ManagedOOMPreference`, para os scopes e remove arquivos/diretórios pela identidade device/inode.

A ferramenta exige usuário normal (nunca root), systemd CLI >=248 e conexão ativa ao user manager. Não exige TTY, entrada interativa ou frase digitada: a execução manual do `NEXT.sh` dedicado é a autorização explícita para iniciar esta prova delimitada. A versão de `systemctl --version` identifica o cliente/toolchain; as propriedades efetivas verificam o manager conectado. Antes do reload temporário, a ferramenta captura os scopes app-* já ativos e bloqueia se não puder garantir sua preservação; verifica-os novamente após o reload e depois da limpeza.

Os diretórios de teste precisam estar ausentes ou vazios, com uma exceção estrita para `app-.scope.d`: esse diretório também é usado pela fase 06 e pode conter somente `10-desktop-oomd-defaults.conf`. A prova aceita essa entrada apenas quando o arquivo é regular, pertence ao usuário, tem link count 1 e seu conteúdo é byte a byte igual a `SCOPE_CONTENT` da fase 06. A identidade, metadados e hash são retidos apenas em memória e revalidados após os reloads e a limpeza; o arquivo nunca é removido, substituído ou registrado no relatório. Qualquer outra entrada, conteúdo divergente, symlink, colisão ou diretório inseguro bloqueia a prova. A ferramenta não altera catálogo, configurações persistentes nem controla aplicativos reais. Pode executar `daemon-reload`, mas inicia e para somente os três scopes aleatórios de teste. Relatório sanitizado: `log/info/028_validar_dropin_generico_app_scope_<timestamp>.txt`.

Se não conseguir parar os scopes de teste, os drop-ins não são removidos, evitando retirar uma regra enquanto o teste ainda estiver ativo. O relatório sinaliza falha; não repetir antes de revisar o estado. O `NEXT.sh` só é publicado como último commit, após CI aprovada.

## Fase 09 — preflight e compatibilidade systemd

Os relatórios 028 de 29/12 registraram tentativas bloqueadas antes da prova: TTY ausente, comando obrigatório ausente e uma exigência de versão excessivamente restrita. A ferramenta agora exige somente `systemctl`, `systemd-run`, `systemd-analyze` e `sleep`; aceita systemd CLI >=248. O preflight verifica a conexão ao user manager, unit search path e slices de destino antes de criar artefatos. A versão CLI não é tratada como prova da versão do daemon: o comportamento é validado pelas propriedades efetivas consultadas no manager.

A ausência de terminal interativo não bloqueia o preflight. Se nenhum artefato foi criado, os itens de limpeza ficam `NOT_REQUIRED`. A frase de confirmação e o acesso obrigatório a `/dev/tty` foram removidos porque duplicavam a autorização já dada pela execução manual do `NEXT.sh` isolado.


## Diagnóstico do bloqueio por scopes app-* ativos

As tentativas registradas nos relatórios 028 de 29/12/2026 foram bloqueadas antes de qualquer mutação por `EXISTING_APP_SCOPE_WOULD_CHANGE`. O gate permanece intacto. Para não depender de nomes copiados manualmente ou de fechar processos persistentes, o coletor read-only 023 passa a consultar a política efetiva de todos os scopes ativos não classificados (`Slice` e `ManagedOOMPreference`). O relatório contém apenas buckets fixos; a identidade da unidade e a Slice validada são exibidas somente no terminal local. Use essa coleta para entender quais unidades seriam afetadas antes de decidir qualquer ação.

Não encerrar processos, não alterar propriedades manualmente e não remover o drop-in OOMD da fase 06. Scopes persistentes de serviços auxiliares não devem ser encerrados só para liberar a prova. A regra genérica permanece inativa até que a investigação identifique e preserve corretamente todas as políticas existentes; o gate não deve ser relaxado.

## CI e próximo handoff

A CI #284 (#52615184592) validou a revisão anterior da prova mutável (558 testes por versão); ela não autoriza executar essa prova nesta etapa. A ampliação read-only do coletor 023 foi aprovada na CI #290 (#52634276204), com 561 testes em Python 3.12 e 561 em Python 3.14, compileall e Bash PASS; a atualização documental passou na CI #291. O NEXT.sh antigo, que chamava a prova mutável, é retirado durante a preparação. O novo NEXT.sh será publicado isoladamente e executará somente o coletor 023.
