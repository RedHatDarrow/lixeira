# 022 — Resultado da validação Python no host e próxima verificação do runner

**Data:** 19/12/2026  
**Estado:** suíte e fase 06 aprovadas no CachyOS real; investigação do UID externo concluída; validação integrada do runner pendente.

## 1. Evidência

Relatório analisado: `log/migration/002_validacao_base_python_e_oomd.txt`.

Ambiente:
- CachyOS Linux;
- UID real/efetivo: 1000/1000;
- Python 3.14.10;
- kernel 7.3.9-1-cachyos;
- systemd 262.2.

## 2. Resultado da validação automatizada

- Ajuda de `setup.py`: exit 0.
- Ajuda de `06_oomd_tuning.py`: exit 0.
- Compilação sintática em memória: 21 arquivos aprovados, sem geração de `__pycache__`.
- `python -m unittest discover -s tests -v`: 32 testes aprovados, exit 0.
- `06_oomd_tuning.py --status`: exit 0.
- `06_oomd_tuning.py --dry-run`: exit 0.
- Verificações estáticas confirmam que `show_environment()` não é chamado nem oferecido pelo cliente systemd.

A nova verificação do preflight consulta apenas `ControlGroup` da raiz `-.slice`, sem despejar as variáveis do ambiente da sessão no log.

O relatório 001, já publicado anteriormente, também foi higienizado: suas 84 linhas de variáveis de ambiente foram redigidas no commit `862d4f806985aa3376eacf4fe6fc79c24156e53e`. Os resultados relevantes de política e cgroup foram preservados.

## 3. Estado OOMD externo — UID 60578

A captura global do `oomctl dump` ainda lista dez caminhos de swap sob `/user.slice/user-60578.slice`.

A inspeção do host não encontrou:
- entrada local correspondente em `/etc/passwd`;
- unidade `user-60578.slice` carregada;
- diretório `/sys/fs/cgroup/user.slice/user-60578.slice`;
- sessão identificável pelo `loginctl user-status 60578` (retornou `No such process`).

Conclusão operacional: os caminhos são referências órfãs no snapshot do OOMD e não correspondem a uma árvore de cgroup existente para o UID. Não há evidência de processo ou sessão ativa associada.

**Não** reiniciar `systemd-oomd`, remover drop-ins ou alterar configurações para limpar essa listagem. O UID 60578 é externo à árvore do UID 1000 e não invalida a verificação da fase 06.

## 4. Políticas funcionais preservadas

A fase 06 continua válida:
- apenas `app.slice` está monitorada por pressão de memória na árvore do UID 1000;
- limite 60%, duração 10 segundos;
- nenhum monitor de swap na árvore do usuário atual;
- os três drop-ins permanecem exatos e o dry-run os classifica como `KEEP`.

Nenhuma configuração do sistema foi instalada, removida ou alterada durante esta validação.

## 5. Próximo passo: validar o runner integrado

A suíte atual contém testes unitários do runner, mas a execução ponta a ponta de seus modos de diagnóstico no host ainda precisa de evidência.

Executar `tools/migration/003_validar_runner_setup.py`, que chama apenas:
- `setup.py --status`;
- `setup.py --dry-run`.

Nenhum modo de instalação será chamado. Esses comandos podem atualizar logs, lock e metadados privados em `~/.local/state/hypr-setup/`, sem alterar políticas ou drop-ins.

Após analisar o relatório 003, revisar se os contratos de logging, locks, estado e runner estão suficientemente validados para iniciar a migração de uma etapa legada. Não iniciar várias migrações em paralelo.

## 6. Critério de continuidade

O resultado 002 aprova a suíte base e a integração direta da fase 06. A fundação Python como um todo só deve ser considerada pronta para migração da fase 02 depois de aprovado também o teste integrado do runner (relatório 003) e a revisão final do fluxo de privilégios/transações que será necessário para gravar drop-ins de sistema.

**Decisão:** manter todas as políticas aprovadas intactas. Não reabrir fases 06/08 nem modificar a topologia OOMD por causa do UID 60578.
