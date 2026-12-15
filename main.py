import asyncio
import ctypes
import os
import platform
import shutil
import signal
import subprocess
import sys
import threading
import time
import traceback

from utils import (desativar_edicao_rapida, mostrar_janela_console, ocultar_janela_console,
                   pausar_console, registrar_erro_em_arquivo, restaurar_bibliotecas_do_sistema)
from versao import TITULO_COMPLETO

IS_WINDOWS = platform.system() == "Windows"
IS_FROZEN = getattr(sys, "frozen", False)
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

    # No .exe (PyInstaller), sys.executable já é o próprio programa: não se
    # passa o caminho do main.py, que só existe na pasta temporária _MEIxxxx.
    if IS_FROZEN:
        args_relancar = sys.argv[1:]
    else:
        args_relancar = [script_path] + sys.argv[1:]

    if IS_WINDOWS:
        params = subprocess.list2cmdline(args_relancar)
        pasta_trabalho = os.path.dirname(os.path.abspath(sys.executable)) if IS_FROZEN else BASE_DIR
        ret = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, params, pasta_trabalho, 1
        )
        if ret <= 32:
            print("Permissão de administrador negada ou cancelada.")
            pausar_console()
        sys.exit(0)
    else:
        # No Linux, preserva o Python do venv e as variáveis gráficas (DISPLAY / XAUTHORITY)
        display = os.environ.get("DISPLAY", ":0")
        xauth = os.environ.get("XAUTHORITY", os.path.expanduser("~/.Xauthority"))
        args = [sys.executable] + args_relancar

        if shutil.which("pkexec"):
            ambiente = [
                f"DISPLAY={display}",
                f"XAUTHORITY={xauth}",
                f"HOME={os.path.expanduser('~')}",
                # Janela pelo X11 (funciona também no Wayland via XWayland) e
                # sem tentar falar com o barramento de acessibilidade do usuário.
                "GDK_BACKEND=x11",
                "NO_AT_BRIDGE=1",
            ]
            for var in ("LANG", "LC_ALL", "TERM", "COLORTERM"):
                if os.environ.get(var):
                    ambiente.append(f"{var}={os.environ[var]}")
            cmd = ["pkexec", "env"] + ambiente + args
            os.execvp("pkexec", cmd)
        else:
            cmd = ["sudo", "-E"] + args
            os.execvp("sudo", cmd)


def _vigiar_janela(escolha) -> None:
    """
    Se a janela gráfica não aparecer (antivírus segurando o cliente gráfico,
    placa de vídeo sem driver...), avisa no terminal e deixa seguir pelo modo
    Terminal com Enter, em vez de ficar só a tela preta.
    """
    inicio = time.monotonic()
    avisou = False
    while not escolha["janela_abriu"] and not escolha["fim"]:
        time.sleep(0.25)
        if not avisou and time.monotonic() - inicio > 30:
            avisou = True
            print("\nA janela gráfica está demorando para abrir.")
            if IS_WINDOWS:
                print("Se ela não aparecer, pressione Enter aqui para usar o modo Terminal.")
        if avisou and IS_WINDOWS and not escolha["janela_abriu"] and not escolha["fim"]:
            try:
                import msvcrt
                if msvcrt.kbhit() and msvcrt.getwch() in ("\r", "\n"):
                    print("Iniciando no modo Terminal...\n")
                    programa = [sys.executable] + ([] if IS_FROZEN else [os.path.abspath(__file__)])
                    os._exit(subprocess.call(programa + ["--terminal"]))
            except Exception:
                pass


