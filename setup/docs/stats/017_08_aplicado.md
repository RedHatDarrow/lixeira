~/pessoal/github/
dotfiles
/hypr/setup/tools/
· · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · ·
❯
 ..
 master
 18 ✘ 1 󰼈 12 󰄝 2 ✓
󰌠 python
󰈺
~/pessoal/github/
dotfiles
/hypr/setup/
· · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · ·
❯
 bash
 master
 18 ✘ 1 󰼈 12 󰄝 2 ✓
󰌠 python
󰈺
~/pessoal/github/
dotfiles
/hypr/setup/
· · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · ·
❯
  python3 08_app_policy.py validate Catálogo válido: 10 aplicativos, 3 grupos. python3 08_app_policy.py list ID          GRUPO               APLICATIVO / UNIDADES ----------  ------------------  ------------------------------------------------------------ dolphin     interactive         Dolphin — app-Hyprland-dolphin@.service firefox     graphical           Firefox — usa o padrão app-*.service; mapear explicitamente se gerar outro nome/scope ghostty     interactive         Ghostty — app-Hyprland-ghostty@.service kando       interactive         Kando — app-Hyprland-kando@.service, app-menu.kando.Kando-.scope kitty       interactive         Kitty — app-Hyprland-kitty@.service noctalia    session_graphical   Noctalia — app-Hyprland-noctalia@.service qimgv       graphical           Qimgv — app-qimgv@.service quickshell  session_graphical   Quickshell — app-Hyprland-qs@.service rofi        interactive         Rofi — app-Hyprland-rofi@.service vivaldi     graphical           Vivaldi — usa o padrão app-*.service; mapear explicitamente se gerar outro nome/scope python3 08_app_policy.py units Unidades do gerenciador do usuário relevantes para apps/sessão:    Slice=app-graphical.slice  OOM=none   MainPID=443872  ControlGroup=/user.slice/user-1000.slice//app.slice/app-graphical.slice/   Description=ghostty    Slice=app-graphical.slice  OOM=none   MainPID=1505  ControlGroup=/user.slice/user-1000.slice//app.slice/app-graphical.slice/   Description=kando    Slice=app-graphical.slice  OOM=none   MainPID=1506  ControlGroup=/user.slice/user-1000.slice//app.slice/app-graphical.slice/   Description=kitty    Slice=app-graphical.slice  OOM=none   MainPID=1507  ControlGroup=/user.slice/user-1000.slice//app.slice/app-graphical.slice/   Description=noctalia    Slice=app-graphical.slice  OOM=none   MainPID=1509  ControlGroup=/user.slice/user-1000.slice//app.slice/app-graphical.slice/   Description=play-with-mpv    Slice=app-graphical.slice  OOM=none   MainPID=1513  ControlGroup=/user.slice/user-1000.slice//app.slice/app-graphical.slice/   Description=qs    Slice=app-graphical.slice  OOM=none   MainPID=14123  ControlGroup=/user.slice/user-1000.slice//app.slice/app-graphical.slice/   Description=spotify    Slice=app-graphical.slice  OOM=none   MainPID=286941  ControlGroup=/user.slice/user-1000.slice//app.slice/app-graphical.slice/   Description=Vivaldi    Slice=app-graphical.slice  OOM=none   MainPID=1516  ControlGroup=/user.slice/user-1000.slice//app.slice/app-graphical.slice/   Description=AppManager Background Updater app-com.vivaldi.Vivaldi-286941.scope   Slice=app.slice  OOM=none   MainPID=?  ControlGroup=/user.slice/user-1000.slice//app.slice/app-com.vivaldi.Vivaldi-286941.scope   Description=app-com.vivaldi.Vivaldi-286941.scope app-geoclue\x2ddemo\   Slice=app-graphical.slice  OOM=none   MainPID=1576  ControlGroup=/user.slice/user-1000.slice//app.slice/app-graphical.slice/app-geoclue\x2ddemo\   Description=Geoclue Demo agent app-gnome\x2dkeyring\   Slice=app-graphical.slice  OOM=none   MainPID=0  ControlGroup=   Description=Certificate and Key Storage app-gnome\x2dkeyring\   Slice=app-graphical.slice  OOM=none   MainPID=0  ControlGroup=   Description=Secret Storage Service app-gnome\x2dnoctalia\x2dsession\   Slice=app-graphical.slice  OOM=none   MainPID=0  ControlGroup=   Description=GNOME / Noctalia Session Switch app-menu.kando.Kando-1505.scope   Slice=session-graphical.slice  OOM=none   MainPID=?  ControlGroup=/user.slice/user-1000.slice//session.slice/session-graphical.slice/app-menu.kando.Kando-1505.scope   Description=app-menu.kando.Kando-1505.scope app-org.chromium.Chromium-14123.scope   Slice=app.slice  OOM=none   MainPID=?  ControlGroup=/user.slice/user-1000.slice//app.slice/app-org.chromium.Chromium-14123.scope   Description=app-org.chromium.Chromium-14123.scope    Slice=app-graphical.slice  OOM=none   MainPID=0  ControlGroup=   Description=gnome-disk-utility notification plugin for GNOME Settings Daemon app-xapp\x2dsn\   Slice=app-graphical.slice  OOM=none   MainPID=0  ControlGroup=   Description=xapp-sn-watcher at-spi-dbus-bus.service   Slice=session.slice  OOM=none   MainPID=2311  ControlGroup=/user.slice/user-1000.slice//session.slice/at-spi-dbus-bus.service   Description=Accessibility services bus dbus-:   Slice=app-dbus\x2d:1.30\x2dorg.a11y.atspi.Registry.slice  OOM=none   MainPID=2324  ControlGroup=/user.slice/user-1000.slice//app.slice/app-dbus\x2d:1.30\x2dorg.a11y.atspi.Registry.slice/dbus-:   Description=dbus-: dbus-broker.service   Slice=session.slice  OOM=none   MainPID=1023  ControlGroup=/user.slice/user-1000.slice//session.slice/dbus-broker.service   Description=D-Bus User Message Bus dconf.service   Slice=app.slice  OOM=none   MainPID=1420  ControlGroup=/user.slice/user-1000.slice//app.slice/dconf.service   Description=User preferences database dirmngr.service   Slice=app.slice  OOM=none   MainPID=0  ControlGroup=   Description=GnuPG network certificate management daemon flatpak-session-helper.service   Slice=app.slice  OOM=none   MainPID=26319  ControlGroup=/user.slice/user-1000.slice//app.slice/flatpak-session-helper.service   Description=flatpak session helper gnome-keyring-daemon.service   Slice=app.slice  OOM=none   MainPID=1018  ControlGroup=/user.slice/user-1000.slice//app.slice/gnome-keyring-daemon.service   Description=GNOME Keyring daemon gpg-agent.service   Slice=app.slice  OOM=none   MainPID=0  ControlGroup=   Description=GnuPG cryptographic agent and passphrase cache gvfs-daemon.service   Slice=session.slice  OOM=none   MainPID=1411  ControlGroup=/user.slice/user-1000.slice//session.slice/gvfs-daemon.service   Description=Virtual filesystem service gvfs-metadata.service   Slice=session.slice  OOM=none   MainPID=3497  ControlGroup=/user.slice/user-1000.slice//session.slice/gvfs-metadata.service   Description=Virtual filesystem metadata service gvfs-udisks2-volume-monitor.service   Slice=session.slice  OOM=none   MainPID=2336  ControlGroup=/user.slice/user-1000.slice//session.slice/gvfs-udisks2-volume-monitor.service   Description=Virtual filesystem service - disk device monitor keyboxd.service   Slice=app.slice  OOM=none   MainPID=0  ControlGroup=   Description=GnuPG public key management service kitty-1506-0.scope   Slice=app-graphical.slice  OOM=none   MainPID=?  ControlGroup=/user.slice/user-1000.slice//app.slice/app-graphical.slice/kitty-1506-0.scope   Description=kitty child process: 3120 launched by: 1506 p11-kit-server.service   Slice=app.slice  OOM=none   MainPID=0  ControlGroup=   Description=p11-kit server pipewire-pulse.service   Slice=session.slice  OOM=none   MainPID=7980  ControlGroup=/user.slice/user-1000.slice//session.slice/pipewire-pulse.service   Description=PipeWire PulseAudio pipewire.service   Slice=session.slice  OOM=none   MainPID=2904  ControlGroup=/user.slice/user-1000.slice//session.slice/pipewire.service   Description=PipeWire Multimedia Service skwd-walld.service   Slice=session.slice  OOM=none   MainPID=1015  ControlGroup=/user.slice/user-1000.slice//session.slice/skwd-walld.service   Description=Skwd Deck wallpaper service systemd-importd.service   Slice=app.slice  OOM=none   MainPID=0  ControlGroup=   Description=Disk Image Download Service systemd-machined.service   Slice=app.slice  OOM=none   MainPID=0  ControlGroup=   Description=Virtual Machine and Container Registration Service tmux-spawn-177d9cea-c6d9-42f8-b44a-5b7c5c3bed7d.scope   Slice=session.slice  OOM=none   MainPID=?  ControlGroup=/user.slice/user-1000.slice//session.slice/tmux-spawn-177d9cea-c6d9-42f8-b44a-5b7c5c3bed7d.scope   Description=tmux child pane 113119 launched by process 96313 tmux-spawn-87e72ae9-d3ca-428c-bc8b-d877238ab4f9.scope   Slice=session.slice  OOM=none   MainPID=?  ControlGroup=/user.slice/user-1000.slice//sess

