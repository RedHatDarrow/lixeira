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

`002_validar_dropin_app_scope.py` verifica se `app-.scope.d` é carregado para scopes `app-*` e se um prefixo específico prevalece sobre a regra gráfica. Não é read-only: cria dois drop-ins temporários, executa `daemon-reload`, inicia quatro comandos `sleep` em scopes próprios, consulta `DropInPaths/Slice/ManagedOOMPreference`, para os scopes e remove arquivos/diretórios pela identidade device/inode.

A ferramenta exige usuário normal (nunca root), systemd CLI >=248 e conexão ativa ao user manager. A enumeração de unidades usa --full e todos os comandos systemctl incluem --no-pager. Um quarto scope de controle recebe ID com a sequência literal escapada `\x2d`, começa em `app.slice` com OOM `avoid` e recebe um guard temporário exato antes do drop-in genérico. Depois do reload, a prova exige que os drop-ins genérico e específico apareçam em `DropInPaths` e que Slice/OOM permaneçam nos valores iniciais. Esse controle isola a descoberta de drop-ins para nomes escapados sem tocar em aplicações reais. Não exige TTY, entrada interativa ou frase digitada: a execução manual do `NEXT.sh` dedicado é a autorização explícita para iniciar esta prova delimitada. A versão de `systemctl --version` identifica o cliente/toolchain; as propriedades efetivas verificam o manager conectado. Antes do reload temporário, a ferramenta captura os scopes app-* ativos. Para cada unidade cuja política atual difere do padrão graphical/none, cria um drop-in temporário na pasta exata da unidade, fixando os valores atuais de Slice e ManagedOOMPreference. Revalida identidade e propriedades antes do reload, após o reload e depois da limpeza. Os arquivos de proteção são removidos somente pela identidade device/inode; diretórios preexistentes nunca são removidos.

Os diretórios de teste precisam estar ausentes ou vazios, com uma exceção estrita para `app-.scope.d`: esse diretório também é usado pela fase 06 e pode conter somente `10-desktop-oomd-defaults.conf`. A prova aceita essa entrada apenas quando o arquivo é regular, pertence ao usuário, tem link count 1 e seu conteúdo é byte a byte igual a `SCOPE_CONTENT` da fase 06. A identidade, metadados e hash são retidos apenas em memória e revalidados após os reloads e a limpeza; o arquivo nunca é removido, substituído ou registrado no relatório. Qualquer outra entrada, conteúdo divergente, symlink, colisão ou diretório inseguro bloqueia a prova. A ferramenta não altera catálogo, configurações persistentes nem controla aplicativos reais. Pode executar `daemon-reload`, mas inicia e para somente os quatro scopes aleatórios de teste. Relatório sanitizado: `log/info/028_validar_dropin_generico_app_scope_<timestamp>.txt`.

Se não conseguir parar os scopes de teste, os drop-ins não são removidos, evitando retirar uma regra enquanto o teste ainda estiver ativo. O relatório sinaliza falha; não repetir antes de revisar o estado. O `NEXT.sh` só é publicado como último commit, após CI aprovada.

## Fase 09 — preflight e compatibilidade systemd

Os relatórios 028 de 29/12 registraram tentativas bloqueadas antes da prova: TTY ausente, comando obrigatório ausente e uma exigência de versão excessivamente restrita. A ferramenta agora exige somente `systemctl`, `systemd-run`, `systemd-analyze` e `sleep`; aceita systemd CLI >=248. O preflight verifica a conexão ao user manager, unit search path e slices de destino antes de criar artefatos. A versão CLI não é tratada como prova da versão do daemon: o comportamento é validado pelas propriedades efetivas consultadas no manager.

A ausência de terminal interativo não bloqueia o preflight. Se nenhum artefato foi criado, os itens de limpeza ficam `NOT_REQUIRED`. A frase de confirmação e o acesso obrigatório a `/dev/tty` foram removidos porque duplicavam a autorização já dada pela execução manual do `NEXT.sh` isolado.


## Preservação de scopes app-* ativos durante a prova

