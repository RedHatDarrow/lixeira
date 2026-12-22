# Registro de andamento 060 — CI aprovada para os modos somente leitura da fase 08

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit validado:** `3b1b056ada8bcc0521ce422f71bcc6f11d6cf6b4`  
**Workflow:** `50972022290` — sucesso

## 1. Matriz CI

Os dois jobs concluíram com sucesso:
- Python 3.12 (`157359458409`): **232 testes — OK**.
- Python 3.14 (`157359458684`): **232 testes — OK**.
- `compileall`: PASS em ambos os jobs.
- Sintaxe do stub Bash da fase 07: PASS.
- Verificação condicional do `NEXT.sh`: PASS, entrypoint ausente como esperado.

A primeira execução `50971440033` havia falhado em três testes por import ausente no harness. A correção somente de teste está registrada no stats/059; a matriz atual confirma a aprovação.

## 2. Garantias testadas

Os novos testes validam que:
- `sync --dry-run` não cria o diretório privado de estado nem `app-policy.lock`;
- `sync --status` também não cria estado/lock persistente;
- `validate` do catálogo é leitura sem criação desses artefatos;
- lock compartilhado e exclusivo no descritor do diretório do catálogo se coordenam sem lock file persistente.

A aprovação cobre a criação de estado/lock nos modos de leitura e a coordenação entre instâncias da ferramenta que compartilham o mesmo diretório de catálogo. Não comprova ainda a segurança fd-relative de todas as leituras/escritas de arquivos, nem a identidade do inode dos drop-ins.

## 3. Estado do host e continuidade

A CI usa diretórios temporários e o catálogo versionado. A fase 08 não foi executada no CachyOS; nenhum TOML de produção, drop-in, manifesto real, unidade systemd ou cgroup foi alterado. Nenhuma instalação ou rollback foi executado.

A pendência principal permanece a transação CREATE/KEEP/UPDATE/REMOVE com journal por identidade, backups/recovery seguros e rollback condicional. A classe `IdentityFileTransaction` atual não substitui esse requisito porque aceita somente CREATE/KEEP.

**Estado:** modos somente leitura sem criação de estado/lock persistente validados na CI; identidade transacional e testes de rollback ainda pendentes; nenhuma coleta host é solicitada nesta etapa.

---

**Fim do registro 060.**
