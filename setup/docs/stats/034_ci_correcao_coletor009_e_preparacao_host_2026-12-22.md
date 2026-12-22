# Registro de andamento 034 — CI da correção do coletor 009 e preparação final do host

**Data:** 22/12/2026 (UTC)
**Branch-base:** main
**Commit da correção validada:** a50ffa66fb83795e9d081d326ef6f1b5baddfc8e
**GitHub Actions run:** 50938440608
**Job:** python-tests — 157248159994
**Resultado:** success

## 1. Validação automatizada

A correção do ambiente do coletor 009 foi validada no GitHub Actions:
- validação condicional de sintaxe do NEXT.sh: PASS (o arquivo estava intencionalmente ausente nesta etapa intermediária);
- sintaxe do Bash legado da fase 07: PASS;
- compilação de setup/src, setup/tests e setup/tools: PASS;
- suíte completa: **173 testes, OK**.

O teste adicional verifica XDG_RUNTIME_DIR e DBUS_SESSION_BUS_ADDRESS derivados de um UID de teste, a composição exata do ambiente allowlist e a ausência de DISPLAY/WAYLAND_DISPLAY. O coletor não herda o ambiente gráfico completo.

## 2. Preparação final de coleta

Este commit reintroduz o NEXT.sh na raiz. O script apenas verifica que está sendo executado por usuário normal, localiza o coletor 009 versionado e o executa. O coletor produzirá um novo relatório sanitizado em setup/log/info/; relatórios antigos permanecem intactos.

O workflow foi configurado para disparar também quando NEXT.sh mudar. A execução final da CI deve confirmar sua sintaxe no commit que o reintroduz.

## 3. Limites e segurança

- Nenhuma instalação ou reversão da fase 07 foi executada.
- Nenhum drop-in, manifesto, propriedade systemd, cgroup, política sysctl/Udev ou configuração do zram foi alterado.
- O relatório 007 anterior continua preservado como evidência histórica, mas suas falhas de conexão não provam indisponibilidade do user manager porque o coletor ainda não fornecia as variáveis do barramento.
- O relatório anterior declara o manifesto como VALID_COMMITTED e os três drop-ins da fase 07 como EXATOS. A ausência de identidade device/inode no manifesto legado permanece sem solução e não autoriza rollback baseado apenas em conteúdo.

## 4. Próxima ação

Sincronizar o branch main e executar NEXT.sh como usuário normal, sem sudo. A coleta é somente leitura em relação às configurações do sistema; o dry-run Bash legado só será invocado após o preflight que protege o diretório privado, o log e o lock.

Depois, revisar todos os relatórios 007 pela hora interna UTC. Não executar 07_app_memory_slices.sh --install nem --rollback. A migração Python da fase 07 só deve começar após interpretar a nova evidência real do CachyOS.

Este é o último commit antes da intervenção do usuário. Não haverá commits posteriores enquanto a nova coleta estiver pendente.

---

**Fim do registro 034.**
