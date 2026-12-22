# Documentação do projeto

Esta pasta reúne a especificação normativa, o guia da implementação Python e o diário técnico consolidado da migração Omarchy → CachyOS + Hyprland.

- [SPEC.md](SPEC.md): especificação normativa; define políticas, contratos, arquitetura e salvaguardas.
- [README-python-setup.md](README-python-setup.md): mapa do código Python, componentes, CLI, runner e validação.
- [stats/001_sintese_consolidada_estado_projeto_2026-12-20.md](stats/001_sintese_consolidada_estado_projeto_2026-12-20.md): único diário técnico vivo. Consolida os registros históricos 001–072, arquitetura, políticas, implementações, testes, CI, evidências host, falhas, riscos e continuidade.

A pasta stats/ deve conter somente o arquivo 001. Toda mudança material recebe nova entrada datada dentro dele, no mesmo commit das alterações que descreve. Não criar arquivos 002, 003 ou seguintes. As versões anteriores permanecem no histórico Git.

Os relatórios ficam separados: tools/migration/ grava em log/migration/; coletores sanitizados em tools/info/ gravam em log/info/. Não editar relatórios antigos nem incluir credenciais/dados pessoais.
