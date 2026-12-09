import asyncio
import json
import os
import platform
import shutil
import sys
import threading
import time
from datetime import datetime

try:
    import flet as ft
except ImportError:
    print("Erro: A biblioteca 'flet' não está instalada.")
    print("Instale em um ambiente virtual com:")
    print("  python3 -m venv venv && source venv/bin/activate && pip install flet psutil")
    sys.exit(1)

try:
    import psutil
except ImportError:
    psutil = None

# Importação segura do backend (script.py)
try:
    import script as backend
except Exception:
    backend = None

IS_WINDOWS = platform.system() == "Windows"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config_interface.json")
RECURSOS_DIR = os.path.join(BASE_DIR, "recursos")

# Compatibilidade entre versões do Flet (Icons/icons, Colors/colors)
Icons = getattr(ft, "Icons", getattr(ft, "icons", None))
Colors = getattr(ft, "Colors", getattr(ft, "colors", None))


def carregar_config():
    padrao = {
        "app_config": {
            "title": "AutoTEC Plus v4.0 - Automação Multiplataforma",
            "version": "4.0.0",
            "window": {"width": 1200, "height": 800, "min_width": 900, "min_height": 620},
            "colors": {
                "primary": "#00d2ff",
                "secondary": "#4ecdc4",
                "success": "#2ecc71",
                "warning": "#ffa726",
                "error": "#ff6b6b",
                "info": "#74b9ff",
                "background": "#121324",
                "surface": "#1e2139",
            },
        },
        "software_categories": {
            "Navegadores": ["Google Chrome", "Mozilla Firefox"],
            "Multimídia": ["VLC Media Player"],
            "Produtividade": ["Adobe Acrobat Reader", "WinRAR"],
        },
        "performance_presets": {
            "Máximo Desempenho": {
                "disable_visual_effects": True,
                "disable_startup_programs": True,
                "clean_temp_files": True,
                "optimize_services": True,
            },
            "Equilibrado": {
                "disable_visual_effects": False,
                "disable_startup_programs": True,
                "clean_temp_files": True,
                "optimize_services": False,
            },
            "Conservador": {
                "disable_visual_effects": False,
                "disable_startup_programs": False,
                "clean_temp_files": True,
                "optimize_services": False,
            },
        },
        "activation_servers": {
            "windows": ["kms8.msguides.com", "kms.digiboy.ir", "kms.lotro.cc"],
            "office": ["kms8.msguides.com", "kms.digiboy.ir"],
        },
    }
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                dados = json.load(f)
                padrao.update(dados)
        except Exception:
            pass
    return padrao


def obter_metricas_sistema():
    """Retorna (cpu_pct, ram_pct, ram_texto, disco_pct, disco_texto) em tempo real."""
    # Disco
    try:
        caminho_disco = "C:\\" if IS_WINDOWS else "/"
        total, usado, _ = shutil.disk_usage(caminho_disco)
        disco_pct = (usado / total) * 100 if total else 0.0
        disco_txt = f"{usado / (1024**3):.1f} / {total / (1024**3):.1f} GB"
    except Exception:
        disco_pct, disco_txt = 0.0, "N/D"

    # CPU e RAM via psutil (preferencial)
    if psutil is not None:
        try:
            cpu_pct = psutil.cpu_percent(interval=None)
            mem = psutil.virtual_memory()
            ram_pct = mem.percent
            ram_txt = f"{mem.used / (1024**3):.1f} / {mem.total / (1024**3):.1f} GB"
            return cpu_pct, ram_pct, ram_txt, disco_pct, disco_txt
        except Exception:
            pass

    # Fallback nativo para Linux sem psutil
    cpu_pct, ram_pct, ram_txt = 0.0, 0.0, "Instale psutil"
    if not IS_WINDOWS and os.path.exists("/proc/meminfo"):
        try:
            meminfo = {}
            with open("/proc/meminfo", "r", encoding="utf-8") as f:
                for line in f:
                    parts = line.split(":")
                    if len(parts) == 2:
                        meminfo[parts[0].strip()] = int(parts[1].strip().split()[0])
            total_kb = meminfo.get("MemTotal", 1)
            avail_kb = meminfo.get("MemAvailable", 0)
            used_kb = total_kb - avail_kb
            ram_pct = (used_kb / total_kb) * 100
            ram_txt = f"{used_kb / (1024**2):.1f} / {total_kb / (1024**2):.1f} GB"
        except Exception:
            pass
    if not IS_WINDOWS and os.path.exists("/proc/loadavg"):
        try:
            with open("/proc/loadavg", "r", encoding="utf-8") as f:
                load1 = float(f.read().split()[0])
            cores = os.cpu_count() or 1
            cpu_pct = min(100.0, (load1 / cores) * 100.0)
        except Exception:
            pass

    return cpu_pct, ram_pct, ram_txt, disco_pct, disco_txt


