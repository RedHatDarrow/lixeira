# Documentação do projeto

Esta pasta reúne a especificação normativa, o guia da implementação Python e o estado operacional consolidado do projeto Omarchy → CachyOS + Hyprland.

- [SPEC.md](SPEC.md): especificação normativa vigente — políticas, arquitetura, contratos, salvaguardas e plano de continuidade.
- [README-python-setup.md](README-python-setup.md): mapa da implementação, runner, transações e validação.
- [stats/001_estado_consolidado_setup.md](stats/001_estado_consolidado_setup.md): único documento vivo de estado; condensa os registros antigos 001–082 sem substituir os relatórios originais de `log/`. Atualize-o in-place a cada etapa material. O histórico granular anterior continua no Git.

Os relatórios de migração e validação ficam em `../log/migration/`; os relatórios sanitizados de coleta host ficam em `../log/info/`. São evidências datadas e não devem ser reescritos. A pasta `stats/` deve conter exatamente o único documento 001 acima.