O dry-run está aprovado. O catálogo está completo e o gerador identificou corretamente as nove operações previstas.
1. O que será instalado
Operação	Quantidade
Regra genérica para app-*.service	1
Políticas específicas de serviços	7
Política do scope do Kando	1
Remoção do drop-in legado do Kando	1
As políticas específicas estão corretas:
- Dolphin, Ghostty, Kando, Kitty e Rofi → app-interactive.slice, avoid.
- Noctalia e Quickshell → session-graphical.slice, none.
- Demais serviços app-*.service → app-graphical.slice, none.
Firefox, Vivaldi e Qimgv ficam cobertos pela regra genérica. Não são necessários drop-ins individuais.



O dry-run da fase 08 já está aprovado. Pode executar:
python3 08_app_policy.py sync --install


Depois, verificamos:
python3 08_app_policy.py sync --status
python3 08_app_policy.py units


O objetivo é confirmar Rofi e Kando em app-interactive.slice e Noctalia e Quickshell em session-graphical.slice.


~/pessoal/github/dotfiles/hypr/setup/ · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · ·
❯ python3 08_app_policy.py sync --install
Catálogo: /home/pessoal/github/dotfiles/hypr/setup/data/app-policy.toml
Diretório systemd: /home/rhd/.config/systemd/user
Regra genérica: /home/rhd/.config/systemd/user/app-.service.d/10-cachyos-app-defaults.conf
Drop-ins desejados: 9
Aplicativos cadastrados: 10

