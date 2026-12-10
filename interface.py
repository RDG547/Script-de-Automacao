import asyncio
import json
import os
import platform
import re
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

import execucao
from versao import NOME_APP, VERSAO

# Modo gráfico: perguntas viram janelas e as dicas de teclado somem da barra
execucao.ativar_modo_gui()
execucao.instalar_console()

# Importação segura do backend (script.py)
try:
    import script as backend
except Exception as _erro_backend:
    backend = None
    print(f"\x1b[31m✗ Não foi possível carregar as funções do sistema: {_erro_backend}\x1b[0m")

IS_WINDOWS = platform.system() == "Windows"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config_interface.json")
RECURSOS_DIR = os.path.join(BASE_DIR, "recursos")
FONTE_TERMINAL = "Consolas" if IS_WINDOWS else "monospace"

# Compatibilidade entre versões do Flet (Icons/icons, Colors/colors)
Icons = getattr(ft, "Icons", getattr(ft, "icons", None))
Colors = getattr(ft, "Colors", getattr(ft, "colors", None))


# ---------------------------------------------------------------------------
# Terminal emulado: recebe exatamente o mesmo texto (com cores ANSI e \r) que
# vai para o terminal de verdade e desenha igual, inclusive a linha de status.
# ---------------------------------------------------------------------------

# Paleta "Campbell" do console do Windows (cores do modo Terminal)
CORES_ANSI = {
    30: "#0C0C0C", 31: "#E74856", 32: "#16C60C", 33: "#C19C00", 34: "#3B78FF",
    35: "#B4009E", 36: "#3A96DD", 37: "#CCCCCC",
    90: "#767676", 91: "#E74856", 92: "#16C60C", 93: "#F9F1A5", 94: "#3B78FF",
    95: "#B4009E", 96: "#61D6D6", 97: "#F2F2F2",
}
COR_PADRAO_TERMINAL = "#CCCCCC"
FUNDO_TERMINAL = "#0C0C0C"
_RE_ESCAPE = re.compile(r"\x1b\[([0-9;?]*)([A-Za-z])")


class TerminalEmulado:
    def __init__(self, max_linhas: int = 2500):
        self.lock = threading.Lock()
        self.max_linhas = max_linhas
        self.linhas = [[]]          # cada linha: lista de [caractere, cor]
        self.cursor = 0
        self.cor = None
        self.sujas = {0}
        self.removidas = 0          # linhas descartadas do começo desde o último desenho
        self.versao = 0

    def escrever(self, texto: str) -> None:
        with self.lock:
            pos = 0
            for m in _RE_ESCAPE.finditer(texto):
                self._texto(texto[pos:m.start()])
                self._escape(m.group(1), m.group(2))
                pos = m.end()
            self._texto(texto[pos:])
            self.versao += 1

    def _escape(self, params: str, comando: str) -> None:
        if comando == "m":
            for p in (params or "0").split(";"):
                try:
                    n = int(p or 0)
                except ValueError:
                    continue
                if n in (0, 39):
                    self.cor = None
                elif n in CORES_ANSI:
                    self.cor = CORES_ANSI[n]
        elif comando == "K":
            linha = self.linhas[-1]
            del linha[self.cursor:]
            self.sujas.add(len(self.linhas) - 1)

    def _texto(self, texto: str) -> None:
        for ch in texto:
            if ch == "\n":
                self.linhas.append([])
                self.cursor = 0
                self.sujas.add(len(self.linhas) - 1)
                if len(self.linhas) > self.max_linhas:
                    excesso = len(self.linhas) - self.max_linhas
                    del self.linhas[:excesso]
                    self.removidas += excesso
                    self.sujas = {i - excesso for i in self.sujas if i - excesso >= 0}
            elif ch == "\r":
                self.cursor = 0
            elif ch == "\t":
                self._texto("    ")
            elif ch < " " or ch == "\x7f":
                continue
            else:
                linha = self.linhas[-1]
                if self.cursor < len(linha):
                    linha[self.cursor] = [ch, self.cor]
                else:
                    linha.extend([[" ", None]] * (self.cursor - len(linha)))
                    linha.append([ch, self.cor])
                self.cursor += 1
                self.sujas.add(len(self.linhas) - 1)

    def limpar(self) -> None:
        with self.lock:
            self.removidas += len(self.linhas)
            self.linhas = [[]]
            self.cursor = 0
            self.sujas = {0}
            self.versao += 1

    def coletar_mudancas(self):
        """Retorna (linhas_removidas_do_inicio, {indice: [(texto, cor), ...]}) e zera as pendências."""
        with self.lock:
            removidas, self.removidas = self.removidas, 0
            mudancas = {}
            for i in sorted(self.sujas):
                if i >= len(self.linhas):
                    continue
                trechos = []
                for ch, cor in self.linhas[i]:
                    if trechos and trechos[-1][1] == cor:
                        trechos[-1][0] += ch
                    else:
                        trechos.append([ch, cor])
                # Espaços à direita (sobras de linhas apagadas) não aparecem
                while trechos and not trechos[-1][0].rstrip():
                    trechos.pop()
                if trechos:
                    trechos[-1][0] = trechos[-1][0].rstrip()
                mudancas[i] = [(t, c) for t, c in trechos]
            self.sujas = set()
            return removidas, mudancas, len(self.linhas)


