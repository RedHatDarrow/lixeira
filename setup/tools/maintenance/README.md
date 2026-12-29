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

002_validar_dropin_app_scope.py verifica se app-.scope.d é carregado para scopes app-* e se um prefixo específico prevalece sobre a regra gráfica. Não é read-only: cria dois drop-ins temporários, executa daemon-reload, inicia três comandos sleep em scopes próprios, consulta DropInPaths/Slice/ManagedOOMPreference, para os scopes e remove arquivos/diretórios pela identidade device/inode.

A ferramenta exige usuário normal, saída em terminal, terminal controlador acessível por `/dev/tty`, systemd CLI >=248 e conexão ativa ao user manager. A confirmação literal é lida diretamente de `/dev/tty`; o `stdin` do processo pode estar redirecionado. A versão reportada por `systemctl --version` é a do cliente/toolchain instalado; as consultas de propriedades efetivas verificam o comportamento do manager. Antes de alterar o unit search path, captura as propriedades das unidades app-*.scope já ativas e bloqueia se não conseguir garantir que ficarão inalteradas. O resultado é conferido depois do reload temporário e novamente após a limpeza.

Os diretórios de teste precisam estar ausentes ou vazios; symlinks, colisões e diretórios não vazios causam recusa. A confirmação literal TESTAR SCOPES APP é exigida. A ferramenta não altera catálogo, configurações persistentes nem controla aplicativos reais; pode executar daemon-reload e inicia/para somente os scopes aleatórios de teste. Relatório sanitizado: log/info/028_validar_dropin_generico_app_scope_<timestamp>.txt.

Se não confirmar a parada dos scopes, os drop-ins não são removidos, evitando retirar uma regra enquanto o teste ainda estiver ativo. O relatório sinaliza falha; não repetir a ferramenta antes de revisar o estado. A execução host deve ocorrer somente pelo NEXT.sh publicado como último commit após CI aprovada.


## Fase 09 — correção do preflight da prova temporária app-.scope

Os relatórios 028 de 29/12 registraram duas tentativas BLOCKED antes da prova: TTY ausente e comando obrigatório ausente. A versão anterior exigia localizar o daemon `systemd` pelo PATH, embora somente o cliente `systemctl` seja necessário para ler `systemctl --version` e acessar o user manager. A versão corrigida exige apenas `systemctl`, `systemd-run`, `systemd-analyze` e `sleep`, com causa sanitizada específica quando faltar algum deles.

A ferramenta exige stdout em TTY e terminal controlador `/dev/tty`, mas não exige que o stdin herdado seja TTY, imprime o motivo do bloqueio e registra limpeza como NOT_REQUIRED se nenhum artefato chegou a ser criado. Nenhuma tentativa anterior criou drop-ins ou scopes; ainda não existe evidência do comportamento de app-.scope.d. O handoff corrigido só será publicado após CI.


## Fase 09 — compatibilidade mínima de versão

A prova não exige igualdade com a versão 262 observada em uma coleta histórica. O preflight aceita systemd CLI >=248: a documentação de systemd.unit registra a busca de drop-ins por prefixo no systemd 247, e ManagedOOMPreference está documentado no systemd 248. O campo sanitizado identifica explicitamente a versão do cliente CLI; não tenta interpretar a propriedade D-Bus Version do manager. Versões CLI não parseáveis ou inferiores a 248 bloqueiam antes de qualquer artefato, enquanto a prova de DropInPaths, Slice e ManagedOOMPreference valida o comportamento do user manager conectado.


## Fase 09 — leitura da confirmação no terminal controlador

O preflight não depende mais de sys.stdin.isatty(). Exige saída em TTY e acesso a /dev/tty, aberto sem adquirir um terminal controlador novo. A confirmação explícita TESTAR SCOPES APP é lida desse descritor. Isso permite execução quando algum wrapper redireciona o stdin, sem aceitar execução sem terminal real nem dispensar a autorização interativa.