[CRIAR] /home/rhd/.config/systemd/user/app-.service.d/10-cachyos-app-defaults.conf

[CRIAR] /home/rhd/.config/systemd/user/app-Hyprland-dolphin@.service.d/90-cachyos-app-policy.conf

[CRIAR] /home/rhd/.config/systemd/user/app-Hyprland-ghostty@.service.d/90-cachyos-app-policy.conf

[CRIAR] /home/rhd/.config/systemd/user/app-Hyprland-kando@.service.d/90-cachyos-app-policy.conf

[CRIAR] /home/rhd/.config/systemd/user/app-Hyprland-kitty@.service.d/90-cachyos-app-policy.conf

[CRIAR] /home/rhd/.config/systemd/user/app-Hyprland-noctalia@.service.d/90-cachyos-app-policy.conf

[CRIAR] /home/rhd/.config/systemd/user/app-Hyprland-qs@.service.d/90-cachyos-app-policy.conf

[CRIAR] /home/rhd/.config/systemd/user/app-Hyprland-rofi@.service.d/90-cachyos-app-policy.conf

[CRIAR] /home/rhd/.config/systemd/user/app-menu.kando.Kando-.scope.d/90-cachyos-app-policy.conf
[MIGRAR/REMOVER] /home/rhd/.config/systemd/user/app-menu.kando.Kando-.scope.d/20-session-graphical.conf (drop-in legado conhecido do Kando)

