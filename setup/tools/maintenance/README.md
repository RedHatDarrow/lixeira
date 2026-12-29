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

A ferramenta exige usuário normal, TTY, systemd 262 e conexão ativa ao user manager. Antes de alterar o unit search path, captura as propriedades das unidades app-*.scope já ativas e bloqueia se não conseguir garantir que ficarão inalteradas. O resultado é conferido depois do reload temporário e novamente após a limpeza.

Os diretórios de teste precisam estar ausentes ou vazios; symlinks, colisões e diretórios não vazios causam recusa. A confirmação literal TESTAR SCOPES APP é exigida. A ferramenta não altera catálogo, configurações persistentes nem controla aplicativos reais; pode executar daemon-reload e inicia/para somente os scopes aleatórios de teste. Relatório sanitizado: log/info/028_validar_dropin_generico_app_scope_<timestamp>.txt.

Se não confirmar a parada dos scopes, os drop-ins não são removidos, evitando retirar uma regra enquanto o teste ainda estiver ativo. O relatório sinaliza falha; não repetir a ferramenta antes de revisar o estado. A execução host deve ocorrer somente pelo NEXT.sh publicado como último commit após CI aprovada.