def main(page: ft.Page):
    config = carregar_config()
    app_cfg = config.get("app_config", {})
    cores = app_cfg.get("colors", {})

    BG = cores.get("background", "#1a1a2e")
    SURFACE = cores.get("surface", "#23263a")
    CARD = "#252941"
    PRIMARY = cores.get("primary", "#00d2ff")
    SECONDARY = cores.get("secondary", "#4ecdc4")
    SUCCESS = "#2ecc71"
    WARNING = cores.get("warning", "#ffa726")
    ERROR = cores.get("error", "#ff6b6b")
    TEXT_MUTED = "#9aa0b4"

    page.title = app_cfg.get("title", "AutoTEC Plus")
    page.theme_mode = ft.ThemeMode.DARK
    page.bgcolor = BG
    page.padding = 0

    # Configurar tamanho da janela (compatível com Flet antigo e novo)
    win_cfg = app_cfg.get("window", {})
    if hasattr(page, "window") and page.window is not None:
        page.window.width = win_cfg.get("width", 1200)
        page.window.height = win_cfg.get("height", 800)
        page.window.min_width = win_cfg.get("min_width", 900)
        page.window.min_height = win_cfg.get("min_height", 620)
        icon_path = os.path.join(BASE_DIR, "icon.ico")
        if os.path.exists(icon_path):
            try:
                page.window.icon = icon_path
            except Exception:
                pass

    # Estado reativo da aplicação
    estado = {
        "aba_atual": "dashboard",
        "executando": False,
        "ativo": True,
        "softwares_selecionados": set(["Google Chrome", "WinRAR"]),
        "preset_selecionado": "Máximo Desempenho",
        "kms_windows": config.get("activation_servers", {}).get("windows", ["kms8.msguides.com"])[0],
        "kms_office": config.get("activation_servers", {}).get("office", ["kms8.msguides.com"])[0],
    }

    # --- Componentes de Log em Tempo Real ---
    lista_logs = ft.ListView(expand=True, spacing=4, auto_scroll=True, padding=10)
    barra_progresso_global = ft.ProgressBar(value=0, color=PRIMARY, bgcolor="#141626", height=6, visible=False)
    status_global_txt = ft.Text("Sistema pronto", size=12, color=TEXT_MUTED)

    def adicionar_log(mensagem: str, nivel: str = "INFO"):
        hora = datetime.now().strftime("%H:%M:%S")
        cor_nivel = {
            "INFO": PRIMARY,
            "OK": SUCCESS,
            "WARN": WARNING,
            "ERRO": ERROR,
        }.get(nivel, "#ffffff")

        lista_logs.controls.append(
            ft.Row(
                [
                    ft.Text(f"[{hora}]", size=11, color=TEXT_MUTED, font_family="monospace"),
                    ft.Text(f"[{nivel}]", size=11, weight=ft.FontWeight.BOLD, color=cor_nivel, font_family="monospace"),
                    ft.Text(mensagem, size=12, color="#e6e9f0", expand=True, selectable=True),
                ],
                spacing=8,
            )
        )
        if len(lista_logs.controls) > 150:
            lista_logs.controls.pop(0)
        try:
            page.update()
        except Exception:
            pass

    def notificar(texto: str, cor: str = PRIMARY):
        try:
            snack = ft.SnackBar(ft.Text(texto, color="#ffffff"), bgcolor=cor, duration=2500)
            page.overlay.append(snack)
            snack.open = True
            page.update()
        except Exception:
            pass

    def executar_tarefa_async(titulo: str, funcao_acao, multiplataforma: bool = False):
        """Executa tarefas em segundo plano sem travar a interface."""
        if estado["executando"]:
            notificar("Já existe uma tarefa em andamento.", WARNING)
            return

        def worker():
            estado["executando"] = True
            barra_progresso_global.visible = True
            barra_progresso_global.value = None  # Indeterminado
            status_global_txt.value = f"Executando: {titulo}..."
            adicionar_log(f"Iniciando: {titulo}", "INFO")

            try:
                if (IS_WINDOWS or multiplataforma) and backend is not None and funcao_acao is not None:
                    funcao_acao()
                    barra_progresso_global.value = 1.0
                    adicionar_log(f"Concluído: {titulo}", "OK")
                    notificar(f"{titulo} concluído!", SUCCESS)
                else:
                    adicionar_log(f"'{titulo}' é exclusivo para Windows e foi ignorado no Linux.", "WARN")
                    notificar("Recurso exclusivo do Windows", WARNING)
            except Exception as exc:
                adicionar_log(f"Erro em '{titulo}': {exc}", "ERRO")
                notificar(f"Erro: {exc}", ERROR)
            finally:
                estado["executando"] = False
                barra_progresso_global.visible = False
                barra_progresso_global.value = 0
                status_global_txt.value = "Sistema pronto"
                try:
                    page.update()
                except Exception:
                    pass

        threading.Thread(target=worker, daemon=True).start()

    # --- Cards de Monitoramento em Tempo Real (Dashboard) ---
    cpu_val_txt = ft.Text("0%", size=26, weight=ft.FontWeight.BOLD, color=PRIMARY)
    cpu_bar = ft.ProgressBar(value=0, color=PRIMARY, bgcolor="#141626", height=8)

    ram_val_txt = ft.Text("0%", size=26, weight=ft.FontWeight.BOLD, color=SECONDARY)
    ram_sub_txt = ft.Text("Calculando...", size=11, color=TEXT_MUTED)
    ram_bar = ft.ProgressBar(value=0, color=SECONDARY, bgcolor="#141626", height=8)

    disk_val_txt = ft.Text("0%", size=26, weight=ft.FontWeight.BOLD, color=WARNING)
    disk_sub_txt = ft.Text("Calculando...", size=11, color=TEXT_MUTED)
    disk_bar = ft.ProgressBar(value=0, color=WARNING, bgcolor="#141626", height=8)

    def criar_card_metrica(titulo, icone, valor_ctrl, sub_ctrl, barra_ctrl, cor_destaque):
        return ft.Container(
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Icon(icone, color=cor_destaque, size=22),
                            ft.Text(titulo, size=14, weight=ft.FontWeight.W_600, color="#ffffff"),
                        ],
                        spacing=8,
                    ),
                    valor_ctrl,
                    sub_ctrl,
                    barra_ctrl,
                ],
                spacing=8,
            ),
            bgcolor=CARD,
            border_radius=14,
            padding=18,
            expand=True,
            border=ft.Border.all(1, "#2f3554"),
            animate=ft.Animation(300, ft.AnimationCurve.EASE_OUT),
        )

    # --- Views Dinâmicas ---
    def view_dashboard():
        so_nome = f"{platform.system()} {platform.release()}"
        admin_ok = backend.verificar_admin() if backend and hasattr(backend, "verificar_admin") else False
        badge_cor = SUCCESS if admin_ok else WARNING
        badge_txt = "Administrador / Root" if admin_ok else "Usuário Padrão"

        return ft.Column(
            [
                ft.Row(
                    [
                        ft.Column(
                            [
                                ft.Text("Painel de Controle", size=24, weight=ft.FontWeight.BOLD, color="#ffffff"),
                                ft.Text(f"Monitoramento em tempo real • {so_nome}", size=13, color=TEXT_MUTED),
                            ],
                            spacing=2,
                        ),
                        ft.Container(
                            content=ft.Row(
                                [
                                    ft.Icon(Icons.SHIELD, size=16, color=badge_cor),
                                    ft.Text(badge_txt, size=12, color=badge_cor, weight=ft.FontWeight.W_600),
                                ],
                                spacing=6,
                            ),
                            bgcolor="#1c2036",
                            padding=ft.Padding.symmetric(horizontal=12, vertical=6),
                            border_radius=20,
                            border=ft.Border.all(1, badge_cor),
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                ft.Row(
                    [
                        criar_card_metrica("Uso de CPU", Icons.MEMORY, cpu_val_txt, ft.Text(f"{os.cpu_count() or 1} núcleos lógicos", size=11, color=TEXT_MUTED), cpu_bar, PRIMARY),
                        criar_card_metrica("Memória RAM", Icons.STORAGE, ram_val_txt, ram_sub_txt, ram_bar, SECONDARY),
                        criar_card_metrica("Armazenamento", Icons.DISC_FULL, disk_val_txt, disk_sub_txt, disk_bar, WARNING),
                    ],
                    spacing=16,
                ),
                ft.Text("Ações Rápidas", size=16, weight=ft.FontWeight.W_600, color="#ffffff"),
                ft.Row(
                    [
                        ft.Button(
                            "Executar Script Completo",
                            icon=Icons.PLAY_ARROW_ROUNDED,
                            bgcolor=PRIMARY,
                            color="#0b1020",
                            height=46,
                            on_click=lambda _: executar_tarefa_async(
                                "Script Completo",
                                backend.executar_script_completo if backend else None,
                            ),
                        ),
                        ft.OutlinedButton(
                            "Ativar Windows",
                            icon=Icons.VERIFIED_USER,
                            height=46,
                            on_click=lambda _: executar_tarefa_async(
                                "Ativação do Windows",
                                backend.AtivadorWindows.verificar_e_ativar_windows if backend else None,
                            ),
                        ),
                        ft.OutlinedButton(
                            "Ativar Office",
                            icon=Icons.DESCRIPTION,
                            height=46,
                            on_click=lambda _: executar_tarefa_async(
                                "Ativação do Office",
                                backend.ativar_office if backend else None,
                            ),
                        ),
                        ft.Button(
                            "Atualizar Sistema",
                            icon=Icons.SYSTEM_UPDATE_ALT,
                            bgcolor=SECONDARY,
                            color="#0b1020",
                            height=46,
                            on_click=lambda _: executar_tarefa_async(
                                "Atualizar Sistema",
                                backend.atualizar_sistema if backend else None,
                                multiplataforma=True,
                            ),
                        ),
                    ],
                    spacing=12,
                    wrap=True,
                ),
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Row(
                                [
                                    ft.Icon(Icons.TERMINAL, size=18, color=PRIMARY),
                                    ft.Text("Console em Tempo Real", size=14, weight=ft.FontWeight.W_600, color="#ffffff"),
                                ],
                                spacing=8,
                            ),
                            ft.Container(
                                content=lista_logs,
                                bgcolor="#0f1120",
                                border_radius=10,
                                height=220,
                                border=ft.Border.all(1, "#2a304d"),
                            ),
                        ],
                        spacing=10,
                    ),
                    bgcolor=CARD,
                    border_radius=14,
                    padding=16,
                    border=ft.Border.all(1, "#2f3554"),
                ),
            ],
            spacing=18,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )

    def view_ativacao():
        servidores_win = config.get("activation_servers", {}).get("windows", ["kms8.msguides.com"])
        servidores_off = config.get("activation_servers", {}).get("office", ["kms8.msguides.com"])

        dd_win = ft.Dropdown(
            label="Servidor KMS (Windows)",
            value=estado["kms_windows"],
            options=[ft.dropdown.Option(s) for s in servidores_win],
            border_color="#3a4166",
            focused_border_color=PRIMARY,
            on_select=lambda e: estado.update({"kms_windows": e.control.value}),
        )
        dd_off = ft.Dropdown(
            label="Servidor KMS (Office)",
            value=estado["kms_office"],
            options=[ft.dropdown.Option(s) for s in servidores_off],
            border_color="#3a4166",
            focused_border_color=SECONDARY,
            on_select=lambda e: estado.update({"kms_office": e.control.value}),
        )

        return ft.Column(
            [
                ft.Text("Ativação de Licenças", size=24, weight=ft.FontWeight.BOLD, color="#ffffff"),
                ft.Text("Gerencie a ativação do Windows e do pacote Microsoft Office.", size=13, color=TEXT_MUTED),
                ft.Row(
                    [
                        ft.Container(
                            content=ft.Column(
                                [
                                    ft.Row([ft.Icon(Icons.WINDOW, color=PRIMARY, size=26), ft.Text("Windows", size=18, weight=ft.FontWeight.BOLD)]),
                                    ft.Text("Tenta múltiplos servidores KMS e, se necessário, aplica Massgrave (MAS: HWID / KMS38 / OnlineKMS).", size=12, color=TEXT_MUTED),
                                    dd_win,
                                    ft.Button(
                                        "Verificar e Ativar Windows",
                                        icon=Icons.CHECK_CIRCLE,
                                        bgcolor=PRIMARY,
                                        color="#0b1020",
                                        on_click=lambda _: executar_tarefa_async(
                                            f"Ativação Windows ({estado['kms_windows']})",
                                            backend.AtivadorWindows.verificar_e_ativar_windows if backend else None,
                                        ),
                                    ),
                                ],
                                spacing=14,
                            ),
                            bgcolor=CARD,
                            padding=20,
                            border_radius=14,
                            expand=True,
                            border=ft.Border.all(1, "#2f3554"),
                        ),
                        ft.Container(
                            content=ft.Column(
                                [
                                    ft.Row([ft.Icon(Icons.ARTICLE, color=WARNING, size=26), ft.Text("Microsoft Office", size=18, weight=ft.FontWeight.BOLD)]),
                                    ft.Text("Tenta ativação via ospp.vbs + KMS e, em caso de falha, aciona Massgrave (MAS: Ohook / OnlineKMS).", size=12, color=TEXT_MUTED),
                                    dd_off,
                                    ft.Button(
                                        "Ativar Pacote Office",
                                        icon=Icons.CHECK_CIRCLE,
                                        bgcolor=WARNING,
                                        color="#0b1020",
                                        on_click=lambda _: executar_tarefa_async(
                                            f"Ativação Office ({estado['kms_office']})",
                                            backend.ativar_office if backend else None,
                                        ),
                                    ),
                                ],
                                spacing=14,
                            ),
                            bgcolor=CARD,
                            padding=20,
                            border_radius=14,
                            expand=True,
                            border=ft.Border.all(1, "#2f3554"),
                        ),
                    ],
                    spacing=16,
                ),
            ],
            spacing=18,
            expand=True,
        )

    def view_softwares():
        categorias = config.get("software_categories", {})
        cards = []

        def toggle_sw(nome, marcado):
            if marcado:
                estado["softwares_selecionados"].add(nome)
            else:
                estado["softwares_selecionados"].discard(nome)

        for cat, lista_sw in categorias.items():
            if not lista_sw:
                continue
            checks = [
                ft.Checkbox(
                    label=sw,
                    value=sw in estado["softwares_selecionados"],
                    active_color=PRIMARY,
                    on_change=lambda e, s=sw: toggle_sw(s, e.control.value),
                )
                for sw in lista_sw
            ]
            cards.append(
                ft.Container(
                    content=ft.Column(
                        [ft.Text(cat, size=15, weight=ft.FontWeight.BOLD, color=PRIMARY)] + checks,
                        spacing=6,
                    ),
                    bgcolor=CARD,
                    padding=16,
                    border_radius=14,
                    width=260,
                    border=ft.Border.all(1, "#2f3554"),
                )
            )

        def instalar_selecionados(_):
            selecionados = list(estado["softwares_selecionados"])
            if not selecionados:
                notificar("Selecione pelo menos um software.", WARNING)
                return

            def rodar_win():
                if backend:
                    backend.InstaladorSoftware.verificar_instalacao_do_chocolatey()
                    for sw in selecionados:
                        backend.InstaladorSoftware.instalar_software(sw)

            executar_tarefa_async(
                f"Instalação de {len(selecionados)} software(s)",
                rodar_win,
                multiplataforma=True,
            )

        return ft.Column(
            [
                ft.Row(
                    [
                        ft.Column(
                            [
                                ft.Text("Instalação de Softwares", size=24, weight=ft.FontWeight.BOLD, color="#ffffff"),
                                ft.Text("Escolha os programas que deseja instalar automaticamente.", size=13, color=TEXT_MUTED),
                            ],
                            spacing=2,
                        ),
                        ft.Button(
                            "Instalar Selecionados",
                            icon=Icons.DOWNLOAD_ROUNDED,
                            bgcolor=SUCCESS,
                            color="#0b1020",
                            height=44,
                            on_click=instalar_selecionados,
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                ft.Row(cards, wrap=True, spacing=14, run_spacing=14),
            ],
            spacing=18,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )

    def view_desempenho():
        presets = config.get("performance_presets", {})
        cards_preset = []

        for nome_preset, opcoes in presets.items():
            selecionado = estado["preset_selecionado"] == nome_preset
            itens_txt = [
                f"{'✓' if val else '•'} {chave.replace('_', ' ').capitalize()}"
                for chave, val in opcoes.items()
            ]
            cards_preset.append(
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Row(
                                [
                                    ft.Icon(Icons.SPEED, color=PRIMARY if selecionado else TEXT_MUTED),
                                    ft.Text(nome_preset, size=16, weight=ft.FontWeight.BOLD),
                                ],
                                spacing=8,
                            ),
                            ft.Column([ft.Text(t, size=12, color=TEXT_MUTED) for t in itens_txt], spacing=4),
                            ft.Button(
                                "Aplicar Perfil",
                                bgcolor=PRIMARY if selecionado else "#323856",
                                color="#0b1020" if selecionado else "#ffffff",
                                on_click=lambda _, np=nome_preset: executar_tarefa_async(
                                    f"Perfil de Desempenho: {np}",
                                    backend.ConfiguradorWindows.desativar_servicos_do_windows if backend else None,
                                ),
                            ),
                        ],
                        spacing=12,
                    ),
                    bgcolor=CARD,
                    padding=18,
                    border_radius=14,
                    expand=True,
                    border=ft.Border.all(2 if selecionado else 1, PRIMARY if selecionado else "#2f3554"),
                    animate=ft.Animation(250, ft.AnimationCurve.EASE_OUT),
                )
            )

        return ft.Column(
            [
                ft.Text("Otimização e Desempenho", size=24, weight=ft.FontWeight.BOLD, color="#ffffff"),
                ft.Text("Perfis carregados dinamicamente do config_interface.json.", size=13, color=TEXT_MUTED),
                ft.Row(cards_preset, spacing=14),
            ],
            spacing=18,
            expand=True,
        )

    def view_atualizar():
        sistema_desc = (
            "Windows Update completo + Winget (atualiza sistema e aplicativos até a última versão)."
            if IS_WINDOWS
            else "Gerenciador nativo (APT / Pacman / DNF / Zypper) + Flatpak (atualização completa do sistema)."
        )
        return ft.Column(
            [
                ft.Text("Atualizar Sistema", size=24, weight=ft.FontWeight.BOLD, color="#ffffff"),
                ft.Text(sistema_desc, size=13, color=TEXT_MUTED),
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Row(
                                [
                                    ft.Icon(Icons.SYSTEM_UPDATE_ALT, color=PRIMARY, size=28),
                                    ft.Text(f"Atualização Multiplataforma ({platform.system()})", size=18, weight=ft.FontWeight.BOLD),
                                ],
                                spacing=10,
                            ),
                            ft.Text(
                                "Verifica e instala todas as atualizações disponíveis até a versão mais recente sem travar a interface.",
                                size=13,
                                color=TEXT_MUTED,
                            ),
                            ft.Button(
                                "Iniciar Atualização Completa",
                                icon=Icons.ROCKET_LAUNCH,
                                bgcolor=PRIMARY,
                                color="#0b1020",
                                height=48,
                                on_click=lambda _: executar_tarefa_async(
                                    "Atualizar Sistema",
                                    backend.atualizar_sistema if backend else None,
                                    multiplataforma=True,
                                ),
                            ),
                        ],
                        spacing=14,
                    ),
                    bgcolor=CARD,
                    padding=22,
                    border_radius=14,
                    border=ft.Border.all(1, "#2f3554"),
                ),
            ],
            spacing=18,
            expand=True,
        )

    def view_logs():
        return ft.Column(
            [
                ft.Row(
                    [
                        ft.Text("Histórico e Logs em Tempo Real", size=24, weight=ft.FontWeight.BOLD, color="#ffffff"),
                        ft.OutlinedButton(
                            "Limpar Logs",
                            icon=Icons.DELETE_OUTLINE,
                            on_click=lambda _: (lista_logs.controls.clear(), page.update()),
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                ft.Container(
                    content=lista_logs,
                    bgcolor="#0f1120",
                    border_radius=14,
                    expand=True,
                    border=ft.Border.all(1, "#2f3554"),
                ),
            ],
            spacing=14,
            expand=True,
        )

    # --- Navegação Dinâmica com Transição Animada ---
    conteudo_principal = ft.AnimatedSwitcher(
        content=view_dashboard(),
        transition=ft.AnimatedSwitcherTransition.FADE,
        duration=220,
        reverse_duration=150,
        expand=True,
    )

    botoes_menu = {}

    def navegar(chave: str):
        estado["aba_atual"] = chave
        mapa_views = {
            "dashboard": view_dashboard,
            "ativacao": view_ativacao,
            "softwares": view_softwares,
            "atualizar": view_atualizar,
            "desempenho": view_desempenho,
            "logs": view_logs,
        }
        conteudo_principal.content = mapa_views[chave]()
        for k, btn_container in botoes_menu.items():
            ativo = k == chave
            btn_container.bgcolor = "#242a47" if ativo else "transparent"
            btn_container.border = ft.Border.only(left=ft.BorderSide(3, PRIMARY)) if ativo else None
        page.update()

    def criar_item_menu(chave: str, rotulo: str, icone):
        ativo = estado["aba_atual"] == chave
        c = ft.Container(
            content=ft.Row(
                [
                    ft.Icon(icone, color=PRIMARY if ativo else TEXT_MUTED, size=20),
                    ft.Text(rotulo, size=14, color="#ffffff", weight=ft.FontWeight.W_500),
                ],
                spacing=12,
            ),
            padding=ft.Padding.symmetric(horizontal=16, vertical=12),
            border_radius=10,
            bgcolor="#242a47" if ativo else "transparent",
            border=ft.Border.only(left=ft.BorderSide(3, PRIMARY)) if ativo else None,
            ink=True,
            on_click=lambda _: navegar(chave),
            animate=ft.Animation(200, ft.AnimationCurve.EASE_OUT),
        )
        botoes_menu[chave] = c
        return c

    sidebar = ft.Container(
        content=ft.Column(
            [
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Icon(Icons.BUILD_CIRCLE, color=PRIMARY, size=32),
                            ft.Column(
                                [
                                    ft.Text("AutoTEC Plus", size=17, weight=ft.FontWeight.BOLD, color="#ffffff"),
                                    ft.Text(f"v{app_cfg.get('version', '4.0.0')}", size=11, color=SECONDARY),
                                ],
                                spacing=0,
                            ),
                        ],
                        spacing=10,
                    ),
                    padding=ft.Padding.only(left=12, right=12, top=16, bottom=20),
                ),
                criar_item_menu("dashboard", "Dashboard", Icons.DASHBOARD_ROUNDED),
                criar_item_menu("ativacao", "Ativação", Icons.VERIFIED_USER_ROUNDED),
                criar_item_menu("softwares", "Softwares", Icons.APPS_ROUNDED),
                criar_item_menu("atualizar", "Atualizar Sistema", Icons.SYSTEM_UPDATE_ALT),
                criar_item_menu("desempenho", "Desempenho", Icons.SPEED_ROUNDED),
                criar_item_menu("logs", "Logs ao Vivo", Icons.TERMINAL_ROUNDED),
                ft.Container(expand=True),
                ft.Divider(color="#2a304d"),
                ft.Container(
                    content=ft.Column([status_global_txt, barra_progresso_global], spacing=6),
                    padding=10,
                ),
            ],
            spacing=6,
        ),
        width=235,
        bgcolor=SURFACE,
        padding=10,
    )

    page.add(
        ft.Row(
            [
                sidebar,
                ft.Container(content=conteudo_principal, expand=True, padding=24),
            ],
            expand=True,
            spacing=0,
        )
    )

    # --- Loop Assíncrono de Monitoramento em Tempo Real (Flet 1.x) ---
    async def loop_monitoramento():
        if psutil is not None:
            try:
                psutil.cpu_percent(interval=None)  # Primeira leitura para calibrar
            except Exception:
                pass

        adicionar_log(
            f"Interface iniciada em {platform.system()} ({'Modo Completo' if IS_WINDOWS else 'Modo Preview Linux'}).",
            "OK",
        )
        while estado["ativo"]:
            cpu, ram, ram_txt, disk, disk_txt = await asyncio.to_thread(obter_metricas_sistema)
            cpu_val_txt.value = f"{cpu:.0f}%"
            cpu_bar.value = min(1.0, max(0.0, cpu / 100.0))

            ram_val_txt.value = f"{ram:.0f}%"
            ram_sub_txt.value = ram_txt
            ram_bar.value = min(1.0, max(0.0, ram / 100.0))

            disk_val_txt.value = f"{disk:.0f}%"
            disk_sub_txt.value = disk_txt
            disk_bar.value = min(1.0, max(0.0, disk / 100.0))

            try:
                page.update()
            except Exception:
                break
            await asyncio.sleep(1.0)

    def on_disconnect(_):
        estado["ativo"] = False

    page.on_disconnect = on_disconnect
    page.run_task(loop_monitoramento)


def iniciar_interface():
    if hasattr(ft, "run"):
        ft.run(main)
    else:
        ft.app(target=main)


if __name__ == "__main__":
    iniciar_interface()