SUCCESS: drop-ins sincronizados a partir do catálogo.
Manifesto: /home/rhd/.local/state/hypr-setup/app-policy/manifest.json
Rollback da última sincronização: /home/rhd/.local/state/hypr-setup/app-policy/last-transaction.json

~/pessoal/github/dotfiles/hypr/setup/ · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · ·
❯ python3 08_app_policy.py sync --status
python3 08_app_policy.py units
Catálogo: /home/pessoal/github/dotfiles/hypr/setup/data/app-policy.toml
Diretório systemd: /home/rhd/.config/systemd/user
Regra genérica: /home/rhd/.config/systemd/user/app-.service.d/10-cachyos-app-defaults.conf
Drop-ins desejados: 9
Aplicativos cadastrados: 10

[MANTER] /home/rhd/.config/systemd/user/app-.service.d/10-cachyos-app-defaults.conf

[MANTER] /home/rhd/.config/systemd/user/app-Hyprland-dolphin@.service.d/90-cachyos-app-policy.conf

[MANTER] /home/rhd/.config/systemd/user/app-Hyprland-ghostty@.service.d/90-cachyos-app-policy.conf

[MANTER] /home/rhd/.config/systemd/user/app-Hyprland-kando@.service.d/90-cachyos-app-policy.conf

[MANTER] /home/rhd/.config/systemd/user/app-Hyprland-kitty@.service.d/90-cachyos-app-policy.conf

[MANTER] /home/rhd/.config/systemd/user/app-Hyprland-noctalia@.service.d/90-cachyos-app-policy.conf

[MANTER] /home/rhd/.config/systemd/user/app-Hyprland-qs@.service.d/90-cachyos-app-policy.conf

[MANTER] /home/rhd/.config/systemd/user/app-Hyprland-rofi@.service.d/90-cachyos-app-policy.conf

[MANTER] /home/rhd/.config/systemd/user/app-menu.kando.Kando-.scope.d/90-cachyos-app-policy.conf
Manifesto: válido; 9 drop-ins gerenciados.
  OK       /home/rhd/.config/systemd/user/app-.service.d/10-cachyos-app-defaults.conf
  OK       /home/rhd/.config/systemd/user/app-Hyprland-dolphin@.service.d/90-cachyos-app-policy.conf
  OK       /home/rhd/.config/systemd/user/app-Hyprland-ghostty@.service.d/90-cachyos-app-policy.conf
  OK       /home/rhd/.config/systemd/user/app-Hyprland-kando@.service.d/90-cachyos-app-policy.conf
  OK       /home/rhd/.config/systemd/user/app-Hyprland-kitty@.service.d/90-cachyos-app-policy.conf
  OK       /home/rhd/.config/systemd/user/app-Hyprland-noctalia@.service.d/90-cachyos-app-policy.conf
  OK       /home/rhd/.config/systemd/user/app-Hyprland-qs@.service.d/90-cachyos-app-policy.conf
  OK       /home/rhd/.config/systemd/user/app-Hyprland-rofi@.service.d/90-cachyos-app-policy.conf
  OK       /home/rhd/.config/systemd/user/app-menu.kando.Kando-.scope.d/90-cachyos-app-policy.conf
Última transação: committed=True (rollback disponível)
Unidades do gerenciador do usuário relevantes para apps/sessão:
app-Hyprland-ghostty@807f2efd49f51b07.service
  Slice=app-interactive.slice  OOM=avoid
  MainPID=443872  ControlGroup=/user.slice/user-1000.slice/user@1000.service/app.slice/app-graphical.slice/app-Hyprland-ghostty@807f2efd49f51b07.service
  Description=ghostty
app-Hyprland-kando@fa00e7c89ae62348.service
  Slice=app-interactive.slice  OOM=avoid
  MainPID=1505  ControlGroup=/user.slice/user-1000.slice/user@1000.service/app.slice/app-graphical.slice/app-Hyprland-kando@fa00e7c89ae62348.service
  Description=kando
