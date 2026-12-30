# Documentação do projeto

Esta pasta reúne a especificação normativa, o guia da implementação Python e o estado operacional consolidado do projeto Omarchy → CachyOS + Hyprland.

- [SPEC.md](SPEC.md): especificação normativa vigente — políticas, arquitetura, contratos, salvaguardas e plano técnico.
- [README-python-setup.md](README-python-setup.md): mapa da implementação Python, runner, transações e validação.
- [stats/001_estado_consolidado_setup.md](stats/001_estado_consolidado_setup.md): base consolidada de decisões, evidências e pendências.
- [stats/002_plano_ensaio_controlado_memorylow_oomd.md](stats/002_plano_ensaio_controlado_memorylow_oomd.md): desenho inicial do ensaio MemoryLow/OOMD; não autorizado para execução.
- [stats/003_reconciliacao_documental_spec_3_03.md](stats/003_reconciliacao_documental_spec_3_03.md): reconciliação documental da SPEC 3.03.

## Diário de desenvolvimento

A pasta stats/ segue compactação periódica. Após cada compactação, o 001 concentra decisões, evidências, limitações, riscos, pendências e próximo passo. Etapas materiais posteriores são registradas em arquivos 002, 003 etc., em ordem numérica. Quando o conjunto ficar extenso ou redundante, as informações ainda relevantes são incorporadas ao 001 e os incrementais absorvidos são removidos da árvore corrente; o histórico completo permanece no Git. Neste momento, stats/ contém a base 001 e os incrementais 002 e 003. O 002 registra o desenho inicial do ensaio MemoryLow/OOMD, ainda não autorizado para execução; o 003 registra esta reconciliação documental. O próximo registro material será 004.

## Evidências operacionais

Os relatórios de migração e validação ficam em [../log/migration/](../log/migration/) e os relatórios sanitizados de coleta host ficam em [../log/info/](../log/info/). São evidências datadas e não devem ser reescritos. Consulte os READMEs de índice correspondentes antes de procurar relatórios específicos.
