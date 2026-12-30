# Documentação do projeto

Esta pasta reúne a especificação normativa, o guia da implementação Python e o estado operacional consolidado do projeto Omarchy → CachyOS + Hyprland.

- [SPEC.md](SPEC.md): especificação normativa vigente — políticas, arquitetura, contratos, salvaguardas e plano técnico.
- [README-python-setup.md](README-python-setup.md): mapa da implementação Python, runner, transações e validação.
- [stats/001_estado_consolidado_setup.md](stats/001_estado_consolidado_setup.md): estado operacional completo e consolidado para a continuidade do desenvolvimento.

## Diário de desenvolvimento

A pasta stats/ segue compactação periódica. Após cada compactação, o 001 concentra decisões, evidências, limitações, riscos, pendências e próximo passo. Etapas materiais posteriores são registradas em arquivos 002, 003 etc., em ordem numérica. Quando o conjunto ficar extenso ou redundante, as informações ainda relevantes são incorporadas ao 001 e os incrementais absorvidos são removidos da árvore corrente; o histórico completo permanece no Git. Neste momento, stats/ contém somente o 001.

## Evidências operacionais

Os relatórios de migração e validação ficam em [../log/migration/](../log/migration/) e os relatórios sanitizados de coleta host ficam em [../log/info/](../log/info/). São evidências datadas e não devem ser reescritos. Consulte os READMEs de índice correspondentes antes de procurar relatórios específicos.
