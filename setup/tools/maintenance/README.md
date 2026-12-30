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

`002_validar_dropin_app_scope.py` verifica se `app-.scope.d` é carregado para scopes `app-*` e se um prefixo específico prevalece sobre a regra gráfica. Não é read-only: cria dois drop-ins funcionais, registra pastas específicas pelo writer do próprio systemd, adiciona guards temporários de preservação, executa `daemon-reload`, inicia quatro comandos `sleep` em scopes próprios, consulta `DropInPaths/Slice/ManagedOOMPreference`, para os scopes e remove arquivos/diretórios pela identidade device/inode.

A ferramenta exige usuário normal (nunca root), systemd CLI >=248 e conexão ativa ao user manager. A enumeração de unidades usa --full e todos os comandos systemctl incluem --no-pager. Um quarto scope de controle recebe ID com a sequência literal escapada `\x2d`, começa em `app.slice` com OOM `avoid` e recebe um guard temporário exato antes do drop-in genérico. Depois do reload, a prova exige que os drop-ins genérico e específico apareçam em `DropInPaths` e que Slice/OOM permaneçam nos valores iniciais. Esse controle isola a descoberta de drop-ins para nomes escapados sem tocar em aplicações reais. Não exige TTY, entrada interativa ou frase digitada: a execução manual do `NEXT.sh` dedicado é a autorização explícita para iniciar esta prova delimitada. A versão de `systemctl --version` identifica o cliente/toolchain; as propriedades efetivas verificam o manager conectado. Antes do reload temporário, a ferramenta captura os scopes app-* ativos. Para cada unidade cuja política atual difere do padrão graphical/none, cria um drop-in temporário na pasta exata da unidade, fixando os valores atuais de Slice e ManagedOOMPreference. Revalida identidade e propriedades antes do reload, após o reload e depois da limpeza. Os arquivos de proteção são removidos somente pela identidade device/inode; diretórios preexistentes nunca são removidos.

Os diretórios de teste precisam estar ausentes ou vazios, com uma exceção estrita para `app-.scope.d`: esse diretório também é usado pela fase 06 e pode conter somente `10-desktop-oomd-defaults.conf`. A prova aceita essa entrada apenas quando o arquivo é regular, pertence ao usuário, tem link count 1 e seu conteúdo é byte a byte igual a `SCOPE_CONTENT` da fase 06. A identidade, metadados e hash são retidos apenas em memória e revalidados após os reloads e a limpeza; o arquivo nunca é removido, substituído ou registrado no relatório. Qualquer outra entrada, conteúdo divergente, symlink, colisão ou diretório inseguro bloqueia a prova. A ferramenta não altera catálogo, configurações persistentes nem controla aplicativos reais. Pode executar `daemon-reload`, mas inicia e para somente os quatro scopes aleatórios de teste. Relatório sanitizado: `log/info/028_validar_dropin_generico_app_scope_<timestamp>.txt`.

Se não conseguir parar os scopes de teste, os drop-ins não são removidos, evitando retirar uma regra enquanto o teste ainda estiver ativo. O relatório sinaliza falha; não repetir antes de revisar o estado. O `NEXT.sh` só é publicado como último commit, após CI aprovada.

## Fase 09 — preflight e compatibilidade systemd

Os relatórios 028 de 29/12 registraram tentativas bloqueadas antes da prova: TTY ausente, comando obrigatório ausente e uma exigência de versão excessivamente restrita. A ferramenta agora exige somente `systemctl`, `systemd-run`, `systemd-analyze` e `sleep`; aceita systemd CLI >=248. O preflight verifica a conexão ao user manager, unit search path e slices de destino antes de criar artefatos. A versão CLI não é tratada como prova da versão do daemon: o comportamento é validado pelas propriedades efetivas consultadas no manager.

A ausência de terminal interativo não bloqueia o preflight. Se nenhum artefato foi criado, os itens de limpeza ficam `NOT_REQUIRED`. A frase de confirmação e o acesso obrigatório a `/dev/tty` foram removidos porque duplicavam a autorização já dada pela execução manual do `NEXT.sh` isolado.


## Preservação de scopes app-* ativos durante a prova

As tentativas anteriores dos relatórios 028 foram bloqueadas por scopes ativos cuja política diferia de graphical/none. A prova agora preserva esses estados sem encerrar aplicativos: cada scope app-* ativo fora do padrão recebe um drop-in temporário de unidade exata, com os valores efetivos de Slice e ManagedOOMPreference observados. O guard usa nome temporário de alta precedência, valida novamente a identidade/propriedades antes da recarga e exige que o caminho exato apareça em DropInPaths. É removido apenas se device/inode continuarem iguais; após o segundo reload, sua ausência também é verificada.