app-Hyprland-kitty@a1c7da91e83dd944.service
  Slice=app-interactive.slice  OOM=avoid
  MainPID=1506  ControlGroup=/user.slice/user-1000.slice/user@1000.service/app.slice/app-graphical.slice/app-Hyprland-kitty@a1c7da91e83dd944.service
  Description=kitty
app-Hyprland-noctalia@29c21c370e251005.service
  Slice=session-graphical.slice  OOM=none
  MainPID=1507  ControlGroup=/user.slice/user-1000.slice/user@1000.service/app.slice/app-graphical.slice/app-Hyprland-noctalia@29c21c370e251005.service
  Description=noctalia
app-Hyprland-play-with-mpv@667509015cdccbfa.service
  Slice=app-graphical.slice  OOM=none
  MainPID=1509  ControlGroup=/user.slice/user-1000.slice/user@1000.service/app.slice/app-graphical.slice/app-Hyprland-play-with-mpv@667509015cdccbfa.service
  Description=play-with-mpv
app-Hyprland-qs@d817295ca85389c3.service
  Slice=session-graphical.slice  OOM=none
  MainPID=1513  ControlGroup=/user.slice/user-1000.slice/user@1000.service/app.slice/app-graphical.slice/app-Hyprland-qs@d817295ca85389c3.service
  Description=qs
app-Hyprland-spotify@1f6f5e08af42735c.service
  Slice=app-graphical.slice  OOM=none
  MainPID=14123  ControlGroup=/user.slice/user-1000.slice/user@1000.service/app.slice/app-graphical.slice/app-Hyprland-spotify@1f6f5e08af42735c.service
  Description=spotify
app-Hyprland-vivaldi-stable@1e9898cdc704ceaf.service
  Slice=app-graphical.slice  OOM=none
  MainPID=286941  ControlGroup=/user.slice/user-1000.slice/user@1000.service/app.slice/app-graphical.slice/app-Hyprland-vivaldi-stable@1e9898cdc704ceaf.service
  Description=Vivaldi
app-com.github.AppManager@autostart.service
  Slice=app-graphical.slice  OOM=none
  MainPID=1516  ControlGroup=/user.slice/user-1000.slice/user@1000.service/app.slice/app-graphical.slice/app-com.github.AppManager@autostart.service
  Description=AppManager Background Updater
app-com.vivaldi.Vivaldi-286941.scope
  Slice=app.slice  OOM=none
  MainPID=?  ControlGroup=/user.slice/user-1000.slice/user@1000.service/app.slice/app-com.vivaldi.Vivaldi-286941.scope
  Description=app-com.vivaldi.Vivaldi-286941.scope
app-geoclue\x2ddemo\x2dagent@autostart.service
  Slice=app-graphical.slice  OOM=none
  MainPID=1576  ControlGroup=/user.slice/user-1000.slice/user@1000.service/app.slice/app-graphical.slice/app-geoclue\x2ddemo\x2dagent@autostart.service
  Description=Geoclue Demo agent
app-gnome\x2dkeyring\x2dpkcs11@autostart.service
  Slice=app-graphical.slice  OOM=none
  MainPID=0  ControlGroup=
  Description=Certificate and Key Storage
app-gnome\x2dkeyring\x2dsecrets@autostart.service
  Slice=app-graphical.slice  OOM=none
  MainPID=0  ControlGroup=
  Description=Secret Storage Service
app-gnome\x2dnoctalia\x2dsession\x2drepair@autostart.service
  Slice=app-graphical.slice  OOM=none
  MainPID=0  ControlGroup=
  Description=GNOME / Noctalia Session Switch
app-menu.kando.Kando-1505.scope
  Slice=app-interactive.slice  OOM=avoid
  MainPID=?  ControlGroup=/user.slice/user-1000.slice/user@1000.service/session.slice/session-graphical.slice/app-menu.kando.Kando-1505.scope
  Description=app-menu.kando.Kando-1505.scope
app-org.chromium.Chromium-14123.scope
  Slice=app.slice  OOM=none
  MainPID=?  ControlGroup=/user.slice/user-1000.slice/user@1000.service/app.slice/app-org.chromium.Chromium-14123.scope
  Description=app-org.chromium.Chromium-14123.scope
