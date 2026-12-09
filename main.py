import ctypes
import os
import platform
import shutil
import subprocess
import sys

IS_WINDOWS = platform.system() == "Windows"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def eh_admin() -> bool:
    if IS_WINDOWS:
        try:
            return ctypes.windll.shell32.IsUserAnAdmin() != 0
        except Exception:
            return False
    else:
        try:
            return os.geteuid() == 0
        except AttributeError:
            return False


def solicitar_admin():
    """Garante que o programa inicie sempre com privilégios de Administrador/Root."""
    if eh_admin():
        return

    script_path = os.path.abspath(__file__)

    if IS_WINDOWS:
        params = " ".join([f'"{script_path}"'] + [f'"{arg}"' for arg in sys.argv[1:]])
        ret = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, params, BASE_DIR, 1
        )
        if ret <= 32:
            print("Permissão de administrador negada ou cancelada.")
        sys.exit(0)
    else:
        # No Linux, preserva o Python do venv e as variáveis gráficas (DISPLAY / XAUTHORITY)
        display = os.environ.get("DISPLAY", ":0")
        xauth = os.environ.get("XAUTHORITY", os.path.expanduser("~/.Xauthority"))
        args = [sys.executable, script_path] + sys.argv[1:]

        if shutil.which("pkexec"):
            cmd = [
                "pkexec",
                "env",
                f"DISPLAY={display}",
                f"XAUTHORITY={xauth}",
                f"HOME={os.path.expanduser('~')}",
            ] + args
            os.execvp("pkexec", cmd)
        else:
            cmd = ["sudo", "-E"] + args
            os.execvp("sudo", cmd)


def abrir_modal_selecao() -> str:
    """Abre um modal gráfico para o usuário escolher entre Interface Gráfica ou Terminal."""
    try:
        import flet as ft
    except ImportError:
        print("Flet não está instalado neste ambiente. Iniciando modo Terminal...")
        return "terminal"

    Icons = getattr(ft, "Icons", getattr(ft, "icons", None))
    escolha = {"modo": None}

    def launcher_page(page: ft.Page):
        page.title = "AutoTEC Plus v4.0 - Modo de Inicialização"
        page.theme_mode = ft.ThemeMode.DARK
        page.bgcolor = "#121324"
        page.vertical_alignment = ft.MainAxisAlignment.CENTER
        page.horizontal_alignment = ft.CrossAxisAlignment.CENTER
        page.padding = 24

        if hasattr(page, "window") and page.window is not None:
            page.window.width = 520
            page.window.height = 340
            page.window.resizable = False
            icon_path = os.path.join(BASE_DIR, "icon.ico")
            if os.path.exists(icon_path):
                try:
                    page.window.icon = icon_path
                except Exception:
                    pass

        async def escolher_gui(_):
            escolha["modo"] = "gui"
            # Transição direta na mesma janela para a interface principal (sem fechar/reabrir o motor gráfico)
            page.controls.clear()
            if hasattr(page, "window") and page.window is not None:
                page.window.resizable = True
            import interface
            interface.main(page)
            page.update()

        async def escolher_terminal(_):
            escolha["modo"] = "terminal"
            if hasattr(page, "window") and page.window is not None:
                try:
                    await page.window.close()
                except Exception:
                    page.window.destroy()

        modal = ft.Container(
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Icon(Icons.SHIELD, color="#2ecc71", size=22),
                            ft.Text("Executando como Administrador", size=12, color="#2ecc71", weight=ft.FontWeight.W_600),
                        ],
                        alignment=ft.MainAxisAlignment.CENTER,
                        spacing=6,
                    ),
                    ft.Text("AutoTEC Plus v4.0", size=26, weight=ft.FontWeight.BOLD, color="#ffffff"),
                    ft.Text(
                        "Escolha como deseja iniciar o sistema:",
                        size=13,
                        color="#9aa0b4",
                    ),
                    ft.Container(height=8),
                    ft.Row(
                        [
                            ft.Button(
                                "Interface Gráfica",
                                icon=Icons.DASHBOARD_ROUNDED,
                                bgcolor="#00d2ff",
                                color="#0b1020",
                                height=48,
                                expand=True,
                                on_click=escolher_gui,
                            ),
                            ft.OutlinedButton(
                                "Terminal / CMD",
                                icon=Icons.TERMINAL_ROUNDED,
                                height=48,
                                expand=True,
                                on_click=escolher_terminal,
                            ),
                        ],
                        spacing=12,
                    ),
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=10,
            ),
            bgcolor="#1e2139",
            border_radius=16,
            padding=28,
            width=450,
            border=ft.Border.all(1, "#2f3554"),
        )

        page.add(modal)

    if hasattr(ft, "run"):
        ft.run(launcher_page)
    else:
        ft.app(target=launcher_page)

    return escolha["modo"]


def main():
    try:
        # 1. Sempre solicitar execução como Administrador/Root desde o início
        solicitar_admin()

        # 2. Abrir modal gráfico de seleção
        modo = abrir_modal_selecao()

        # 3. Se escolheu Terminal/CMD, inicia o script de console
        if modo == "terminal":
            import script
            script.main()

    except KeyboardInterrupt:
        print("\nPrograma encerrado pelo usuário.")
        sys.exit(0)


if __name__ == "__main__":
    main()