A investigação do código systemd v263 identificou que o manager mantém `unit_path_cache` e que uma pasta nova, criada apenas por filesystem, pode não participar da descoberta de drop-ins mesmo estando no search path. Por isso, para cada unidade app-* que precise de guard, a prova usa `systemctl --user set-property --runtime UNIT ManagedOOMPreference=<valor atual>` para registrar a pasta por meio do writer do próprio manager. Essa chamada reaplica somente o valor OOM já observado; não tenta alterar `Slice` de unidade ativa. O systemd cria o seed `50-ManagedOOMPreference.conf` em `$XDG_RUNTIME_DIR/systemd/transient/<unit>.d` para unidades transitórias, ou em `$XDG_RUNTIME_DIR/systemd/user.control/<unit>.d` para as demais. O guard de alta precedência é criado na mesma pasta e fixa Slice/OOM.

Se o caminho já aparecer em `DropInPaths`, a etapa de seed é dispensada. Uma pasta ainda não registrada só pode ser usada se estiver ausente ou vazia; conteúdo desconhecido, seed preexistente, symlink, owner divergente ou permissão gravável por grupo/outros bloqueia a prova. A ferramenta rastreia device/inode do seed, do guard e de cada diretório-pai criado pelo systemd, removendo-os apenas quando ainda correspondem aos objetos originais e estão vazios. O fragmento transient e qualquer conteúdo preexistente permanecem preservados. O relatório grava apenas contagens fixas de guards por origem, nunca nomes de unidade, valores de Slice/OOM ou caminhos. Limite de 64 scopes ativos; propriedade ausente, valor inválido, diretório inseguro, colisão, identidade divergente ou mudança no snapshot bloqueiam/fazem falhar a prova. Não encerrar processos, não alterar Slice manualmente e não remover o drop-in OOMD legítimo da fase 06.

A verificação dos guards após o primeiro `daemon-reload` registra diagnóstico agregado por dimensão: consultas bem-sucedidas/falhas, divergências de identidade/estado/Slice/OOM, disponibilidade de `DropInPaths`, presença do caminho exato, presença do nome de arquivo sob outro caminho e identidade device/inode do arquivo temporário. Quando um caminho não aparece em `DropInPaths`, o relatório acrescenta somente buckets fixos para nome escapado, classe de `FragmentPath`, `UnitFileState`, `NeedDaemonReload` e quantidade de aliases (`Names`). Os valores e caminhos reais permanecem apenas em memória. Isso permite separar falha de arquivo/identidade, unidade transient, origem do fragmento e alias sem gravar nomes de unidades ou caminhos. A ausência de `DropInPaths` continua sendo FAIL; nenhum contador relaxa o gate. A verificação de limpeza continua exigindo que os guards não estejam carregados.

## CI e próximo handoff

A CI #316 (execução 52669635863) aprovou a prova temporária revisada: 576 testes em Python 3.12 e 576 em Python 3.14, compileall e sintaxe Bash PASS. O NEXT.sh, ausente durante a validação, será publicado como commit isolado e executará somente a prova 002. A regra genérica de produção continua inativa até um relatório 028 integralmente PASS.


## Correção da CI #329 — prova com nome escapado

A CI #329 (execução `52694153878`) identificou uma linha `print` com indentação incorreta no bloco `try`, impedindo o `compileall` em Python 3.12 e 3.14. A indentação foi corrigida. Na revisão do diff, foi detectado que `escaped_snapshot` ainda era usado na criação do guard de controle; sua declaração e atribuição foram restauradas. O controle escapado e todos os gates continuam obrigatórios. O `NEXT.sh` permanece ausente até a CI completa aprovar a árvore corrigida.


### CI #331 — aprovação da prova com nome escapado

A CI #331 (execução `52694909306`) aprovou o commit `2960611febb1ab2620617d68e5b80b49d6d70824`: 584 testes em Python 3.12 e 584 em Python 3.14, `compileall`, `bash -n NEXT.sh` e sintaxe de todos os scripts Bash PASS. Esta CI não substitui a prova do manager systemd no host. O próximo `NEXT.sh` será publicado como commit isolado e executará somente a ferramenta 002; a política genérica permanece inativa.


### Correção do cache de caminhos em systemd v263

A descoberta de drop-ins específicos consulta o `unit_path_cache`; pastas novas criadas pelo teste não entram necessariamente nesse cache. A ferramenta registra a pasta por meio de `systemctl --user set-property --runtime UNIT ManagedOOMPreference=<valor efetivo atual>`, reaplicando somente a preferência já observada. O systemd cria o seed `50-ManagedOOMPreference.conf` e registra a pasta: transient usa `$XDG_RUNTIME_DIR/systemd/transient`, não-transient usa `$XDG_RUNTIME_DIR/systemd/user.control`. O guard de alta precedência é criado ao lado do seed. Seed, guard e diretórios criados são rastreados por device/inode, e o cleanup executa daemon-reload mesmo se o comando tiver criado somente diretórios antes de falhar. Não usar set-property para Slice em unidades ativas.


### Correção da CI #334

