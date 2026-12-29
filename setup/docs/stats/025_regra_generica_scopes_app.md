# Regra genérica para unidades app-*.service e app-*.scope

**Data:** 29/12/2026  
**Relatório host:** log/info/027_auditar_scopes_process_cgroups_20261229T093838_262026Z.txt  
**Escopo desta etapa:** corrigir a arquitetura normativa e registrar a análise da coleta; sem alteração do catálogo ou da configuração host.

## Contexto

A auditoria 027 foi executada após a correção do symlink PROJETO. O relatório sanitizado registrou quatro scopes candidatos, quatro scopes com processos associados e cinco associações totais. Não houve falhas, ambiguidades, mudança de identidade/cgroup durante a correlação ou alteração de unidade, processo, cgroup ou configuração.

O relatório não persiste nomes de unidades nem rótulos comm. A saída local, fornecida no terminal durante a execução, permitiu revisar temporariamente as quatro famílias: app-desktop\x2dplus-*.scope, uruntime-AppManager-*.scope, tmux-spawn-<UUID>.scope e uruntime-fuse-AppManager-*.scope.

## Correção da arquitetura

O catálogo não deve exigir cadastro individual de cada aplicativo gráfico. A regra padrão é baseada na família de unidade systemd:

1. **app-*.service → graphical:** regra genérica já implementada em app-.service.d/10-cachyos-app-defaults.conf e confirmada no systemd 262.
2. **app-*.scope → graphical:** regra genérica equivalente é a arquitetura aprovada. A implementação permanece pendente de um teste isolado no systemd 262 que confirme a aplicação dos drop-ins de prefixo a scopes e a precedência dos overrides.
3. **Exceções:** interactive e session_graphical continuam exigindo overrides específicos para unidades que realmente pertencem a esses grupos.
4. **Unidades com outros prefixos:** não são abrangidas por app-.service/app-.scope e devem ser avaliadas com base na unidade real e na slice efetiva. Não criar prefixos genéricos por semelhança nominal.

Depois de validar e implementar app-.scope, os registros individuais de scopes app-* do grupo graphical tornam-se redundantes e devem ser removidos do catálogo. Os padrões específicos de interactive/session_graphical permanecem. O catálogo passa a representar principalmente exceções, enquanto a família app-* herda automaticamente graphical.

## Análise das famílias observadas

### Desktop Plus

A unidade app-desktop\x2dplus-*.scope pertence ao Desktop Plus, cliente gráfico de Git. O nome começa com app-; portanto, ficará coberto pelo padrão graphical assim que app-.scope for validado e implementado. Não deve ser acrescentado como aplicativo individual ao TOML apenas para receber o grupo padrão.

Referência: https://flathub.org/en/apps/org.desktop_plus.desktop-plus

### AppManager e uruntime

As unidades uruntime-AppManager-*.scope e uruntime-fuse-AppManager-*.scope estão associadas ao AppManager e ao runtime auxiliar. O AppManager é uma aplicação gráfica para instalar/gerenciar AppImages e usa uma variante de uruntime; o uruntime fornece a execução/montagem de imagens com FUSE.

Esses nomes não começam com app-, logo não são abrangidos pelo padrão genérico proposto. Não foi tomada decisão de grupo nem adicionada regra específica nesta etapa. Uma eventual regra dependerá da análise da Slice efetiva e da confirmação de que o helper precisa ser reposicionado.

Referências:
- https://github.com/kem-a/AppManager
- https://github.com/VHSgunzo/uruntime

### tmux

A unidade tmux-spawn-<UUID>.scope representa um scope transitório criado para uma pane do tmux, não um aplicativo independente. A integração systemd do tmux tenta definir Slice a partir da user slice do processo pai com sd_pid_get_user_slice(parent_pid), usando app-tmux.slice como fallback.

Portanto, tmux-spawn não deve receber uma slice fixa graphical ou interactive nem uma regra ampla por prefixo. A slice deve acompanhar o servidor tmux que criou a pane.

Referência do código upstream: https://github.com/tmux/tmux/blob/master/compat/systemd.c

## Estado do catálogo e implementação

O catálogo atual permanece com onze aplicações, seis regras de scope e default_group=graphical. A instalação fase 09 mais recente terminou com 14 drop-ins EXACT, journal identity-v3 COMMITTED e daemon-reload confirmado. Nenhuma reinstalação é necessária para esta etapa documental.

O código atual gera e verifica a regra genérica apenas para app-*.service; não gera nem verifica o equivalente de scopes. A SPEC foi atualizada para tornar explícita a arquitetura desejada e a condição de validação que separa a decisão normativa da implementação efetiva.

## Próxima etapa

Executar uma prova isolada e não destrutiva no systemd 262 para app-.scope.d. O teste deverá verificar DropInPaths, Slice, ManagedOOMPreference, precedência de um override mais específico para uma unidade interativa e controles negativos para nomes fora de app-.scope.

Somente após PASS será implementada a regra genérica de scopes em src/08_app_policy.py, matcher/runtime, auditoria, preflight, instalador e testes. Em seguida, serão removidas do TOML as entradas graphical app-*.scope redundantes. Até lá, não adicionar Desktop Plus nem outros aplicativos gráficos ao catálogo individualmente.

## Estado desta etapa

- SPEC atualizada para a versão 2.57.
- Índice de documentação atualizado com este registro.
- Nenhuma mudança em data/app-policy.toml, código, drop-ins ou configuração host.
- Relatório 027 preservado como evidência histórica.
- NEXT.sh removido porque a coleta foi concluída e não há ação host pendente nesta etapa.