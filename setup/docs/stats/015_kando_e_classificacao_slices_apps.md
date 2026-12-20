# Kando e classificação das slices de aplicativos

## Objetivo

Registrar a classificação acordada para o Kando e esclarecer a função de `app-graphical.slice` no modelo atual. Esta decisão não renomeia slices nem altera os valores de memória já configurados.

## Kando pertence a `app-interactive.slice`

O Kando é um aplicativo de interação direta com o desktop, assim como Rofi, Dolphin, Ghostty e Kitty. Portanto, deve receber o tratamento prioritário da árvore de aplicativos, e não ser tratado como infraestrutura essencial da sessão gráfica.

A classificação de destino do Kando é:

- `app-interactive.slice`;
- prioridade relativa de CPU configurada pela slice (`CPUWeight=300`);
- `IOWeight=300` configurado pela slice, embora sua eficácia proporcional no NVMe permaneça pendente da investigação IOCost/BFQ;
- `ManagedOOMPreference=avoid` nas unidades individuais correspondentes, a ser aplicado/verificado na sincronização da fase 08.

Na inspeção do sistema foram encontrados dois componentes associados ao Kando que precisam ser tratados na migração:

- unidade de serviço `app-Hyprland-kando@.service`, então localizada em `app-graphical.slice`;
- scope `app-menu.kando.Kando-1505.scope`, então localizado em `session-graphical.slice`.

Ambos devem terminar em `app-interactive.slice`. A presença do scope legado em `session-graphical.slice` não significa que o Kando pertença à infraestrutura essencial do desktop; é uma classificação antiga a corrigir.

## Função de `app-graphical.slice`

`app-graphical.slice` é a categoria padrão para aplicativos comuns da árvore `app.slice` que **não** precisam do tratamento prioritário de `app-interactive.slice`.

Exemplos definidos no catálogo atual:

- `app-graphical.slice`: Firefox, Vivaldi e Qimgv;
- `app-interactive.slice`: Kando, Rofi, Dolphin, Ghostty e Kitty.

A regra geral é:

1. Aplicativo comum, sem prioridade especial de interação: `app-graphical.slice`.
2. Aplicativo que precisa de maior responsividade na interação com o desktop: `app-interactive.slice`.
3. Componente essencial da sessão ou do shell: permanece em `session.slice` ou `session-graphical.slice`, conforme sua função; não deve ser colocado em `app-graphical.slice` apenas por ter interface gráfica.

Assim, o termo `graphical` tem sentidos diferentes conforme o ramo: `session-graphical.slice` identifica componentes gráficos essenciais da sessão; `app-graphical.slice` identifica aplicativos comuns, sem prioridade especial.

## Hierarquia e valores atuais

| Slice | MemoryLow | Papel |
|---|---:|---|
| `session.slice` | 1 GiB | Infraestrutura da sessão |
| `session-graphical.slice` | 1 GiB | Shell e componentes gráficos essenciais |
| `app.slice` | 2 GiB | Ancestral e ponto de monitoramento OOMD dos aplicativos |
| `app-graphical.slice` | 1 GiB | Aplicativos comuns |
| `app-interactive.slice` | 1 GiB | Aplicativos prioritários |

Os valores das slices filhas são proteções hierárquicas, não reservas físicas independentes. `session-graphical.slice` está dentro de `session.slice`; as duas slices de aplicativos estão dentro de `app.slice`.

## Escopo desta decisão

Esta classificação é a referência para concluir a fase 08. Não renomear slices nesta versão. Uma eventual mudança de nomenclatura, como substituir `app-graphical`/`app-interactive` por nomes que expressem mais claramente padrão/prioridade, fica reservada para uma segunda versão do projeto.