def abrir_modal_selecao() -> str:
    """Abre um modal gráfico para o usuário escolher entre Interface Gráfica ou Terminal."""
    try:
        import flet as ft
    except ImportError:
        print("Flet não está instalado neste ambiente. Iniciando modo Terminal...")
        return "terminal"

    Icons = getattr(ft, "Icons", getattr(ft, "icons", None))
    escolha = {"modo": None, "janela_abriu": False, "fim": False}

    def launcher_page(page: ft.Page):
        escolha["janela_abriu"] = True
        page.title = f"{TITULO_COMPLETO} - Modo de Inicialização"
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
            if escolha["modo"] == "gui":
                return  # Clique duplo
            escolha["modo"] = "gui"
            # Transição direta na mesma janela para a interface principal (sem fechar/reabrir o motor gráfico).
            # Enquanto carrega, mostra um aviso em vez de deixar a janela vazia (preta).
            page.controls.clear()
            page.add(ft.Column(
                [ft.ProgressRing(width=36, height=36, stroke_width=3, color="#00d2ff"),
                 ft.Text("Carregando a interface...", size=14, color="#9aa0b4")],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=14,
            ))
            page.update()
            if hasattr(page, "window") and page.window is not None:
                page.window.resizable = True
            try:
                import importlib
                # Importa fora do loop da janela: ela continua respondendo
                interface = await asyncio.to_thread(importlib.import_module, "interface")
                page.controls.clear()
                interface.main(page)
                ocultar_janela_console()  # A interface já tem o console dentro
            except Exception as exc:
                # Mostra o erro na própria janela em vez de deixar ela em branco
                caminho = registrar_erro_em_arquivo(exc, "interface gráfica")
                traceback.print_exc()
                page.controls.clear()
                page.add(
                    ft.Text("Não foi possível abrir a interface gráfica.", size=18, color="#ff6b6b"),
                    ft.Text(f"{type(exc).__name__}: {exc}", size=12, color="#ffffff", selectable=True),
                    ft.Text(
                        f"Detalhes salvos em: {caminho}" if caminho else "Feche a janela e use o modo Terminal.",
                        size=12,
                        color="#9aa0b4",
                        selectable=True,
                    ),
                )
            page.update()

        async def escolher_terminal(_):
            escolha["modo"] = "terminal"
            if hasattr(page, "window") and page.window is not None:
                try:
                    await page.window.close()
                except Exception:
                    try:
                        resultado = page.window.destroy()
                        if hasattr(resultado, "__await__"):
                            await resultado
                    except Exception:
                        pass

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
                    ft.Text(TITULO_COMPLETO, size=26, weight=ft.FontWeight.BOLD, color="#ffffff"),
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

    print(f"Abrindo a janela do {TITULO_COMPLETO}... (na primeira vez pode levar alguns minutos)")
    threading.Thread(target=_vigiar_janela, args=(escolha,), daemon=True).start()
    try:
        if hasattr(ft, "run"):
            ft.run(launcher_page)
        else:
            ft.app(target=launcher_page)
    except Exception as exc:
        # Ex.: PC sem internet na 1ª execução, antivírus bloqueando o cliente
        # gráfico do Flet, placa de vídeo sem suporte... O modo Terminal
        # continua funcionando, então não deixa o programa morrer aqui.
        caminho = registrar_erro_em_arquivo(exc, "abrir janela Flet")
        print(f"\n[AVISO] Não foi possível abrir a janela gráfica: {type(exc).__name__}: {exc}")
        if caminho:
            print(f"Detalhes salvos em: {caminho}")
        print("Iniciando no modo Terminal...\n")
        return "terminal"
    finally:
        escolha["fim"] = True  # Para o aviso de "janela demorando"
        # O Flet troca o handler do Ctrl+C por um ligado ao loop dele, que já
        # foi fechado aqui. Sem restaurar, Ctrl+C no modo Terminal dá erro.
        try:
            signal.signal(signal.SIGINT, signal.default_int_handler)
        except (ValueError, OSError):
            pass

    if escolha["modo"] is None and not escolha["janela_abriu"]:
        # O Flet encerrou sem nunca mostrar a janela (cliente gráfico não
        # abriu ou fechou sozinho): cai para o Terminal em vez de sumir.
        print("\n[AVISO] A janela gráfica não abriu. Iniciando no modo Terminal...\n")
        return "terminal"

    return escolha["modo"]


def abrir_terminal_linux() -> bool:
    """
    Aberto pela área de trabalho do Linux (sem terminal): o modo Terminal
    precisa de uma janela de terminal, senão o programa "some". Abre uma.
    """
    if IS_WINDOWS or (sys.stdin is not None and sys.stdin.isatty()):
        return False
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return False
    programa = [sys.executable] + ([] if IS_FROZEN else [os.path.abspath(__file__)]) + ["--terminal"]
    for terminal, opcao in (("x-terminal-emulator", "-e"), ("konsole", "-e"), ("xfce4-terminal", "-x"),
                            ("mate-terminal", "-x"), ("tilix", "-e"), ("xterm", "-e"), ("gnome-terminal", "--")):
        if not shutil.which(terminal):
            continue
        try:
            processo = subprocess.Popen([terminal, opcao] + programa, start_new_session=True)
            processo.wait(timeout=2)
        except subprocess.TimeoutExpired:
            processo.wait()  # O terminal abriu: espera o usuário terminar
            return True
        except OSError:
            continue
        if processo.returncode == 0:
            return True
    return False


def main():
    try:
        restaurar_bibliotecas_do_sistema()
        desativar_edicao_rapida()

        # 1. Sempre solicitar execução como Administrador/Root desde o início
        solicitar_admin()

        print(f"Iniciando o {TITULO_COMPLETO}...")

        # 2. Abrir modal gráfico de seleção (ou ir direto ao Terminal com --terminal)
        modo = "terminal" if "--terminal" in sys.argv[1:] else abrir_modal_selecao()

        # 3. Se escolheu Terminal/CMD, inicia o script de console
        if modo == "terminal":
            if abrir_terminal_linux():
                return
            import script
            script.main()

    except KeyboardInterrupt:
        print("\nPrograma encerrado pelo usuário.")
        sys.exit(0)

    except Exception as exc:
        # Antes, qualquer erro aqui fechava a janela do .exe na hora, sem
        # mostrar nada. Agora mostra o erro, salva o log e espera o Enter.
        mostrar_janela_console()
        caminho = registrar_erro_em_arquivo(exc, "main")
        print("\n[ERRO] O AutoTEC Plus encontrou um problema e precisou parar:\n")
        traceback.print_exc()
        if caminho:
            print(f"\nDetalhes salvos em: {caminho}")
        pausar_console()
        sys.exit(1)


if __name__ == "__main__":
    main()