A CI #334 (execução `52700225262`) parou no `compileall` porque a declaração do teste `test_transient_scope_guard_rejects_unexpected_fragment_path` foi duplicada durante a substituição do bloco de testes, deixando a primeira declaração sem corpo. A declaração vazia foi removida. A fixture do nome de unidade escapado também foi ajustada para representar exatamente uma barra invertida literal antes de `x2d`. Nenhuma regra host ou lógica produtiva foi alterada; a CI completa precisa aprovar antes de novo handoff.


### CI #337 — aprovação do cache de caminhos e guards runtime

A CI #337 (execução `52700631439`) aprovou o commit `17ce204d8b28ae519bb42f360266132d5de28717`: 586 testes em Python 3.12 e 586 em Python 3.14; `compileall`, sintaxe Bash e verificação do NEXT ausente PASS. Os testes novos cobrem o registro com `set-property --runtime`, destinos `transient` e `user.control`, preservação de diretórios/files preexistentes e limpeza por device/inode. Essa CI não comprova o manager real; o novo handoff executará exclusivamente a prova 002.


### Relatório 028 de 30/12/2026 07:35 UTC — parsing de DropInPaths

A execução host passou no preflight e na limpeza, mas terminou em FAIL com `SCOPE_GUARD_REGISTRATION_NOT_LOADED`; os cenários genérico, override e controle negativo não foram executados. Nenhuma política persistente ou catálogo foi alterado.

A causa está na representação da propriedade: `systemctl show` imprime arrays de strings usando quoting de shell (`shell_maybe_quote`), enquanto a prova separava `DropInPaths` apenas por espaços. Para caminhos com nome de unidade escapado, a barra invertida chega com quoting e escaping adicionais, impedindo a igualdade textual embora o arquivo-semente exista. A correção usa `shlex.split(..., posix=True)` para reconstruir os itens e continua exigindo igualdade do caminho completo, identidade device/inode e propriedades efetivas. Quoting malformado falha fechado com `DROPIN_PATHS_PARSE_FAILED`; não há fallback por basename.

A regressão automatizada reproduz a saída shell-quoted de um caminho com `\x2d`. A CI da correção e a nova prova no host ainda são obrigatórias. A regra genérica de produção permanece inativa.


### Relatório 028 — prova temporária aprovada e próximo handoff

A CI #341 (execução 52706314756) aprovou o parser shell-quoted de DropInPaths: 587 testes em Python 3.12 e 587 em Python 3.14, compileall e sintaxe Bash PASS. A prova no user manager foi concluída e o relatório \`028_validar_dropin_generico_app_scope_20261230T081147_410247Z.txt\` terminou com \`RESULTADO_GLOBAL=PASS\`. Passaram o carregamento do default graphical/none, o override interactive/avoid, a exclusão de nomes fora de app-, o nome escapado, a preservação dos scopes app-* ativos, a preservação do drop-in OOMD da fase 06 e a limpeza/segundo daemon-reload.

Não repetir a prova mutável 002. O próximo handoff de host será a instalação de produção: preflight read-only 014, instalador guardado 015 e auditoria read-only 012. NEXT.sh será publicado como último commit somente depois da CI da implementação. A sincronização não encerra nem reinicia aplicativos; unidades já carregadas podem manter suas propriedades até a próxima instância.



## Handoff de instalação de produção — regra genérica app-.scope

Após CI #343 aprovada, NEXT.sh é o último commit antes da intervenção no host. Execute como usuário normal em um terminal interativo da sessão, nunca como root. O script valida PROJETO→setup/, executa em ordem o preflight read-only 014, o instalador guardado 015 e a auditoria read-only 012. Não exige entrada textual, não usa sudo/Polkit, não encerra nem reinicia aplicativos. O instalador pode executar daemon-reload somente após passar todos os gates identity-v3; em caso de falha, pare e envie o relatório correspondente, sem tentar rollback/recovery manual.

O plano esperado é CREATE=1/KEEP=12/UPDATE=1/REMOVE=2 e total final de 13 drop-ins gerenciados. O drop-in OOMD da fase 06 deve permanecer intacto. Unidades que já estavam carregadas não são movidas retroativamente para outra slice; a auditoria posterior registra o estado efetivo. Não faça commits adicionais enquanto aguarda os relatórios do host.


## Encerramento da prova e instalação da Fase 09

A prova temporária 002 foi executada anteriormente e aprovada no relatório 028; não a execute novamente. A instalação produtiva da regra genérica app-*.scope foi concluída em 30/12/2026 e confirmada pelos relatórios 018/019/013. Não há ação de manutenção mutável pendente nesta pasta. A próxima atividade é uma coleta read-only no diretório `tools/info/`, usando somente o coletor 023 para investigar scopes genéricos e não classificados. Não repetir sync --install nem a prova 002.


### Próxima etapa read-only

A Fase 09 está instalada e verificada; não repetir os scripts de instalação nem a prova mutável 002. A investigação pendente é um coletor em `tools/info/`, não uma ação desta pasta: `023_auditar_scopes_process_cgroups_readonly.py`. Ele não modifica o host e deverá ser chamado sozinho por um NEXT.sh publicado após a CI de preparação.