app-org.gnome.SettingsDaemon.DiskUtilityNotify@autostart.service
  Slice=app-graphical.slice  OOM=none
  MainPID=0  ControlGroup=
  Description=gnome-disk-utility notification plugin for GNOME Settings Daemon
app-xapp\x2dsn\x2dwatcher@autostart.service
  Slice=app-graphical.slice  OOM=none
  MainPID=0  ControlGroup=
  Description=xapp-sn-watcher
at-spi-dbus-bus.service
  Slice=session.slice  OOM=none
  MainPID=2311  ControlGroup=/user.slice/user-1000.slice/user@1000.service/session.slice/at-spi-dbus-bus.service
  Description=Accessibility services bus
dbus-:1.30-org.a11y.atspi.Registry@0.service
  Slice=app-dbus\x2d:1.30\x2dorg.a11y.atspi.Registry.slice  OOM=none
  MainPID=2324  ControlGroup=/user.slice/user-1000.slice/user@1000.service/app.slice/app-dbus\x2d:1.30\x2dorg.a11y.atspi.Registry.slice/dbus-:1.30-org.a11y.atspi.Registry@0.service
  Description=dbus-:1.30-org.a11y.atspi.Registry@0.service
dbus-broker.service
  Slice=session.slice  OOM=none
  MainPID=1023  ControlGroup=/user.slice/user-1000.slice/user@1000.service/session.slice/dbus-broker.service
  Description=D-Bus User Message Bus
dconf.service
  Slice=app.slice  OOM=none
  MainPID=1420  ControlGroup=/user.slice/user-1000.slice/user@1000.service/app.slice/dconf.service
  Description=User preferences database
dirmngr.service
  Slice=app.slice  OOM=none
  MainPID=0  ControlGroup=
  Description=GnuPG network certificate management daemon
flatpak-session-helper.service
  Slice=app.slice  OOM=none
  MainPID=26319  ControlGroup=/user.slice/user-1000.slice/user@1000.service/app.slice/flatpak-session-helper.service
  Description=flatpak session helper
gnome-keyring-daemon.service
  Slice=app.slice  OOM=none
  MainPID=1018  ControlGroup=/user.slice/user-1000.slice/user@1000.service/app.slice/gnome-keyring-daemon.service
  Description=GNOME Keyring daemon
gpg-agent.service
  Slice=app.slice  OOM=none
  MainPID=0  ControlGroup=
  Description=GnuPG cryptographic agent and passphrase cache
gvfs-daemon.service
  Slice=session.slice  OOM=none
  MainPID=1411  ControlGroup=/user.slice/user-1000.slice/user@1000.service/session.slice/gvfs-daemon.service
  Description=Virtual filesystem service
gvfs-metadata.service
  Slice=session.slice  OOM=none
  MainPID=3497  ControlGroup=/user.slice/user-1000.slice/user@1000.service/session.slice/gvfs-metadata.service
  Description=Virtual filesystem metadata service
gvfs-udisks2-volume-monitor.service
  Slice=session.slice  OOM=none
  MainPID=2336  ControlGroup=/user.slice/user-1000.slice/user@1000.service/session.slice/gvfs-udisks2-volume-monitor.service
  Description=Virtual filesystem service - disk device monitor
keyboxd.service
  Slice=app.slice  OOM=none
  MainPID=0  ControlGroup=
  Description=GnuPG public key management service
kitty-1506-0.scope
  Slice=app-graphical.slice  OOM=none
  MainPID=?  ControlGroup=/user.slice/user-1000.slice/user@1000.service/app.slice/app-graphical.slice/kitty-1506-0.scope
  Description=kitty child process: 3120 launched by: 1506
p11-kit-server.service
  Slice=app.slice  OOM=none
  MainPID=0  ControlGroup=
  Description=p11-kit server
pipewire-pulse.service
  Slice=session.slice  OOM=none
  MainPID=7980  ControlGroup=/user.slice/user-1000.slice/user@1000.service/session.slice/pipewire-pulse.service
  Description=PipeWire PulseAudio
pipewire.service
  Slice=session.slice  OOM=none
  MainPID=2904  ControlGroup=/user.slice/user-1000.slice/user@1000.service/session.slice/pipewire.service
  Description=PipeWire Multimedia Service
