# 014 — Nomenclatura e prioridade das slices de aplicativos

**Status:** registro de decisão; nenhuma alteração de configuração nesta versão.

## Modelo atual

A arquitetura mantém duas árvores distintas: a infraestrutura da sessão e os aplicativos.

| Slice | `MemoryLow` | Prioridade / política |
|---|---:|---|
| `session.slice` | 1 GiB | Infraestrutura essencial da sessão; `IOWeight` padrão. |
| `session-graphical.slice` | 1 GiB | Componentes gráficos essenciais do desktop; `IOWeight` padrão. |
| `app.slice` | 2 GiB | Ancestral dos aplicativos e ponto de monitoramento da fase 06; `IOWeight` padrão. |
| `app-graphical.slice` | 1 GiB | Aplicativos gráficos de prioridade padrão; `IOWeight` padrão. |
| `app-interactive.slice` | 1 GiB | Aplicativos interativos prioritários; `CPUWeight=300` e `IOWeight=300`. |

Os ancestrais do gerenciador do usuário (`user.slice`, `user-<UID>.slice` e `user@<UID>.service`) têm orçamento `MemoryLow=4 GiB`. As proteções são hierárquicas: os valores dos filhos não são somados novamente ao consumo/proteção do pai.

## Significado dos nomes

O sufixo `graphical` não significa a mesma coisa conceitual nas duas árvores:

- **`session-graphical.slice`** identifica componentes gráficos que fazem parte da infraestrutura essencial da sessão, atualmente Noctalia e Quickshell.
- **`app-graphical.slice`** identifica aplicativos gráficos comuns, sem a prioridade adicional de responsividade.
- **`app-interactive.slice`** identifica ferramentas usadas diretamente para interagir com o desktop e que recebem prioridade relativa maior.

Assim, no modelo atual, **`interactive` é o grupo prioritário; `graphical` é o grupo padrão de aplicativos**. O nome `session-graphical` descreve a natureza do componente dentro da sessão, não a prioridade de um aplicativo.

## Classificação pretendida dos aplicativos

| Grupo | Aplicativos |
|---|---|
| `session-graphical` | Noctalia, Quickshell |
| `app-interactive` — prioritários | Rofi, Dolphin, Ghostty, Kitty |
| `app-graphical` — padrão | Kando, Firefox, Vivaldi, Qimgv |

Esta tabela descreve a classificação pretendida no catálogo. A sincronização da fase 08 ainda precisa ser concluída e validada para que todas as unidades e scopes efetivos correspondam a ela. Em particular, o serviço do Kando já foi observado em `app-graphical.slice`, mas seu scope legado ainda apareceu em `session-graphical.slice` na coleta anterior.

## Como a prioridade é expressa

`app-interactive.slice` recebe `CPUWeight=300` e `IOWeight=300`, enquanto `app-graphical.slice` permanece nos valores padrão. As unidades individuais dos aplicativos interativos também deverão receber `ManagedOOMPreference=avoid` pela sincronização da fase 08, conforme a política do catálogo.

**Nota sobre I/O:** `IOWeight=300` está configurado na slice interativa, mas sua eficácia proporcional no NVMe principal ainda não foi demonstrada. O estudo e a eventual ativação de IOCost para o NVMe foram adiados e não fazem parte desta etapa. A configuração de `IOWeight` não deve ser interpretada como garantia de prioridade efetiva no NVMe.

A política de monitoramento OOMD da fase 06 permanece em `app.slice` e não deve ser alterada por esta decisão.

## Possível segunda versão: nomenclatura mais explícita

Foi identificada uma ambiguidade: `session-graphical` nomeia o tipo de componente, enquanto `app-graphical` atualmente representa aplicativos de prioridade padrão. Para uma segunda versão do projeto, considerar a substituição de:

- `app-interactive.slice` por **`app-priority.slice`**;
- `app-graphical.slice` por **`app-standard.slice`**.

Esses nomes expressariam diretamente a distinção de prioridade e evitariam confundir natureza gráfica com prioridade de execução.

**Decisão atual:** não renomear slices nem modificar scripts, catálogo ou drop-ins nesta versão. Manter `app-interactive.slice` como prioritária e `app-graphical.slice` como padrão. Reavaliar a nomenclatura em uma segunda versão, com migração coordenada de scripts, catálogo, unidades, scopes, validações, rollback e documentação.