As tentativas anteriores dos relatórios 028 foram bloqueadas por scopes ativos cuja política diferia de graphical/none. A prova agora preserva esses estados sem encerrar aplicativos: cada scope app-* ativo fora do padrão recebe um drop-in temporário de unidade exata, com os valores efetivos de Slice e ManagedOOMPreference observados. O guard usa nome temporário de alta precedência, valida novamente a identidade/propriedades antes da recarga e exige que o caminho exato apareça em DropInPaths. É removido apenas se device/inode continuarem iguais; após o segundo reload, sua ausência também é verificada.

A localização do guard acompanha a origem da unidade consultada, mas a execução host mais recente provou que escolher a árvore transient não é, por si só, suficiente para todos os nomes escapados. O novo controle isolado confirma também a descoberta do padrão genérico antes de liberar os cenários genérico/override/negativo: para um scope transitório cujo `FragmentPath` seja filho direto de `$XDG_RUNTIME_DIR/systemd/transient`, o guard é criado no diretório `<unit>.scope.d` dessa mesma árvore transient, que é também onde o systemd grava drop-ins de propriedades para unidades transitórias. Para unidades não transitórias, usa-se `~/.config/systemd/user/<unit>.scope.d`. A prova valida o caminho do fragmento e a cadeia de diretórios runtime sem symlinks, ownership inesperado ou permissões graváveis por grupo/outros. A verificação usa o caminho efetivamente criado, exige sua presença exata em `DropInPaths` e confirma o device/inode; a limpeza remove somente o arquivo próprio e um diretório criado pela execução, preservando o fragmento transient da unidade. A proteção não altera propriedades em runtime, não move processos, não reinicia aplicativos e não instala política persistente. O relatório grava apenas contagens fixas de guards por origem, nunca nomes de unidade, valores de Slice/OOM ou caminhos. Limite de 64 scopes ativos; propriedade ausente, valor inválido, diretório inseguro, colisão, identidade divergente ou mudança no snapshot bloqueiam/fazem falhar a prova. Não encerrar processos, não alterar propriedades manualmente e não remover o drop-in OOMD legítimo da fase 06.

A verificação dos guards após o primeiro `daemon-reload` registra diagnóstico agregado por dimensão: consultas bem-sucedidas/falhas, divergências de identidade/estado/Slice/OOM, disponibilidade de `DropInPaths`, presença do caminho exato, presença do nome de arquivo sob outro caminho e identidade device/inode do arquivo temporário. Quando um caminho não aparece em `DropInPaths`, o relatório acrescenta somente buckets fixos para nome escapado, classe de `FragmentPath`, `UnitFileState`, `NeedDaemonReload` e quantidade de aliases (`Names`). Os valores e caminhos reais permanecem apenas em memória. Isso permite separar falha de arquivo/identidade, unidade transient, origem do fragmento e alias sem gravar nomes de unidades ou caminhos. A ausência de `DropInPaths` continua sendo FAIL; nenhum contador relaxa o gate. A verificação de limpeza continua exigindo que os guards não estejam carregados.

## CI e próximo handoff

A CI #316 (execução 52669635863) aprovou a prova temporária revisada: 576 testes em Python 3.12 e 576 em Python 3.14, compileall e sintaxe Bash PASS. O NEXT.sh, ausente durante a validação, será publicado como commit isolado e executará somente a prova 002. A regra genérica de produção continua inativa até um relatório 028 integralmente PASS.


## Correção da CI #329 — prova com nome escapado

A CI #329 (execução `52694153878`) identificou uma linha `print` com indentação incorreta no bloco `try`, impedindo o `compileall` em Python 3.12 e 3.14. A indentação foi corrigida. Na revisão do diff, foi detectado que `escaped_snapshot` ainda era usado na criação do guard de controle; sua declaração e atribuição foram restauradas. O controle escapado e todos os gates continuam obrigatórios. O `NEXT.sh` permanece ausente até a CI completa aprovar a árvore corrigida.


### CI #331 — aprovação da prova com nome escapado

A CI #331 (execução `52694909306`) aprovou o commit `2960611febb1ab2620617d68e5b80b49d6d70824`: 584 testes em Python 3.12 e 584 em Python 3.14, `compileall`, `bash -n NEXT.sh` e sintaxe de todos os scripts Bash PASS. Esta CI não substitui a prova do manager systemd no host. O próximo `NEXT.sh` será publicado como commit isolado e executará somente a ferramenta 002; a política genérica permanece inativa.