skwd-walld.service
  Slice=session.slice  OOM=none
  MainPID=1015  ControlGroup=/user.slice/user-1000.slice/user@1000.service/session.slice/skwd-walld.service
  Description=Skwd Deck wallpaper service
systemd-importd.service
  Slice=app.slice  OOM=none
  MainPID=0  ControlGroup=
  Description=Disk Image Download Service
systemd-machined.service
  Slice=app.slice  OOM=none
  MainPID=0  ControlGroup=
  Description=Virtual Machine and Container Registration Service
tmux-spawn-177d9cea-c6d9-42f8-b44a-5b7c5c3bed7d.scope
  Slice=session.slice  OOM=none
  MainPID=?  ControlGroup=/user.slice/user-1000.slice/user@1000.service/session.slice/tmux-spawn-177d9cea-c6d9-42f8-b44a-5b7c5c3bed7d.scope
  Description=tmux child pane 113119 launched by process 96313
tmux-spawn-87e72ae9-d3ca-428c-bc8b-d877238ab4f9.scope
  Slice=session.slice  OOM=none
  MainPID=?  ControlGroup=/user.slice/user-1000.slice/user@1000.service/session.slice/tmux-spawn-87e72ae9-d3ca-428c-bc8b-d877238ab4f9.scope
  Description=tmux child pane 96644 launched by process 96313
tmux-spawn-c8843fad-f69c-4995-80fe-056d99a181b8.scope
  Slice=session.slice  OOM=none
  MainPID=?  ControlGroup=/user.slice/user-1000.slice/user@1000.service/session.slice/tmux-spawn-c8843fad-f69c-4995-80fe-056d99a181b8.scope
  Description=tmux child pane 251857 launched by process 96313
wayland-wm-env@hyprland.desktop.service
  Slice=session.slice  OOM=none
  MainPID=0  ControlGroup=
  Description=Environment preloader for Hyprland, An intelligent dynamic tiling Wayland compositor
wayland-wm@hyprland.desktop.service
  Slice=session.slice  OOM=none
  MainPID=1099  ControlGroup=/user.slice/user-1000.slice/user@1000.service/session.slice/wayland-wm@hyprland.desktop.service
  Description=Main service for Hyprland, An intelligent dynamic tiling Wayland compositor
wireplumber.service
  Slice=session.slice  OOM=none
  MainPID=2905  ControlGroup=/user.slice/user-1000.slice/user@1000.service/session.slice/wireplumber.service
  Description=Multimedia Service Session Manager
xdg-desktop-portal-gtk.service
  Slice=app.slice  OOM=none
  MainPID=1843  ControlGroup=/user.slice/user-1000.slice/user@1000.service/app.slice/xdg-desktop-portal-gtk.service
  Description=Portal service (GTK/GNOME implementation)
xdg-desktop-portal-hyprland.service
  Slice=session.slice  OOM=none
  MainPID=2920  ControlGroup=/user.slice/user-1000.slice/user@1000.service/session.slice/xdg-desktop-portal-hyprland.service
  Description=Portal service (Hyprland implementation)
xdg-desktop-portal.service
  Slice=session.slice  OOM=none
  MainPID=1657  ControlGroup=/user.slice/user-1000.slice/user@1000.service/session.slice/xdg-desktop-portal.service
  Description=Portal service
xdg-document-portal.service
  Slice=session.slice  OOM=none
  MainPID=1815  ControlGroup=/user.slice/user-1000.slice/user@1000.service/session.slice/xdg-document-portal.service
  Description=flatpak document portal service
xdg-permission-store.service
  Slice=session.slice  OOM=none
  MainPID=1793  ControlGroup=/user.slice/user-1000.slice/user@1000.service/session.slice/xdg-permission-store.service
  Description=sandboxed app permission store
xdg-user-dirs.service
  Slice=app.slice  OOM=none
  MainPID=0  ControlGroup=
  Description=User folders update
ydotool.service
  Slice=app.slice  OOM=none
  MainPID=1016  ControlGroup=/user.slice/user-1000.slice/user@1000.service/app.slice/ydotool.service
  Description=Starts ydotoold service

~/pessoal/github/dotfiles/hypr/setup/ · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · ·
❯