terminal = TerminalEmulado()
execucao.console.adicionar_espelho(terminal.escrever)

def carregar_config():
    padrao = {
        "app_config": {
            "title": "AutoTEC Plus v4.1.0 - Automação Multiplataforma",
            "version": "4.1.0",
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
    BORDA = "#2f3554"

    page.title = f"{NOME_APP} v{VERSAO} - Automação Multiplataforma"
    page.theme_mode = ft.ThemeMode.DARK
    page.bgcolor = BG
    page.padding = 0

    win_cfg = app_cfg.get("window", {})
    if hasattr(page, "window") and page.window is not None:
        page.window.width = win_cfg.get("width", 1200)
        page.window.height = win_cfg.get("height", 820)
        page.window.min_width = win_cfg.get("min_width", 900)
        page.window.min_height = win_cfg.get("min_height", 620)
        page.window.maximized = True  # A interface já abre maximizada
        icon_path = os.path.join(BASE_DIR, "icon.ico" if IS_WINDOWS else os.path.join("recursos", "icone.png"))
        if os.path.exists(icon_path):
            try:
                page.window.icon = icon_path
            except Exception:
                pass

    estado = {
        "aba_atual": "dashboard",
        "ativo": True,
        "softwares_selecionados": set(),
        "kms_windows": config.get("activation_servers", {}).get("windows", ["kms8.msguides.com"])[0],
        "kms_office": config.get("activation_servers", {}).get("office", ["kms8.msguides.com"])[0],
        "console_expandido": False,
    }

    def notificar(texto: str, cor: str = PRIMARY):
        try:
            page.show_dialog(ft.SnackBar(ft.Text(texto, color="#ffffff"), bgcolor=cor, duration=2500))
        except Exception:
            try:
                snack = ft.SnackBar(ft.Text(texto, color="#ffffff"), bgcolor=cor, duration=2500)
                page.overlay.append(snack)
                snack.open = True
                page.update()
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Execução das ações (as mesmas do menu do Terminal)
    # ------------------------------------------------------------------
    def iniciar_acao(chave: str, *args):
        if backend is None:
            notificar("Funções do sistema indisponíveis (veja o console).", ERROR)
            return
        if execucao.acao_em_andamento():
            notificar("Já existe uma tarefa em andamento. Pule ou cancele antes de iniciar outra.", WARNING)
            return
        titulo, _funcao, so_windows = backend.ACOES[chave]
        if so_windows and not IS_WINDOWS:
            print(f"\x1b[33m⚠ '{titulo}' depende de recursos exclusivos do Windows.\x1b[0m")
            notificar("Recurso exclusivo do Windows", WARNING)
            return
        def executar(perfil=None):
            if execucao.acao_em_andamento():
                return
            threading.Thread(target=backend.executar_acao_por_id, args=(chave, *args),
                             kwargs={"perfil": perfil}, daemon=True).start()
            page.run_task(_rolar_para_o_progresso)
        if chave not in ("script_completo", "instalar_softwares", "atualizar_sistema", "desempenho_completo"):
            executar()
            return
        from perfis import PERFIS, recomendado
        rec = recomendado()
        def escolher(perfil):
            page.pop_dialog()
            executar(perfil)
        page.show_dialog(ft.AlertDialog(
            modal=True, title=ft.Text("Escolha o modo de execução"),
            content=ft.Column([
                ft.Text("O modo recomendado é apenas uma sugestão."),
                *[ft.Button(nome + (" — recomendado" if k == rec else ""),
                            on_click=lambda _, k=k: escolher(k))
                  for k, (nome, _) in PERFIS.items()]
            ], tight=True),
            actions=[ft.TextButton("Voltar", on_click=lambda _: page.pop_dialog())],
        ))

    def pular_etapa(_=None):
        if execucao.controle.pedir_pular():
            print("\x1b[33m» Pulando a etapa atual...\x1b[0m")
        else:
            notificar("Nenhuma tarefa em andamento.", WARNING)

    def cancelar_acao(_=None):
        if execucao.controle.pedir_cancelar():
            print("\x1b[33m■ Cancelando a ação...\x1b[0m")
        else:
            notificar("Nenhuma tarefa em andamento.", WARNING)

    # Perguntas Sim/Não do backend viram uma janela (a tarefa espera a resposta)
    def perguntar_na_janela(pergunta: str, padrao: bool) -> bool:
        resposta = {"valor": padrao}
        respondido = threading.Event()

        def responder(valor):
            resposta["valor"] = valor
            respondido.set()
            try:
                page.pop_dialog()
            except Exception:
                pass

        dialogo = ft.AlertDialog(
            modal=True,
            title=ft.Text("Confirmação"),
            content=ft.Text(pergunta),
            actions=[
                ft.TextButton("Não", on_click=lambda _: responder(False)),
                ft.Button("Sim", bgcolor=PRIMARY, color="#0b1020", on_click=lambda _: responder(True)),
            ],
        )
        print(f"\x1b[96m? {pergunta}\x1b[0m")
        try:
            page.show_dialog(dialogo)
        except Exception:
            return padrao
        while not respondido.wait(0.25):
            if execucao.controle.cancelado or not estado["ativo"]:
                try:
                    page.pop_dialog()
                except Exception:
                    pass
                break
        print(f"\x1b[96m   Resposta: {'Sim' if resposta['valor'] else 'Não'}\x1b[0m")
        return resposta["valor"]

    execucao.registrar_manipulador_perguntas(perguntar_na_janela)

    # ------------------------------------------------------------------
    # Painel de progresso (fica visível em todas as abas)
    # ------------------------------------------------------------------
    prog_titulo = ft.Text("", size=15, weight=ft.FontWeight.BOLD, color="#ffffff")
    prog_chip_txt = ft.Text("", size=11, weight=ft.FontWeight.W_600, color="#0b1020")
    prog_chip = ft.Container(content=prog_chip_txt, bgcolor=PRIMARY, border_radius=10,
                             padding=ft.Padding.symmetric(horizontal=10, vertical=3))
    prog_pct = ft.Text("", size=22, weight=ft.FontWeight.BOLD, color="#16C60C", width=80)
    prog_barra = ft.ProgressBar(value=0, color="#16C60C", bgcolor="#141626", height=10, border_radius=5, expand=True)
    prog_caminho = ft.Text("", size=13, color="#ffffff", selectable=True)
    prog_detalhe = ft.Text("", size=12, color=TEXT_MUTED, selectable=True)
    prog_tempos = ft.Text("", size=12, color=TEXT_MUTED)
    btn_pular = ft.OutlinedButton("Pular etapa", icon=Icons.SKIP_NEXT_ROUNDED, on_click=pular_etapa)
    btn_cancelar = ft.Button("Cancelar", icon=Icons.STOP_ROUNDED, bgcolor=ERROR, color="#ffffff", on_click=cancelar_acao)

    CHAVE_PROGRESSO = ft.ScrollKey("painel_progresso")
    painel_progresso = ft.Container(
        content=ft.Column(
            [
                ft.Row(
                    [
                        ft.Row([ft.Icon(Icons.AUTORENEW_ROUNDED, color=PRIMARY, size=20), prog_titulo, prog_chip], spacing=10),
                        ft.Row([btn_pular, btn_cancelar], spacing=10),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                ft.Row([prog_pct, prog_barra], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                prog_caminho,
                prog_detalhe,
                prog_tempos,
            ],
            spacing=6,
        ),
        bgcolor=CARD,
        border_radius=14,
        padding=16,
        border=ft.Border.all(1, BORDA),
        visible=False,
        key=CHAVE_PROGRESSO,
    )

    def atualizar_painel_progresso() -> bool:
        snap = execucao.progresso.instantaneo()
        situacao = snap["estado"]
        if situacao == "ocioso":
            if painel_progresso.visible:
                painel_progresso.visible = False
                return True
            return False

        painel_progresso.visible = True
        prog_titulo.value = snap["titulo"]
        rotulos = {
            "executando": ("EM ANDAMENTO", PRIMARY),
            "concluido": ("CONCLUÍDO", SUCCESS),
            "aviso": ("CONCLUÍDO COM FALHAS", WARNING),
            "cancelado": ("CANCELADO", WARNING),
            "erro": ("ERRO", ERROR),
        }
        prog_chip_txt.value, prog_chip.bgcolor = rotulos.get(situacao, ("", PRIMARY))
        rodando = situacao == "executando"
        btn_pular.visible = rodando
        btn_cancelar.visible = rodando

        pct = snap["porcentagem"]
        if rodando and pct is None:
            prog_barra.value = None  # animação de "trabalhando" quando não há porcentagem
            prog_pct.value = "..."
        else:
            valor = (pct if pct is not None else 0) / 100.0
            prog_barra.value = valor
            prog_pct.value = f"{(pct or 0):.0f}%"
        prog_barra.color = {"cancelado": WARNING, "erro": ERROR, "aviso": WARNING}.get(situacao, "#16C60C")

        if rodando:
            prog_caminho.value = " › ".join(snap["caminho"]) or "Preparando..."
            prog_detalhe.value = snap["detalhe"] or ""
            tempos = (f"Tempo total: {execucao.formatar_tempo(snap['tempo_total'])}   •   "
                      f"Nesta etapa: {execucao.formatar_tempo(snap['tempo_etapa'])}   •   ")
            parado = snap["sem_atividade"]
            if parado >= 30:
                tempos += (f"Sem nova saída há {execucao.formatar_tempo(parado)} — o processo continua rodando; "
                           f"se quiser seguir sem esta etapa, use \"Pular etapa\".")
                prog_tempos.color = WARNING
            else:
                tempos += "Atividade recente ✓"
                prog_tempos.color = TEXT_MUTED
            prog_tempos.value = tempos
        else:
            prog_caminho.value = snap["mensagem_final"] or {
                "concluido": "Tarefa finalizada.", "cancelado": "Tarefa cancelada.", "erro": "A tarefa terminou com erro.",
                "aviso": "Tarefa finalizada com falhas em alguma etapa.",
            }.get(situacao, "")
            prog_detalhe.value = "Veja os detalhes no console."
            prog_tempos.value = f"Duração: {execucao.formatar_tempo(snap['tempo_total'])}"
            prog_tempos.color = TEXT_MUTED
        return True

    # ------------------------------------------------------------------
    # Console (espelho fiel do modo Terminal)
    # ------------------------------------------------------------------
    lista_console = ft.ListView(expand=True, spacing=0, auto_scroll=True, padding=10)
    linhas_ui = []

    def _texto_linha(trechos):
        if not trechos:
            return ft.Text(" ", size=13, font_family=FONTE_TERMINAL, color=COR_PADRAO_TERMINAL)
        return ft.Text(
            spans=[ft.TextSpan(t, style=ft.TextStyle(color=c or COR_PADRAO_TERMINAL, font_family=FONTE_TERMINAL, size=13))
                   for t, c in trechos],
            size=13,
            font_family=FONTE_TERMINAL,
            selectable=True,
        )

    def sincronizar_console() -> bool:
        removidas, mudancas, total = terminal.coletar_mudancas()
        if not removidas and not mudancas and len(linhas_ui) == total:
            return False
        if removidas:
            del linhas_ui[:removidas]
            del lista_console.controls[:removidas]
        while len(linhas_ui) < total:
            ctrl = _texto_linha([])
            linhas_ui.append(ctrl)
            lista_console.controls.append(ctrl)
        for i, trechos in mudancas.items():
            if i < len(linhas_ui):
                novo = _texto_linha(trechos)
                linhas_ui[i] = novo
                lista_console.controls[i] = novo
        return True

    def limpar_console(_=None):
        terminal.limpar()
        linhas_ui.clear()
        lista_console.controls.clear()
        page.update()

    ALTURA_CONSOLE = 320
    console_container = ft.Container(content=lista_console, bgcolor=FUNDO_TERMINAL, border_radius=10,
                                     border=ft.Border.all(1, "#2a304d"), height=ALTURA_CONSOLE)
    btn_expandir = ft.IconButton(icon=Icons.OPEN_IN_FULL_ROUNDED, tooltip="Expandir/recolher o console",
                                 icon_color=TEXT_MUTED)

    painel_console = ft.Container(
        content=ft.Column(
            [
                ft.Row(
                    [
                        ft.Row([ft.Icon(Icons.TERMINAL_ROUNDED, size=18, color=PRIMARY),
                                ft.Text("Console (igual ao modo Terminal)", size=14, weight=ft.FontWeight.W_600, color="#ffffff")],
                               spacing=8),
                        ft.Row([ft.IconButton(icon=Icons.DELETE_OUTLINE, tooltip="Limpar console",
                                              icon_color=TEXT_MUTED, on_click=limpar_console), btn_expandir], spacing=0),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                console_container,
            ],
            spacing=6,
            expand=True,
        ),
        bgcolor=CARD,
        border_radius=14,
        padding=12,
        border=ft.Border.all(1, BORDA),
    )

    # ------------------------------------------------------------------
    # Métricas do dashboard
    # ------------------------------------------------------------------
    cpu_val_txt = ft.Text("0%", size=26, weight=ft.FontWeight.BOLD, color=PRIMARY)
    cpu_bar = ft.ProgressBar(value=0, color=PRIMARY, bgcolor="#141626", height=8)
    ram_val_txt = ft.Text("0%", size=26, weight=ft.FontWeight.BOLD, color=SECONDARY)
    ram_sub_txt = ft.Text("Calculando...", size=11, color=TEXT_MUTED)
    ram_bar = ft.ProgressBar(value=0, color=SECONDARY, bgcolor="#141626", height=8)
    disk_val_txt = ft.Text("0%", size=26, weight=ft.FontWeight.BOLD, color=WARNING)
    disk_sub_txt = ft.Text("Calculando...", size=11, color=TEXT_MUTED)
    disk_bar = ft.ProgressBar(value=0, color=WARNING, bgcolor="#141626", height=8)

    def card(conteudo, expand=None, width=None, padding=18):
        return ft.Container(content=conteudo, bgcolor=CARD, border_radius=14, padding=padding,
                            border=ft.Border.all(1, BORDA), expand=expand, width=width)

    def criar_card_metrica(titulo, icone, valor_ctrl, sub_ctrl, barra_ctrl, cor_destaque):
        return card(ft.Column([ft.Row([ft.Icon(icone, color=cor_destaque, size=22),
                                       ft.Text(titulo, size=14, weight=ft.FontWeight.W_600, color="#ffffff")], spacing=8),
                               valor_ctrl, sub_ctrl, barra_ctrl], spacing=8), expand=True)

    def botao_acao(texto, icone, chave, principal=False, cor=None):
        if principal:
            return ft.Button(texto, icon=icone, bgcolor=cor or PRIMARY, color="#0b1020", height=46,
                             on_click=lambda _: iniciar_acao(chave))
        return ft.OutlinedButton(texto, icon=icone, height=46, on_click=lambda _: iniciar_acao(chave))

    def cabecalho(titulo, subtitulo):
        return ft.Column([ft.Text(titulo, size=24, weight=ft.FontWeight.BOLD, color="#ffffff"),
                          ft.Text(subtitulo, size=13, color=TEXT_MUTED)], spacing=2)

    # ------------------------------------------------------------------
    # Abas (todas as funções do menu do Terminal)
    # ------------------------------------------------------------------
    def titulo_secao(texto, icone, cor=PRIMARY):
        return ft.Row([ft.Icon(icone, color=cor, size=20),
                       ft.Text(texto, size=16, weight=ft.FontWeight.W_600, color="#ffffff")], spacing=8)

    def cards_ativacao():
        """Cartões de ativação (Windows e Office), usados no Dashboard e na aba Ativação."""
        servidores_win = config.get("activation_servers", {}).get("windows", ["kms8.msguides.com"])
        servidores_off = config.get("activation_servers", {}).get("office", ["kms8.msguides.com"])

        dd_win = ft.Dropdown(
            label="Servidor KMS (Windows)",
            value=estado["kms_windows"],
            options=[ft.dropdown.Option(s) for s in servidores_win],
            border_color="#3a4166",
            focused_border_color=PRIMARY,
            expand=True,
            on_select=lambda e: estado.update({"kms_windows": e.control.value}),
        )
        dd_off = ft.Dropdown(
            label="Servidor KMS (Office)",
            value=estado["kms_office"],
            options=[ft.dropdown.Option(s) for s in servidores_off],
            border_color="#3a4166",
            focused_border_color=SECONDARY,
            expand=True,
            on_select=lambda e: estado.update({"kms_office": e.control.value}),
        )
        return ft.Row(
            [
                card(ft.Column([
                    ft.Row([ft.Icon(Icons.WINDOW, color=PRIMARY, size=26), ft.Text("Windows", size=18, weight=ft.FontWeight.BOLD)]),
                    ft.Text("Tenta múltiplos servidores KMS e, se necessário, aplica Massgrave (MAS: HWID / KMS38 / OnlineKMS).", size=12, color=TEXT_MUTED),
                    ft.Row([dd_win]),
                    ft.Button("Verificar e Ativar Windows", icon=Icons.CHECK_CIRCLE, bgcolor=PRIMARY, color="#0b1020",
                              on_click=lambda _: iniciar_acao("ativar_windows")),
                ], spacing=14), expand=True, padding=20),
                card(ft.Column([
                    ft.Row([ft.Icon(Icons.ARTICLE, color=WARNING, size=26), ft.Text("Microsoft Office", size=18, weight=ft.FontWeight.BOLD)]),
                    ft.Text("Tenta ativação via ospp.vbs + KMS e, em caso de falha, aciona Massgrave (MAS: Ohook / OnlineKMS).", size=12, color=TEXT_MUTED),
                    ft.Row([dd_off]),
                    ft.Button("Ativar Pacote Office", icon=Icons.CHECK_CIRCLE, bgcolor=WARNING, color="#0b1020",
                              on_click=lambda _: iniciar_acao("ativar_office")),
                ], spacing=14), expand=True, padding=20),
            ],
            spacing=16,
            vertical_alignment=ft.CrossAxisAlignment.START,
        )

    def view_dashboard():
        so_nome = f"{platform.system()} {platform.release()}"
        admin_ok = backend.verificar_admin() if backend and hasattr(backend, "verificar_admin") else False
        badge_cor = SUCCESS if admin_ok else WARNING
        badge_txt = "Administrador / Root" if admin_ok else "Usuário Padrão"
        # A rolagem é da área inteira (Painel de Controle, Ações Rápidas, Ativação
        # e o Console logo abaixo): quem não couber na tela fica mais para baixo.
        return ft.Column(
            [
                ft.Row(
                    [
                        cabecalho("Painel de Controle", f"Monitoramento em tempo real • {so_nome}"),
                        ft.Container(
                            content=ft.Row([ft.Icon(Icons.SHIELD, size=16, color=badge_cor),
                                            ft.Text(badge_txt, size=12, color=badge_cor, weight=ft.FontWeight.W_600)], spacing=6),
                            bgcolor="#1c2036", padding=ft.Padding.symmetric(horizontal=12, vertical=6),
                            border_radius=20, border=ft.Border.all(1, badge_cor),
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                ft.Row(
                    [
                        criar_card_metrica("Uso de CPU", Icons.MEMORY, cpu_val_txt,
                                           ft.Text(f"{os.cpu_count() or 1} núcleos lógicos", size=11, color=TEXT_MUTED), cpu_bar, PRIMARY),
                        criar_card_metrica("Memória RAM", Icons.STORAGE, ram_val_txt, ram_sub_txt, ram_bar, SECONDARY),
                        criar_card_metrica("Armazenamento", Icons.DISC_FULL, disk_val_txt, disk_sub_txt, disk_bar, WARNING),
                    ],
                    spacing=16,
                ),
                titulo_secao("Ações Rápidas", Icons.BOLT_ROUNDED),
                ft.Row(
                    [
                        botao_acao("Executar Script Completo", Icons.PLAY_ARROW_ROUNDED, "script_completo", principal=True),
                        botao_acao("Atualizar Sistema", Icons.SYSTEM_UPDATE_ALT, "atualizar_sistema", principal=True, cor=SECONDARY),
                        ft.OutlinedButton("Instalar Softwares", icon=Icons.APPS_ROUNDED, height=46, on_click=lambda _: navegar("softwares")),
                        botao_acao("Ativar Windows", Icons.VERIFIED_USER, "ativar_windows"),
                        botao_acao("Ativar Office", Icons.DESCRIPTION, "ativar_office"),
                        botao_acao("Otimizar Desempenho", Icons.SPEED_ROUNDED, "desempenho_completo"),
                    ],
                    spacing=12,
                    wrap=True,
                    run_spacing=12,
                ),
                titulo_secao("Ativação do Windows e Office", Icons.VERIFIED_USER_ROUNDED),
                cards_ativacao(),
            ],
            spacing=16,
        )

    def view_ativacao():
        return ft.Column(
            [
                cabecalho("Ativação de Licenças", "Gerencie a ativação do Windows e do pacote Microsoft Office."),
                cards_ativacao(),
            ],
            spacing=16,
        )

    def view_softwares():
        lista = list(getattr(backend, "SOFTWARES_INSTALAVEIS", [])) if backend else []
        descricoes = {
            "Adobe Acrobat Reader": "Leitor de PDF",
            "Google Chrome": "Navegador",
            "Mozilla Firefox": "Navegador",
            "WinRAR": "Compactador de arquivos",
            "VLC Media Player": "Player de vídeo e música",
            "Microsoft Office": "Word, Excel e PowerPoint (Office 2019 Pro Plus)" if IS_WINDOWS else "No Linux instala o LibreOffice",
        }
        checks = []

        def alternar(nome, marcado):
            if marcado:
                estado["softwares_selecionados"].add(nome)
            else:
                estado["softwares_selecionados"].discard(nome)

        for nome in lista:
            instalado = IS_WINDOWS and backend and backend.localizar_executavel(nome)
            checks.append(
                card(ft.Row(
                    [
                        ft.Checkbox(value=nome in estado["softwares_selecionados"], active_color=PRIMARY,
                                    on_change=lambda e, n=nome: alternar(n, e.control.value)),
                        ft.Column([ft.Text(nome, size=15, weight=ft.FontWeight.BOLD, color="#ffffff"),
                                   ft.Text(descricoes.get(nome, ""), size=12, color=TEXT_MUTED)], spacing=2, expand=True),
                        ft.Container(ft.Text("instalado", size=11, color="#0b1020", weight=ft.FontWeight.W_600),
                                     bgcolor=SUCCESS, border_radius=8, padding=ft.Padding.symmetric(horizontal=8, vertical=2),
                                     visible=bool(instalado)),
                    ],
                    spacing=10,
                ), width=330, padding=12)
            )

        def instalar(selecionados):
            if not selecionados:
                notificar("Selecione pelo menos um software.", WARNING)
                return
            ordem = [n for n in lista if n in selecionados]
            iniciar_acao("instalar_softwares", ordem)

        def marcar_todos(valor):
            estado["softwares_selecionados"] = set(lista) if valor else set()
            navegar("softwares")

        return ft.Column(
            [
                ft.Row(
                    [
                        cabecalho("Instalação de Softwares", "Os mesmos programas do modo Terminal."),
                        ft.Row([
                            ft.OutlinedButton("Marcar todos", on_click=lambda _: marcar_todos(True)),
                            ft.OutlinedButton("Limpar", on_click=lambda _: marcar_todos(False)),
                        ], spacing=8),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    wrap=True,
                ),
                ft.Row(checks, wrap=True, spacing=12, run_spacing=12),
                ft.Row(
                    [
                        ft.Button("Instalar Selecionados", icon=Icons.DOWNLOAD_ROUNDED, bgcolor=SUCCESS, color="#0b1020",
                                  height=46, on_click=lambda _: instalar(set(estado["softwares_selecionados"]))),
                        ft.OutlinedButton("Instalar Todos", icon=Icons.DOWNLOAD_FOR_OFFLINE_ROUNDED, height=46,
                                          on_click=lambda _: instalar(set(lista))),
                    ],
                    spacing=12,
                ),
            ],
            spacing=16,
        )

    def view_atualizar():
        sistema_desc = (
            "Windows Update (API nativa, uma atualização por vez, com progresso) + Winget para os aplicativos."
            if IS_WINDOWS
            else "Gerenciador nativo (APT / Pacman / DNF / Zypper) + Flatpak, com a saída ao vivo."
        )
        return ft.Column(
            [
                cabecalho("Atualizar Sistema", sistema_desc),
                card(ft.Column([
                    ft.Row([ft.Icon(Icons.SYSTEM_UPDATE_ALT, color=PRIMARY, size=28),
                            ft.Text(f"Atualização completa ({platform.system()})", size=18, weight=ft.FontWeight.BOLD)], spacing=10),
                    ft.Text("Acompanhe a porcentagem, a atualização atual e o tempo no painel de progresso. "
                            "Se alguma etapa demorar demais, use \"Pular etapa\".", size=13, color=TEXT_MUTED),
                    ft.Button("Iniciar Atualização Completa", icon=Icons.ROCKET_LAUNCH, bgcolor=PRIMARY, color="#0b1020",
                              height=48, on_click=lambda _: iniciar_acao("atualizar_sistema")),
                ], spacing=14), padding=22),
            ],
            spacing=16,
        )

    def view_desempenho():
        def opcao(titulo, descricao, icone, chave, principal=False):
            return card(ft.Column([
                ft.Row([ft.Icon(icone, color=PRIMARY if principal else TEXT_MUTED), ft.Text(titulo, size=16, weight=ft.FontWeight.BOLD)], spacing=8),
                ft.Text(descricao, size=12, color=TEXT_MUTED),
                ft.Button("Executar", bgcolor=PRIMARY if principal else "#323856", color="#0b1020" if principal else "#ffffff",
                          on_click=lambda _: iniciar_acao(chave)),
            ], spacing=12), expand=True)

        return ft.Column(
            [
                cabecalho("Otimização e Desempenho", "As mesmas opções do menu \"Configurações de desempenho\" do modo Terminal."),
                ft.Row(
                    [
                        opcao("Aplicar todas as configurações", "Desativa serviços desnecessários e ajusta a aparência para melhor desempenho.",
                              Icons.SPEED_ROUNDED, "desempenho_completo", principal=True),
                        opcao("Desativar serviços do Windows", "Ajusta SysMain (Superfetch), preservando o Windows Update.",
                              Icons.MISCELLANEOUS_SERVICES_ROUNDED, "desativar_servicos"),
                        opcao("Configurar aparência", "Abre as Opções de Desempenho e aplica o ajuste de melhor desempenho.",
                              Icons.PALETTE_ROUNDED, "aparencia"),
                    ],
                    spacing=14,
                ),
            ],
            spacing=16,
        )

    # ------------------------------------------------------------------
    # Navegação
    # ------------------------------------------------------------------
    conteudo_principal = ft.Container(content=view_dashboard())
    # Uma única área com rolagem: a aba atual e, logo abaixo, o Console. No
    # Dashboard isso deixa Painel de Controle, Ações Rápidas, Ativação e Console
    # na mesma parte da tela (o que não couber fica mais para baixo, na rolagem).
    # A barra de progresso da etapa fica nessa mesma área, logo acima do Console.
    area_rolagem = ft.Column([conteudo_principal, painel_progresso, painel_console], spacing=16,
                             scroll=ft.ScrollMode.AUTO, expand=True)
    botoes_menu = {}
    mapa_views = {
        "dashboard": view_dashboard,
        "ativacao": view_ativacao,
        "softwares": view_softwares,
        "atualizar": view_atualizar,
        "desempenho": view_desempenho,
    }

    async def _rolar_para_o_progresso():
        # Leva a tela até a barra de progresso (fica logo acima do Console).
        await asyncio.sleep(0.8)
        try:
            await area_rolagem.scroll_to(scroll_key=CHAVE_PROGRESSO, duration=300)
        except Exception:
            pass

    async def _rolar_para_o_topo():
        try:
            await area_rolagem.scroll_to(offset=0, duration=200)
        except Exception:
            pass

    def navegar(chave: str):
        mudou_de_aba = estado["aba_atual"] != chave
        estado["aba_atual"] = chave
        conteudo_principal.content = mapa_views[chave]()
        for k, btn_container in botoes_menu.items():
            ativo = k == chave
            btn_container.bgcolor = "#242a47" if ativo else None
            btn_container.border = ft.Border.only(left=ft.BorderSide(3, PRIMARY)) if ativo else None
            icones_menu[k].color = PRIMARY if ativo else TEXT_MUTED
        if estado["console_expandido"]:
            alternar_console()
        page.update()
        if mudou_de_aba:
            page.run_task(_rolar_para_o_topo)

    def alternar_console(_=None):
        estado["console_expandido"] = not estado["console_expandido"]
        expandido = estado["console_expandido"]
        conteudo_principal.visible = not expandido
        area_rolagem.scroll = None if expandido else ft.ScrollMode.AUTO
        painel_console.expand = expandido
        console_container.height = None if expandido else ALTURA_CONSOLE
        console_container.expand = expandido
        btn_expandir.icon = Icons.CLOSE_FULLSCREEN_ROUNDED if expandido else Icons.OPEN_IN_FULL_ROUNDED
        page.update()

    btn_expandir.on_click = alternar_console

    icones_menu = {}

    def criar_item_menu(chave: str, rotulo: str, icone):
        ativo = estado["aba_atual"] == chave
        icones_menu[chave] = ft.Icon(icone, color=PRIMARY if ativo else TEXT_MUTED, size=20)
        c = ft.Container(
            content=ft.Row([icones_menu[chave],
                            ft.Text(rotulo, size=14, color="#ffffff", weight=ft.FontWeight.W_500)], spacing=12),
            padding=ft.Padding.symmetric(horizontal=16, vertical=12),
            border_radius=10,
            bgcolor="#242a47" if ativo else None,
            border=ft.Border.only(left=ft.BorderSide(3, PRIMARY)) if ativo else None,
            ink=True,
            on_click=lambda _: navegar(chave),
        )
        botoes_menu[chave] = c
        return c

    status_global_txt = ft.Text("Sistema pronto", size=12, color=TEXT_MUTED)

    def logo_app():
        """Ícone do programa (o mesmo do icon.ico) no topo da barra lateral."""
        caminho = os.path.join(BASE_DIR, "recursos", "icone.png")
        try:
            with open(caminho, "rb") as f:
                return ft.Image(src=f.read(), width=34, height=34)
        except OSError:
            return ft.Icon(Icons.BUILD_CIRCLE, color=PRIMARY, size=32)

    sidebar = ft.Container(
        content=ft.Column(
            [
                ft.Container(
                    content=ft.Row([logo_app(),
                                    ft.Column([ft.Text(NOME_APP, size=17, weight=ft.FontWeight.BOLD, color="#ffffff"),
                                               ft.Text(f"v{VERSAO}", size=11, color=SECONDARY)], spacing=0)], spacing=10),
                    padding=ft.Padding.only(left=12, right=12, top=16, bottom=20),
                ),
                criar_item_menu("dashboard", "Dashboard", Icons.DASHBOARD_ROUNDED),
                criar_item_menu("ativacao", "Ativação", Icons.VERIFIED_USER_ROUNDED),
                criar_item_menu("softwares", "Softwares", Icons.APPS_ROUNDED),
                criar_item_menu("atualizar", "Atualizar Sistema", Icons.SYSTEM_UPDATE_ALT),
                criar_item_menu("desempenho", "Desempenho", Icons.SPEED_ROUNDED),
                ft.Container(expand=True),
                ft.Divider(color="#2a304d"),
                ft.Container(content=status_global_txt, padding=10),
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
                ft.Container(
                    content=area_rolagem,
                    expand=True,
                    padding=20,
                ),
            ],
            expand=True,
            spacing=0,
        )
    )

    # Mesmas boas-vindas do modo Terminal
    if backend is not None:
        try:
            backend.mostrar_banner()
        except Exception:
            pass
    print(f"\x1b[90mInterface gráfica iniciada. Tudo o que aparece aqui é o mesmo conteúdo do modo Terminal.\x1b[0m")

    # ------------------------------------------------------------------
    # Atualização da tela em tempo real (console, progresso e métricas)
    # ------------------------------------------------------------------
    async def loop_interface():
        if psutil is not None:
            try:
                psutil.cpu_percent(interval=None)
            except Exception:
                pass
        ultimo_metricas = 0.0
        while estado["ativo"]:
            mudou = False
            try:
                mudou |= sincronizar_console()
                mudou |= atualizar_painel_progresso()
                rodando = execucao.acao_em_andamento()
                novo_status = "Executando tarefa..." if rodando else "Sistema pronto"
                if status_global_txt.value != novo_status:
                    status_global_txt.value = novo_status
                    mudou = True

                agora = time.monotonic()
                if agora - ultimo_metricas >= 1.0:
                    ultimo_metricas = agora
                    cpu, ram, ram_txt, disk, disk_txt = await asyncio.to_thread(obter_metricas_sistema)
                    cpu_val_txt.value = f"{cpu:.0f}%"
                    cpu_bar.value = min(1.0, max(0.0, cpu / 100.0))
                    ram_val_txt.value = f"{ram:.0f}%"
                    ram_sub_txt.value = ram_txt
                    ram_bar.value = min(1.0, max(0.0, ram / 100.0))
                    disk_val_txt.value = f"{disk:.0f}%"
                    disk_sub_txt.value = disk_txt
                    disk_bar.value = min(1.0, max(0.0, disk / 100.0))
                    mudou = True

                if mudou:
                    page.update()
            except Exception as exc:
                if not estado["ativo"]:
                    break
                print(f"\x1b[31m✗ Erro ao atualizar a tela: {exc}\x1b[0m")
                await asyncio.sleep(1.0)
            await asyncio.sleep(0.15)

    def on_disconnect(_):
        estado["ativo"] = False
        execucao.controle.pedir_cancelar()
        execucao.registrar_manipulador_perguntas(None)

    page.on_disconnect = on_disconnect
    page.run_task(loop_interface)


def iniciar_interface():
    if hasattr(ft, "run"):
        ft.run(main)
    else:
        ft.app(target=main)


if __name__ == "__main__":
    iniciar_interface()
