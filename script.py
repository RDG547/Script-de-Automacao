# Imports multiplataforma
import platform
import os
import sys
import time
import threading
import subprocess
import logging
import shutil
import ctypes
import json
import re

try:
    import requests
except ImportError:
    requests = None

try:
    import colorama
    from colorama import Fore, Style
except ImportError:
    class _ColoramaFallback:
        @staticmethod
        def init(autoreset=True):
            pass

    class Fore:
        RED = "[31m"
        GREEN = "[32m"
        YELLOW = "[33m"
        CYAN = "[36m"
        WHITE = "[37m"
        LIGHTBLUE_EX = "[94m"
        LIGHTCYAN_EX = "[96m"

    class Style:
        RESET_ALL = "[0m"

    colorama = _ColoramaFallback()

try:
    from tqdm import tqdm
except ImportError:
    def tqdm(iterable, **kwargs):
        return iterable

IS_WINDOWS = platform.system() == "Windows"

# Imports exclusivos do Windows (protegidos para abrir normalmente no Linux)
if IS_WINDOWS:
    from pywinauto import Application
    from pywinauto.findwindows import ElementNotFoundError
    from pywinauto.timings import TimeoutError
    from elevate import elevate
    import winshell
    import winsound
else:
    Application = None
    ElementNotFoundError = Exception
    TimeoutError = Exception
    elevate = None
    winshell = None
    winsound = None

# Inicializar colorama
colorama.init(autoreset=True)

# Importar funções utilitárias do utils.py
from utils import (
    executar_comando_powershell,
    obter_pasta_logs,
    pausar_console,
    registrar_erro_em_arquivo,
    verificar_e_iniciar_servico,
)

# Função para verificar instalação do Office (movida do interface.py)
def verificar_office_instalado():
    """Verifica se o Microsoft Office está instalado e retorna o caminho do ospp.vbs."""
    possiveis_caminhos = [
        r"C:\Program Files\Microsoft Office\Office16\ospp.vbs",
        r"C:\Program Files (x86)\Microsoft Office\Office16\ospp.vbs",
        r"C:\Program Files\Microsoft Office\Office15\ospp.vbs",
        r"C:\Program Files (x86)\Microsoft Office\Office15\ospp.vbs"
    ]

    for caminho in possiveis_caminhos:
        if os.path.exists(caminho):
            return caminho

    return None

# Animações - Spinner para operações em segundo plano
class Spinner:
    """Mostra um indicador de carregamento (spinner) no console."""
    def __init__(self, message="Processando", delay=0.1):
        self.message = message
        self.delay = delay
        self.spinner_chars = ['⠋', '⠙', '⠹', '⠸', '⠼', '⠴', '⠦', '⠧', '⠇', '⠏']
        self.busy = False
        self.spinner_thread = None
        self.lock = threading.Lock()  # Adiciona um lock para evitar sobreposição

    def spinner_task(self):
        """Tarefa que mostra o spinner girando."""
        while self.busy:
            for char in self.spinner_chars:
                with self.lock:
                    # Limpar a linha atual antes de imprimir
                    sys.stdout.write('\r' + ' ' * (len(self.message) + 20))
                    sys.stdout.write(f'\r{Fore.CYAN}{char} {self.message}... {Style.RESET_ALL}')
                    sys.stdout.flush()
                time.sleep(self.delay)

    def __enter__(self):
        """Inicia o spinner ao entrar no contexto."""
        self.busy = True
        self.spinner_thread = threading.Thread(target=self.spinner_task)
        self.spinner_thread.daemon = True
        self.spinner_thread.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Para o spinner ao sair do contexto."""
        self.busy = False
        time.sleep(self.delay * 2)  # Dar mais tempo para o spinner parar
        with self.lock:
            # Limpar completamente a linha do spinner
            sys.stdout.write('\r' + ' ' * (len(self.message) + 20))
            sys.stdout.write('\r')
            sys.stdout.flush()

# Animações - Texto com efeito digitado
def imprimir_digitado(texto, velocidade=0.03, cor=Fore.WHITE):
    """Imprime texto com efeito de digitação."""
    for char in texto:
        sys.stdout.write(f"{cor}{char}{Style.RESET_ALL}")
        sys.stdout.flush()
        time.sleep(velocidade)
    print()

# Barra de progresso personalizada para operações longas
def mostrar_progresso(iteravel, descricao="Progresso", cor=Fore.GREEN, tamanho=50, tamanho_total=None):
    """Mostra uma barra de progresso personalizada para operações longas."""
    # Limpar a linha antes de mostrar a barra para evitar sobreposição
    print('\r' + ' ' * 80, end='\r')

    return tqdm(
        iteravel,
        desc=f"{cor}{descricao}{Style.RESET_ALL}",
        bar_format="{l_bar}{bar}| {n_fmt}/{total_fmt} [{elapsed}<{remaining}]",
        ncols=tamanho,
        total=tamanho_total
    )

# Elementos visuais - Banner ASCII
def mostrar_banner():
    """Exibe um banner ASCII inicial com animação."""
    banner = [
        f"{Fore.CYAN}╔══════════════════════════════════════════════════════════════╗",
        f"{Fore.CYAN}║ {Fore.YELLOW} █████╗ ██╗   ██╗████████╗ ██████╗ ████████╗███████╗ ██████╗ {Fore.CYAN}║",
        f"{Fore.CYAN}║ {Fore.YELLOW}██╔══██╗██║   ██║╚══██╔══╝██╔═══██╗╚══██╔══╝██╔════╝██╔════╝ {Fore.CYAN}║",
        f"{Fore.CYAN}║ {Fore.YELLOW}███████║██║   ██║   ██║   ██║   ██║   ██║   █████╗  ██║      {Fore.CYAN}║",
        f"{Fore.CYAN}║ {Fore.YELLOW}██╔══██║██║   ██║   ██║   ██║   ██║   ██║   ██╔══╝  ██║      {Fore.CYAN}║",
        f"{Fore.CYAN}║ {Fore.YELLOW}██║  ██║╚██████╔╝   ██║   ╚██████╔╝   ██║   ███████╗╚██████╗ {Fore.CYAN}║",
        f"{Fore.CYAN}║ {Fore.YELLOW}╚═╝  ╚═╝ ╚═════╝    ╚═╝    ╚═════╝    ╚═╝   ╚══════╝ ╚═════╝ {Fore.CYAN}║",
        f"{Fore.CYAN}╚══════════════════════════════════════════════════════════════╝",
        f"{Fore.GREEN}    Sistema de Otimização e Automação Multiplataforma v4.0",
        f"{Fore.YELLOW}            Executando com {Fore.RED}{'privilégios de administrador' if verificar_admin() else 'privilégios limitados'}",
        f"{Fore.CYAN}══════════════════════════════════════════════════════════",
    ]

    # Animação de digitação para o banner
    for linha in banner:
        # Imprimir cada linha com pequena pausa
        print(linha)
    print()

# Função para verificar privilégios de administrador
def verificar_admin():
    """Verifica se o programa está rodando como administrador (Windows) ou root (Linux)."""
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

# Configuração de logging com cores
class ColoredConsoleHandler(logging.StreamHandler):
    """Manipulador de console que adiciona cores às mensagens de log."""
    def emit(self, record):
        # Um erro ao escrever um log (console sem suporte a algum caractere,
        # janela fechada...) não pode derrubar o programa inteiro.
        try:
            msg = self.format(record)
            if record.levelno >= logging.ERROR:
                print(f"{Fore.RED}{msg}{Style.RESET_ALL}")
            elif record.levelno >= logging.WARNING:
                print(f"{Fore.YELLOW}{msg}{Style.RESET_ALL}")
            elif record.levelno >= logging.INFO:
                print(f"{Fore.GREEN}{msg}{Style.RESET_ALL}")
            else:
                print(f"{Fore.CYAN}{msg}{Style.RESET_ALL}")
        except Exception:
            self.handleError(record)

def configurar_logging():
    """Configura o sistema de logging com suporte a cores."""
    logger = logging.getLogger()
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        formatter = logging.Formatter('%(asctime)s - %(message)s')

        # O arquivo de log vai para uma pasta gravável (ao lado do .exe ou na
        # pasta temporária) e em UTF-8: no Windows o padrão é cp1252, que não
        # aceita ✓, ⚠, emojis etc. e enchia o console de "--- Logging error ---".
        try:
            caminho_log = os.path.join(obter_pasta_logs(), 'meu_script.log')
            file_handler = logging.FileHandler(caminho_log, mode='w', encoding='utf-8')
            file_handler.setLevel(logging.DEBUG)  # Logs detalhados no arquivo
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)
        except OSError as e:
            print(f"{Fore.YELLOW}⚠ Não foi possível criar o arquivo de log ({e}). Seguindo sem ele.{Style.RESET_ALL}")

        console_handler = ColoredConsoleHandler()  # Handler customizado com cores
        console_handler.setLevel(logging.INFO)  # Logs simplificados no terminal
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)

        # Mensagens internas das bibliotecas só a partir de aviso, para não
        # poluir o console (FLET_LOG_LEVEL continua funcionando para depurar).
        if not os.getenv("FLET_LOG_LEVEL"):
            for nome in ("flet", "flet_desktop", "comtypes"):
                logging.getLogger(nome).setLevel(logging.WARNING)
    return logger

logger = configurar_logging()

# Configurar pyautogui para segurança e performance (apenas no Windows).
# Fica depois do configurar_logging(): um logging.info() antes dele ativava o
# basicConfig padrão e o log colorido + arquivo nunca era montado no Windows.
pyautogui = None
if IS_WINDOWS:
    try:
        import pyautogui as _pyautogui
        pyautogui = _pyautogui
        pyautogui.FAILSAFE = True
        pyautogui.PAUSE = 0.05  # Reduzir para movimento mais fluido
        pyautogui.MINIMUM_DURATION = 0.05
        pyautogui.MINIMUM_SLEEP = 0.02

        # Testar se o pyautogui está funcionando
        pos_teste = pyautogui.position()
        logging.info(f"PyAutoGUI configurado com sucesso. Posição atual do mouse: {pos_teste}")
    except ImportError:
        logging.warning("PyAutoGUI não está disponível")
    except Exception as e:
        logging.warning(f"Problema na configuração do PyAutoGUI: {e}")


# Constantes
GERENCIADOR_DE_PACOTES_CHOCOLATEY = "choco"
URL_DO_SCRIPT_DE_INSTALACAO_DO_CHOCOLATEY = "https://chocolatey.org/install.ps1"
SERVIDOR_KMS = "kms8.msguides.com"
CAMINHO_CSCRIPT = r"C:\Windows\System32\cscript.exe"
CAMINHO_SLMGR = r"C:\Windows\System32\slmgr.vbs"
CAMINHO_CHOCOLATEY = shutil.which(GERENCIADOR_DE_PACOTES_CHOCOLATEY) or r"C:\ProgramData\chocolatey\bin\choco.exe"
COMANDO_POWERSHELL = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command"]

# Verificação de software instalado por executável
def verificar_instalado_por_executavel(caminho_executavel):
    """Verifica se um executável está presente no sistema."""
    logger.debug(f"Verificando se o executável existe: {caminho_executavel}")
    return os.path.exists(caminho_executavel)

def executar_e_logar(comando, mensagem_erro, validar_saida=None):
    """Executa um comando, registra logs detalhados e avalia a saída.

    Args:
        comando (list): O comando a ser executado.
        mensagem_erro (str): Mensagem a ser exibida em caso de erro.
        validar_saida (callable, opcional): Função para validar a saída do comando.

    Returns:
        subprocess.CompletedProcess: Resultado do comando executado.
    """
    try:
        logger.debug(f"Executando comando: {' '.join(comando)}")
        resultado = subprocess.run(
            comando, capture_output=True, text=True, stdin=subprocess.DEVNULL
        )

        logger.debug(f"Código de retorno: {resultado.returncode}")
        logger.debug(f"Saída padrão: {resultado.stdout.strip()}")
        logger.debug(f"Saída de erro: {resultado.stderr.strip()}")

        if resultado.returncode != 0:
            logger.error(f"{mensagem_erro}: {resultado.stderr.strip()} (código {resultado.returncode})")
        elif validar_saida and not validar_saida(resultado.stdout):
            logger.error(f"{mensagem_erro}: Validação de saída falhou.")
            return None

        return resultado
    except FileNotFoundError as fnf_error:
        logger.error(f"Arquivo não encontrado ao executar o comando: {comando[0]} - {fnf_error}")
    except PermissionError as perm_error:
        logger.error(f"Permissão negada ao executar o comando: {comando[0]} - {perm_error}")
    except Exception as e:
        logger.error(f"Erro inesperado ao executar o comando: {e}")
    return None

# Exemplo de validação de saída
def validar_saida_ativacao(stdout):
    """Valida se a ativação do Windows foi bem-sucedida pela saída."""
    return "Status da Licença: Licenciado" in stdout or "License Status: Licensed" in stdout

# Função para criar um atalho específico
def criar_atalho(nome, caminho_executavel, caminho_area_trabalho):
    caminho_atalho = os.path.join(caminho_area_trabalho, f"{nome}.lnk")

    logging.debug(f"Verificando existência do atalho: {caminho_atalho}")

    # Verificar se o atalho já existe como um arquivo
    if os.path.isfile(caminho_atalho):
        return

    try:
        with winshell.Shortcut(caminho_atalho) as atalho:
            atalho.path = caminho_executavel
            atalho.working_directory = os.path.dirname(caminho_executavel)
            atalho.write()
        time.sleep(1)  # Adiciona um delay de 1 segundo após a criação do atalho
    except Exception as e:
        logging.error(f"Erro ao criar atalho para {nome}: {e}")

# Ativação do Office
def verificar_ativacao_do_office():
    """Verifica se o Microsoft Office está ativado."""
    possiveis_caminhos = [
        r"C:\Program Files\Microsoft Office\Office16",
        r"C:\Program Files (x86)\Microsoft Office\Office16"
    ]

    diretorio_office = next((caminho for caminho in possiveis_caminhos if os.path.exists(os.path.join(caminho, "ospp.vbs"))), None)

    if not diretorio_office:
        logging.error("Erro: Não foi possível localizar o arquivo ospp.vbs. O Microsoft Office pode não estar instalado corretamente.")
        return False

    os.chdir(diretorio_office)

    try:
        resultado = subprocess.run(["cscript", "ospp.vbs", "/dstatus"], capture_output=True, text=True)
        if "LICENSE STATUS:  ---LICENSED---" in resultado.stdout.upper():
            return True
    except subprocess.CalledProcessError as e:
        logging.error(f"Erro ao verificar a ativação do Office: {e}")

    return False

# Ativação via Massgrave (MAS - Microsoft Activation Scripts)
def ativar_via_massgrave(modo="HWID"):
    """
    Executa o Microsoft Activation Scripts (Massgrave) via PowerShell em modo silencioso.
    Modos comuns:
      - 'HWID': Ativação digital permanente do Windows 10/11
      - 'Ohook': Ativação permanente do Microsoft Office
      - 'KMS38': Ativação do Windows até 2038
      - 'OnlineKMS': Ativação KMS online (Windows/Office)
    """
    if not IS_WINDOWS:
        logging.warning("Massgrave (MAS) só pode ser executado no Windows.")
        print(f"{Fore.YELLOW}⚠ Massgrave (MAS) disponível apenas no Windows.{Style.RESET_ALL}")
        return False

    try:
        logging.info(f"Iniciando ativação via Massgrave (MAS) - Modo: /{modo}...")
        print(f"{Fore.CYAN}➤ Tentando ativação via Massgrave (MAS /{modo})...{Style.RESET_ALL}")

        # Comando oficial MAS em modo não-interativo (unattended)
        ps_script = f"& ([ScriptBlock]::Create((irm https://get.activated.win))) /{modo}"
        comando = [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy", "Bypass",
            "-Command", ps_script
        ]

        resultado = subprocess.run(
            comando,
            capture_output=True,
            text=True,
            timeout=180
        )

        if resultado.returncode == 0:
            logging.info(f"Massgrave (/{modo}) executado com sucesso.")
            print(f"{Fore.GREEN}✓ Massgrave (/{modo}) executado com sucesso!{Style.RESET_ALL}")
            return True
        else:
            logging.warning(f"Massgrave (/{modo}) retornou código {resultado.returncode}: {resultado.stderr.strip()}")
            return False
    except subprocess.TimeoutExpired:
        logging.error(f"Timeout ao executar Massgrave (/{modo}).")
        return False
    except Exception as e:
        logging.error(f"Erro ao executar Massgrave (/{modo}): {e}")
        return False

def ativar_office():
    """
    Ativa o Microsoft Office usando o arquivo ospp.vbs
    """
    try:
        logging.info("Ativando pacote Office...")

        # Localizar o arquivo ospp.vbs
        ospp_path = verificar_office_instalado()

        if not ospp_path:
            erro_msg = "Não foi possível localizar o arquivo ospp.vbs. O Microsoft Office pode não estar instalado corretamente."
            logging.error(f"Erro: {erro_msg}")
            print(f"Erro: {erro_msg}")
            return False

        # Comando para verificar status atual da licença
        verificar_cmd = f'cscript "{ospp_path}" /dstatus'
        logging.info(f"Verificando status atual do Office: {verificar_cmd}")

        # Executar verificação inicial para ver se já está ativado
        resultado_verificacao = subprocess.run(verificar_cmd, capture_output=True, text=True, shell=True)
        if "LICENSE STATUS:  ---LICENSED---" in resultado_verificacao.stdout.upper() or "STATUS DA LICENÇA:  ---LICENCIADO---" in resultado_verificacao.stdout.upper():
            logging.info("O pacote Office já está ativado.")
            print(f"{Fore.GREEN}✓ O pacote Office já está ativado.{Style.RESET_ALL}")
            return True

        # Lista de chaves KMS para diferentes versões do Office
        chaves_office = {
            "Office 2019 Professional Plus": "NMMKJ-6RK4F-KMJVX-8D9MJ-6MWKP",
            "Office 2019 Standard": "6NWWJ-YQWMR-QKGCB-6TMB3-9D9HK",
            "Office 2016 Professional Plus": "XQNVK-8JYDB-WJ9W3-YJ8YR-WFG99",
            "Office 2016 Standard": "JNRGM-WHDWX-FJJG3-K47QV-DRTFM",
            "Office 2021 Professional Plus": "FXYTK-NJJ8C-GB6DW-3DYQT-6F7TH",
            "Office 2021 Standard": "KDX7X-BNVR8-TXXGX-4Q7Y8-78VT3"
        }

        # Selecionar a chave mais adequada com base na versão instalada
        chave_selecionada = None
        for versao, chave in chaves_office.items():
            logging.info(f"Tentando chave para {versao}")
            ativar_cmd = f'cscript "{ospp_path}" /inpkey:{chave}'

            resultado = subprocess.run(ativar_cmd, capture_output=True, text=True, shell=True)
            if "PRODUCT KEY INSTALLATION SUCCESSFUL" in resultado.stdout.upper() or "INSTALAÇÃO DA CHAVE DO PRODUTO BEM SUCEDIDA" in resultado.stdout.upper():
                logging.info(f"Chave para {versao} instalada com sucesso")
                chave_selecionada = chave
                break
            else:
                logging.warning(f"Falha ao instalar chave para {versao}: {resultado.stdout}")

        # Lista de servidores KMS para tentar
        servidores_kms = [
            "kms.digiboy.ir",
            "kms8.msguides.com",
            "kms9.msguides.com",
            "kms.srv.crsoo.com",
            "s8.uk.to",
            "kms.loli.beer"
        ]

        servidor_sucesso = False
        for servidor in servidores_kms:
            # Configurar servidor KMS
            kms_cmd = f'cscript "{ospp_path}" /sethst:{servidor}'
            logging.info(f"Configurando host KMS: {kms_cmd}")
            resultado_kms = subprocess.run(kms_cmd, capture_output=True, text=True, shell=True)

            # Ativar licença
            act_cmd = f'cscript "{ospp_path}" /act'
            logging.info(f"Ativando licença com servidor {servidor}")
            resultado_act = subprocess.run(act_cmd, capture_output=True, text=True, shell=True)

            # Verificar se a ativação foi bem-sucedida
            if "PRODUCT ACTIVATION SUCCESSFUL" in resultado_act.stdout.upper() or "ATIVAÇÃO DO PRODUTO COM ÊXITO" in resultado_act.stdout.upper():
                logging.info(f"Ativação do Office com servidor {servidor} bem-sucedida!")
                servidor_sucesso = True
                break
            else:
                logging.warning(f"Falha ao ativar com servidor {servidor}. Tentando próximo servidor.")

        # Verificar status final para confirmação
        logging.info("Verificando status final do Office...")
        resultado_final = subprocess.run(verificar_cmd, capture_output=True, text=True, shell=True)

        if "LICENSE STATUS:  ---LICENSED---" in resultado_final.stdout.upper() or "STATUS DA LICENÇA:  ---LICENCIADO---" in resultado_final.stdout.upper():
            logging.info("Ativação do pacote Office confirmada com sucesso!")
            print(f"{Fore.GREEN}✓ Ativação do pacote Office concluída com sucesso!{Style.RESET_ALL}")
            return True
        else:
            if servidor_sucesso:
                logging.info("O servidor KMS relatou sucesso, mas a verificação final não confirma a ativação.")
                print(f"{Fore.YELLOW}⚠ Ativação do pacote Office parcialmente concluída. Pode ser necessário reiniciar o sistema.{Style.RESET_ALL}")
            else:
                logging.warning("KMS padrão falhou para o Office. Tentando Massgrave (MAS /Ohook)...")
                print(f"{Fore.YELLOW}⚠ KMS padrão falhou. Tentando método alternativo (Massgrave /Ohook)...{Style.RESET_ALL}")
                if ativar_via_massgrave("Ohook"):
                    return True
                logging.warning("MAS /Ohook falhou. Tentando Massgrave (/OnlineKMS)...")
                if ativar_via_massgrave("OnlineKMS"):
                    return True
                logging.warning("Não foi possível ativar o pacote Office com nenhum método disponível.")
                print(f"{Fore.RED}✗ Não foi possível ativar o pacote Office com os métodos disponíveis.{Style.RESET_ALL}")
            return False

    except Exception as e:
        logging.error(f"Erro ao ativar pacote Office: {e}")
        print(f"{Fore.RED}✗ Erro ao ativar pacote Office: {e}{Style.RESET_ALL}")
        return False

# Classe AtivadorWindows
class AtivadorWindows:
    """Classe responsável por verificar e ativar o Windows."""

    CHAVE_WINDOWS_PRO = "W269N-WFGWX-YVC9B-4J6C9-T83GX"
    CHAVE_WINDOWS_HOME = "7KNRX-D7KGG-3K4RQ-4WPJ4-YTDFH"
    EDICOES_WINDOWS_7 = [
        "Starter", "Home Basic", "Home Premium", "Professional", "Enterprise"
    ]

    @staticmethod
    def verificar_ativacao_do_windows():
        """Verifica se o Windows está ativado."""
        resultado = executar_comando([CAMINHO_CSCRIPT, "//Nologo", CAMINHO_SLMGR, "/dlv"], "Erro ao verificar ativação do Windows")

        if resultado and resultado.stdout:
            saida = resultado.stdout.replace('Æ', 'ç').replace('‡', 'ç').replace('ä', 'á').replace('ˆ', 'ê')
            if "Status da Licença: Licenciado" in saida or "License Status: Licensed" in saida:
                logging.info("Windows já está ativado.")
                print(f"{Fore.GREEN}✓ Windows já está ativado.{Style.RESET_ALL}")
                return True

        logging.info("Windows não está ativado.")
        print(f"{Fore.YELLOW}! Windows não está ativado. Iniciando processo de ativação...{Style.RESET_ALL}")
        return False

    @staticmethod
    def escolher_chave_produto():
        """Escolhe a chave de produto com base na edição do Windows."""
        try:
            edicao_windows = platform.win32_edition()
            logging.info(f"Edição do Windows detectada: {edicao_windows}")

            if edicao_windows in ['Pro', 'Professional']:
                logging.info("Usando chave de produto para Windows Pro.")
                return AtivadorWindows.CHAVE_WINDOWS_PRO
            elif edicao_windows in ['Home', 'Core', 'CoreSingleLanguage']:
                logging.info("Usando chave de produto para Windows Home.")
                return AtivadorWindows.CHAVE_WINDOWS_HOME
            else:
                logging.error(f"Edição do Windows não suportada: {edicao_windows}")
                return None
        except Exception as e:
            logging.error(f"Erro ao determinar a edição do Windows: {e}")
            return None

    @staticmethod
    def ativar_windows():
        """Tenta ativar o Windows usando todas as formas disponíveis: KMS (múltiplos servidores) e Massgrave (MAS)."""
        versao_windows = platform.version()
        edicao_windows = platform.win32_edition()
        if versao_windows.startswith("6.1") and edicao_windows in AtivadorWindows.EDICOES_WINDOWS_7:
            logging.info(f"Detectado Windows 7 ({edicao_windows}). Executando 'slmgr -rearm'...")
            executar_e_logar([CAMINHO_CSCRIPT, "//Nologo", CAMINHO_SLMGR, "-rearm"], "Erro ao executar 'slmgr -rearm' no Windows 7")
            return

        # 1. Tentativa via KMS com múltiplos servidores
        chave_produto = AtivadorWindows.escolher_chave_produto()
        if chave_produto:
            servidores_kms = [
                SERVIDOR_KMS,
                "kms.digiboy.ir",
                "kms.lotro.cc",
                "kms9.msguides.com",
                "kms.loli.beer",
            ]
            executar_e_logar([CAMINHO_CSCRIPT, "//Nologo", CAMINHO_SLMGR, "/upk"], "Erro ao desinstalar chave de produto")
            executar_e_logar([CAMINHO_CSCRIPT, "//Nologo", CAMINHO_SLMGR, "/ipk", chave_produto], "Erro ao instalar chave de produto")

            for servidor in servidores_kms:
                logging.info(f"Tentando ativação KMS com servidor: {servidor}")
                print(f"{Fore.CYAN}➤ Tentando KMS ({servidor})...{Style.RESET_ALL}")
                executar_e_logar([CAMINHO_CSCRIPT, "//Nologo", CAMINHO_SLMGR, "/skms", servidor], f"Erro ao configurar servidor KMS {servidor}")
                executar_e_logar([CAMINHO_CSCRIPT, "//Nologo", CAMINHO_SLMGR, "/ato"], f"Erro ao ativar Windows via {servidor}")
                if AtivadorWindows.verificar_ativacao_do_windows():
                    return
        else:
            logging.warning("Chave KMS padrão não encontrada para esta edição. Pulando direto para Massgrave (MAS)...")

        # 2. Tentativa via Massgrave (MAS): HWID -> KMS38 -> OnlineKMS
        for modo_mas in ["HWID", "KMS38", "OnlineKMS"]:
            if ativar_via_massgrave(modo_mas):
                if AtivadorWindows.verificar_ativacao_do_windows():
                    return

    @staticmethod
    def verificar_e_ativar_windows():
        """Verifica a ativação do Windows e tenta ativar se não estiver ativado."""
        logging.info("Verificando ativação do Windows...")
        print(f"{Fore.CYAN}Verificando status de ativação do Windows...{Style.RESET_ALL}")

        if AtivadorWindows.verificar_ativacao_do_windows():
            # A mensagem já é exibida dentro da função verificar_ativacao_do_windows
            pass
        else:
            logging.info("Ativando o Windows...")
            print(f"{Fore.CYAN}Iniciando processo de ativação...{Style.RESET_ALL}")
            AtivadorWindows.ativar_windows()

            # Verificar novamente após tentar ativar
            if AtivadorWindows.verificar_ativacao_do_windows():
                logging.info("Windows ativado com sucesso.")
                print(f"{Fore.GREEN}✓ Windows ativado com sucesso!{Style.RESET_ALL}")
            else:
                logging.error("Falha ao ativar o Windows.")
                print(f"{Fore.RED}✗ Não foi possível ativar o Windows. Verifique o log para mais detalhes.{Style.RESET_ALL}")

# Dicionário de configuração de software
CONFIGURACAO_DE_SOFTWARE = {
    'Adobe Acrobat Reader': {
        'caminho_executavel': r'C:\\Program Files\\Adobe\\Acrobat DC\\Acrobat\\Acrobat.exe',
        'argumentos_de_instalacao': ['choco', 'install', '-y', 'adobereader', '--ignore-pending-reboot', '--no-progress']
    },
    'Google Chrome': {
        'caminho_executavel': r'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
        'argumentos_de_instalacao': ['choco', 'install', '-y', 'googlechrome', '--params', '/NoDesktopShortcut', '--ignore-pending-reboot', '--no-progress']
    },
    'Mozilla Firefox': {
        'caminho_executavel': r'C:\\Program Files\\Mozilla Firefox\\firefox.exe',
        'argumentos_de_instalacao': ['choco', 'install', '-y', 'firefox', '--params', '/NoDesktopShortcut', '--ignore-pending-reboot', '--no-progress']
    },
    'Microsoft Edge': {
        'caminho_executavel': r'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
    },
    'WinRAR': {
        'caminho_executavel': r'C:\\Program Files\\WinRAR\\WinRAR.exe',
        'argumentos_de_instalacao': ['choco', 'install', '-y', 'winrar', '--ignore-pending-reboot', '--no-progress']
    },
    'Microsoft Office': {
        'caminho_executavel': r'C:\\Program Files\\Microsoft Office\\root\\Office16\\WINWORD.EXE',
        'argumentos_de_instalacao': [
            'choco', 'install', '-y', 'office2019proplus',
            '--params', '/S /ALLUSERS /LANG pt-br /NOAUTOACTIVATE /NOUPDATE',
            '--ignore-pending-reboot', '--no-progress'
        ],
        'atalhos': ['Word', 'Excel', 'PowerPoint']
    },
    'Word': {
        'caminho_executavel': r'C:\\Program Files\\Microsoft Office\\root\\Office16\\WINWORD.EXE',
    },
    'Excel': {
        'caminho_executavel': r'C:\\Program Files\\Microsoft Office\\root\\Office16\\EXCEL.EXE',
    },
    'PowerPoint': {
        'caminho_executavel': r'C:\\Program Files\\Microsoft Office\\root\\Office16\\POWERPNT.EXE',
    },
}

# Variável para rastrear as atividades executadas
atividades_realizadas = []

# Função genérica para executar comandos
def executar_comando(comando, mensagem_de_erro):
    """Executa um comando e registra erro se houver."""
    try:
        env = os.environ.copy()
        env["PATH"] = f"{os.path.dirname(CAMINHO_CHOCOLATEY)};{env['PATH']}"

        resultado = subprocess.run(
            comando,
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            env=env  # Passa o ambiente configurado
        )

        # Avaliar sucesso ou falha com base no código de retorno
        if resultado.returncode != 0:
            logging.error(f"{mensagem_de_erro}: Código {resultado.returncode}, Saída: {resultado.stdout or 'Nenhuma saída capturada.'}")
        return resultado
    except Exception as e:
        logging.error(f"{mensagem_de_erro}: {e}")
        return None

class InstaladorSoftware:
    """Classe responsável por instalar softwares via Chocolatey."""

    @staticmethod
    def verificar_instalacao_do_chocolatey():
        """Verifica se o Chocolatey está instalado (no Linux retorna True para usar apt/pacman/dnf)."""
        if not IS_WINDOWS:
            return InstaladorSoftware.detectar_gerenciador_linux() is not None
        if shutil.which(GERENCIADOR_DE_PACOTES_CHOCOLATEY) and os.path.exists(CAMINHO_CHOCOLATEY):
            return True
        else:
            return InstaladorSoftware.instalar_chocolatey()

    @staticmethod
    def instalar_chocolatey():
        """Instala o Chocolatey usando um script de instalação remoto e atualiza o PATH."""
        comando_de_instalacao = [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-InputFormat", "None",
            "-ExecutionPolicy", "Bypass",
            "-Command", "iex ((New-Object System.Net.WebClient).DownloadString('https://chocolatey.org/install.ps1'))"
        ]
        resultado = subprocess.run(comando_de_instalacao, capture_output=True, text=True)
        if resultado.returncode == 0:
            # Atualiza o caminho para incluir o diretório do Chocolatey
            chocolatey_path = r"C:\ProgramData\chocolatey\bin"
            os.environ["PATH"] = f"{chocolatey_path};{os.environ['PATH']}"

            # Atualiza o valor global para CAMINHO_CHOCOLATEY
            global CAMINHO_CHOCOLATEY
            CAMINHO_CHOCOLATEY = shutil.which("choco") or r"C:\ProgramData\chocolatey\bin\choco.exe"

            return True
        else:
            logging.error(f"Erro ao instalar Chocolatey: {resultado.stderr}")
            return False

    @staticmethod
    def detectar_gerenciador_linux():
        """Detecta o gerenciador de pacotes disponível no Linux."""
        for pm in ["apt-get", "pacman", "dnf", "zypper", "flatpak"]:
            if shutil.which(pm):
                return pm
        return None

    @staticmethod
    def instalar_software_linux(nome_do_software):
        """Instala softwares compatíveis no Linux usando o gerenciador nativo ou Flatpak."""
        mapa_linux = {
            "Google Chrome": {
                "apt-get": ["bash", "-c", "wget -q -O /tmp/chrome.deb https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb && apt-get install -y /tmp/chrome.deb && rm -f /tmp/chrome.deb"],
                "flatpak": ["flatpak", "install", "-y", "flathub", "com.google.Chrome"],
            },
            "Mozilla Firefox": {
                "apt-get": ["apt-get", "install", "-y", "firefox"],
                "pacman": ["pacman", "-S", "--noconfirm", "firefox"],
                "dnf": ["dnf", "install", "-y", "firefox"],
                "flatpak": ["flatpak", "install", "-y", "flathub", "org.mozilla.firefox"],
            },
            "Firefox": {
                "apt-get": ["apt-get", "install", "-y", "firefox"],
                "pacman": ["pacman", "-S", "--noconfirm", "firefox"],
                "dnf": ["dnf", "install", "-y", "firefox"],
                "flatpak": ["flatpak", "install", "-y", "flathub", "org.mozilla.firefox"],
            },
            "VLC Media Player": {
                "apt-get": ["apt-get", "install", "-y", "vlc"],
                "pacman": ["pacman", "-S", "--noconfirm", "vlc"],
                "dnf": ["dnf", "install", "-y", "vlc"],
                "flatpak": ["flatpak", "install", "-y", "flathub", "org.videolan.VLC"],
            },
            "WinRAR": {
                "apt-get": ["apt-get", "install", "-y", "unrar", "p7zip-full"],
                "pacman": ["pacman", "-S", "--noconfirm", "unrar", "p7zip"],
                "dnf": ["dnf", "install", "-y", "p7zip", "p7zip-plugins"],
            },
            "Adobe Acrobat Reader": {
                "apt-get": ["apt-get", "install", "-y", "evince"],
                "pacman": ["pacman", "-S", "--noconfirm", "evince"],
                "dnf": ["dnf", "install", "-y", "evince"],
            },
            "Adobe Reader": {
                "apt-get": ["apt-get", "install", "-y", "evince"],
                "pacman": ["pacman", "-S", "--noconfirm", "evince"],
                "dnf": ["dnf", "install", "-y", "evince"],
            },
        }

        pm = InstaladorSoftware.detectar_gerenciador_linux()
        if not pm:
            logging.error("Nenhum gerenciador de pacotes Linux suportado foi encontrado.")
            print(f"{Fore.RED}✗ Nenhum gerenciador de pacotes Linux encontrado.{Style.RESET_ALL}")
            return False

        opcoes = mapa_linux.get(nome_do_software)
        if not opcoes:
            logging.warning(f"Software '{nome_do_software}' não possui pacote configurado para Linux.")
            print(f"{Fore.YELLOW}⚠ '{nome_do_software}' não está disponível para instalação automática no Linux.{Style.RESET_ALL}")
            return False

        cmd = opcoes.get(pm) or opcoes.get("flatpak")
        if not cmd:
            logging.warning(f"Sem comando compatível com {pm} para {nome_do_software}.")
            return False

        logging.info(f"[Linux/{pm}] Instalando {nome_do_software}...")
        print(f"{Fore.CYAN}➤ Instalando {nome_do_software} via {pm}...{Style.RESET_ALL}")
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0:
            logging.info(f"{nome_do_software} instalado com sucesso no Linux.")
            print(f"{Fore.GREEN}✓ {nome_do_software} instalado com sucesso!{Style.RESET_ALL}")
            return True
        else:
            logging.error(f"Erro ao instalar {nome_do_software} no Linux: {res.stderr.strip()}")
            print(f"{Fore.RED}✗ Erro ao instalar {nome_do_software}: {res.stderr.strip()}{Style.RESET_ALL}")
            return False

    @staticmethod
    def instalar_software(nome_do_software):
        """Instala o software especificado (Chocolatey no Windows ou gerenciador nativo no Linux)."""
        if not IS_WINDOWS:
            return InstaladorSoftware.instalar_software_linux(nome_do_software)
        if nome_do_software == "Microsoft Edge":
            # Não exibir mensagem de instalação para Microsoft Edge
            config = CONFIGURACAO_DE_SOFTWARE.get(nome_do_software)
            if not config:
                logging.error(f"Configuração para {nome_do_software} não encontrada.")
                return False

            # Verificar se o atalho já existe e recriar se necessário
            criar_atalho(nome_do_software, config['caminho_executavel'], winshell.desktop())
            return True

        if nome_do_software in ["Word", "Excel", "PowerPoint"]:
            # Não exibir mensagem de instalação para Word, Excel e PowerPoint
            return True

        logging.info(f"Instalando {nome_do_software}...")
        config = CONFIGURACAO_DE_SOFTWARE.get(nome_do_software)
        if not config:
            logging.error(f"Configuração para {nome_do_software} não encontrada.")
            return False

        # Verificar se o software já está instalado pelo executável
        if verificar_instalado_por_executavel(config['caminho_executavel']):
            logging.info(f"{nome_do_software} já está instalado.")
            if nome_do_software != "WinRAR" and nome_do_software != "Microsoft Office":
                criar_atalho(nome_do_software, config['caminho_executavel'], winshell.desktop())
            else:
                # Remove atalho do WinRAR ou Microsoft Office se já existir
                atalho = os.path.join(winshell.desktop(), f"{nome_do_software}.lnk")
                if os.path.exists(atalho):
                    os.remove(atalho)
            return True

        # Tentar instalar o software
        try:
            resultado = subprocess.run(config['argumentos_de_instalacao'], capture_output=True, text=True)
            if resultado.returncode == 0:
                logging.info(f"{nome_do_software} instalado com sucesso.")

                # Remover atalho padrão genérico do Microsoft Office
                if nome_do_software == "Microsoft Office":
                    atalho_office = os.path.join(winshell.desktop(), "Microsoft Office.lnk")
                    if os.path.exists(atalho_office):
                        os.remove(atalho_office)
                    # Criar atalhos específicos para Word, Excel e PowerPoint
                    criar_atalho("Word", CONFIGURACAO_DE_SOFTWARE["Word"]['caminho_executavel'], winshell.desktop())
                    criar_atalho("Excel", CONFIGURACAO_DE_SOFTWARE["Excel"]['caminho_executavel'], winshell.desktop())
                    criar_atalho("PowerPoint", CONFIGURACAO_DE_SOFTWARE["PowerPoint"]['caminho_executavel'], winshell.desktop())
                elif nome_do_software == "Google Chrome":
                    # Remover atalho padrão criado pelo instalador do Chrome
                    atalho_padrao_chrome = os.path.join(winshell.desktop(), "Google Chrome.lnk")
                    if os.path.exists(atalho_padrao_chrome):
                        os.remove(atalho_padrao_chrome)
                elif nome_do_software != "WinRAR":
                    # Criar atalho para outros softwares
                    criar_atalho(nome_do_software, config['caminho_executavel'], winshell.desktop())

                return True
            else:
                logging.error(f"Erro ao instalar {nome_do_software}: {resultado.stderr}")
                # Tentar instalar via alternativa
                return InstaladorSoftware.instalar_alternativo(nome_do_software)
        except Exception as e:
            logging.error(f"Erro inesperado ao instalar {nome_do_software}: {e}")
            # Tentar instalar via alternativa
            return InstaladorSoftware.instalar_alternativo(nome_do_software)

    @staticmethod
    def instalar_alternativo(nome_do_software):
        """Tenta instalar o software por fontes alternativas."""
        logging.info(f"Tentando instalar {nome_do_software} de uma fonte alternativa...")

        if nome_do_software == "Google Chrome":
            return InstaladorSoftware.instalar_google_chrome_alternativo()
        elif nome_do_software == "Adobe Acrobat Reader":
            return InstaladorSoftware.instalar_adobe_reader_alternativo()
        elif nome_do_software == "Mozilla Firefox":
            return InstaladorSoftware.instalar_firefox_alternativo()
        elif nome_do_software == "WinRAR":
            return InstaladorSoftware.instalar_winrar_alternativo()
        else:
            logging.error(f"Não há método alternativo de instalação para {nome_do_software}.")
            return False

    @staticmethod
    def instalar_google_chrome_alternativo():
        """Tenta instalar o Google Chrome por fontes alternativas."""
        logging.info("Tentando instalar o Google Chrome de uma fonte alternativa...")

        url_instalador = "https://dl.google.com/chrome/install/GoogleChromeStandaloneEnterprise64.msi"
        caminho_instalador = os.path.join(os.environ.get("TEMP", "C:\\Temp"), "GoogleChromeInstaller.msi")

        try:
            # Baixar o instalador
            logging.info("Baixando o instalador do Google Chrome...")
            response = requests.get(url_instalador, stream=True)
            if response.status_code == 200:
                with open(caminho_instalador, "wb") as file:
                    file.write(response.content)
                logging.info("Instalador do Google Chrome baixado com sucesso.")

                # Executar o instalador
                logging.info("Executando o instalador do Google Chrome...")
                resultado = subprocess.run(["msiexec.exe", "/i", caminho_instalador, "/quiet", "/norestart"], capture_output=True, text=True)
                if resultado.returncode == 0:
                    logging.info("Google Chrome instalado com sucesso pela fonte alternativa.")
                    return True
                else:
                    logging.error(f"Erro ao instalar o Google Chrome pela fonte alternativa: {resultado.stderr}")
                    return False
            else:
                logging.error(f"Erro ao baixar o instalador do Google Chrome. Status HTTP: {response.status_code}")
                return False
        except Exception as e:
            logging.error(f"Erro durante a instalação alternativa do Google Chrome: {e}")
            return False

    @staticmethod
    def instalar_adobe_reader_alternativo():
        """Tenta instalar o Adobe Acrobat Reader por fontes alternativas."""
        logging.info("Tentando instalar o Adobe Acrobat Reader de uma fonte alternativa...")

        url_instalador = "https://ardownload2.adobe.com/pub/adobe/reader/win/AcrobatDC/2300920058/AcroRdrDC2300920058_en_US.exe"
        caminho_instalador = os.path.join(os.environ.get("TEMP", "C:\\Temp"), "AcroRdrDCInstaller.exe")

        try:
            # Baixar o instalador
            logging.info("Baixando o instalador do Adobe Acrobat Reader...")
            response = requests.get(url_instalador, stream=True)
            if response.status_code == 200:
                with open(caminho_instalador, "wb") as file:
                    file.write(response.content)
                logging.info("Instalador do Adobe Acrobat Reader baixado com sucesso.")

                # Executar o instalador
                logging.info("Executando o instalador do Adobe Acrobat Reader...")
                resultado = subprocess.run([caminho_instalador, "/sAll"], capture_output=True, text=True)
                if resultado.returncode == 0:
                    logging.info("Adobe Acrobat Reader instalado com sucesso pela fonte alternativa.")
                    return True
                else:
                    logging.error(f"Erro ao instalar o Adobe Acrobat Reader pela fonte alternativa: {resultado.stderr}")
                    return False
            else:
                logging.error(f"Erro ao baixar o instalador do Adobe Acrobat Reader. Status HTTP: {response.status_code}")
                return False
        except Exception as e:
            logging.error(f"Erro durante a instalação alternativa do Adobe Acrobat Reader: {e}")
            return False

    @staticmethod
    def instalar_firefox_alternativo():
        """Tenta instalar o Mozilla Firefox por fontes alternativas."""
        logging.info("Tentando instalar o Mozilla Firefox de uma fonte alternativa...")

        url_instalador = "https://download.mozilla.org/?product=firefox-latest&os=win64&lang=pt-BR"
        caminho_instalador = os.path.join(os.environ.get("TEMP", "C:\\Temp"), "FirefoxInstaller.exe")

        try:
            # Baixar o instalador
            logging.info("Baixando o instalador do Mozilla Firefox...")
            response = requests.get(url_instalador, stream=True)
            if response.status_code == 200:
                with open(caminho_instalador, "wb") as file:
                    file.write(response.content)
                logging.info("Instalador do Mozilla Firefox baixado com sucesso.")

                # Executar o instalador
                logging.info("Executando o instalador do Mozilla Firefox...")
                resultado = subprocess.run([caminho_instalador, "/S"], capture_output=True, text=True)
                if resultado.returncode == 0:
                    logging.info("Mozilla Firefox instalado com sucesso pela fonte alternativa.")
                    return True
                else:
                    logging.error(f"Erro ao instalar o Mozilla Firefox pela fonte alternativa: {resultado.stderr}")
                    return False
            else:
                logging.error(f"Erro ao baixar o instalador do Mozilla Firefox. Status HTTP: {response.status_code}")
                return False
        except Exception as e:
            logging.error(f"Erro durante a instalação alternativa do Mozilla Firefox: {e}")
            return False

    @staticmethod
    def instalar_winrar_alternativo():
        """Tenta instalar o WinRAR por fontes alternativas."""
        logging.info("Tentando instalar o WinRAR de uma fonte alternativa...")

        url_instalador = "https://www.rarlab.com/rar/winrar-x64-602br.exe"
        caminho_instalador = os.path.join(os.environ.get("TEMP", "C:\\Temp"), "WinRARInstaller.exe")

        try:
            # Baixar o instalador
            logging.info("Baixando o instalador do WinRAR...")
            response = requests.get(url_instalador, stream=True)
            if response.status_code == 200:
                with open(caminho_instalador, "wb") as file:
                    file.write(response.content)
                logging.info("Instalador do WinRAR baixado com sucesso.")

                # Executar o instalador
                logging.info("Executando o instalador do WinRAR...")
                resultado = subprocess.run([caminho_instalador, "/S"], capture_output=True, text=True)
                if resultado.returncode == 0:
                    logging.info("WinRAR instalado com sucesso pela fonte alternativa.")
                    return True
                else:
                    logging.error(f"Erro ao instalar o WinRAR pela fonte alternativa: {resultado.stderr}")
                    return False
            else:
                logging.error(f"Erro ao baixar o instalador do WinRAR. Status HTTP: {response.status_code}")
                return False
        except Exception as e:
            logging.error(f"Erro durante a instalação alternativa do WinRAR: {e}")
            return False

    @staticmethod
    def remover_chocolatey():
        """Remove completamente o Chocolatey e seus arquivos residuais."""

        # Desinstalar o Chocolatey via comando
        executar_comando(['choco', 'uninstall', 'chocolatey', '-y'], "Erro ao desinstalar o Chocolatey")

        # Remover arquivos residuais
        pasta_choco = r"C:\ProgramData\chocolatey"
        if os.path.exists(pasta_choco):
            shutil.rmtree(pasta_choco)

        # Remover o registro do Chocolatey
        chave_registro_choco = r"HKLM\Software\Chocolatey"
        try:
            # Verifica se a chave do registro existe antes de tentar removê-la
            comando_verificar_registro = COMANDO_POWERSHELL + [f"Test-Path '{chave_registro_choco}'"]
            resultado = executar_comando(comando_verificar_registro, "Erro ao verificar o registro do Chocolatey")

            if resultado and resultado.stdout.strip().lower() == 'true':
                # Se o caminho do registro existe, tentar remover
                comando_remover_registro = COMANDO_POWERSHELL + [f"Remove-Item -Path '{chave_registro_choco}' -Recurse -Force"]
                executar_comando(comando_remover_registro, "Erro ao remover o registro do Chocolatey")
        except Exception as e:
            logging.error(f"Erro ao remover o registro do Chocolatey: {e}")

    @staticmethod
    def organizar_atalhos():
        """Organiza os atalhos na área de trabalho na ordem especificada (apenas Windows)."""
        if not IS_WINDOWS or winshell is None:
            return
        ordem_atalhos = [
            "Adobe Acrobat Reader",
            "Google Chrome",
            "Mozilla Firefox",
            "Microsoft Edge",
            "Word",
            "Excel",
            "PowerPoint"
        ]
        caminho_area_trabalho = winshell.desktop()
        for nome in ordem_atalhos:
            caminho_atalho = os.path.join(caminho_area_trabalho, f"{nome}.lnk")
            if os.path.exists(caminho_atalho):
                os.utime(caminho_atalho, None)  # Atualiza o timestamp para manter a ordem
            else:
                # Criar atalho se não existir
                config = CONFIGURACAO_DE_SOFTWARE.get(nome)
                if config:
                    criar_atalho(nome, config['caminho_executavel'], caminho_area_trabalho)

class ConfiguradorWindows:
    """Classe responsável por configuração de aparência e desempenho do Windows usando pyautogui."""

    @staticmethod
    def verificar_versao_do_windows():
        """Verifica e exibe informações sobre a versão do Windows."""
        try:
            import platform
            sistema = platform.system()
            versao = platform.version()
            release = platform.release()
            edicao = platform.win32_edition()

            logging.info(f"Sistema: {sistema} {release}")
            logging.info(f"Versão: {versao}")
            logging.info(f"Edição: {edicao}")

            print(f"{Fore.CYAN}📟 Sistema Operacional:{Style.RESET_ALL}")
            print(f"   • Sistema: {sistema} {release}")
            print(f"   • Versão: {versao}")
            print(f"   • Edição: {edicao}")
            print()

        except Exception as e:
            logging.warning(f"Erro ao verificar versão do Windows: {e}")
            print(f"{Fore.YELLOW}⚠ Não foi possível verificar detalhes do sistema{Style.RESET_ALL}")

    @staticmethod
    def verificar_status_rede():
        """Verifica se a conexão com a internet está funcionando."""
        logging.info("Verificando conexão com a internet...")

        sites_teste = ['http://www.google.com', 'http://www.microsoft.com', 'http://www.github.com']
        conectado = False

        for site in sites_teste:
            try:
                response = requests.get(site, timeout=5)
                if response.status_code == 200:
                    logging.info(f"Conexão com internet verificada através de {site}")
                    conectado = True
                    break
            except requests.ConnectionError:
                logging.warning(f"Não foi possível conectar a {site}")
            except requests.Timeout:
                logging.warning(f"Timeout ao tentar conectar a {site}")
            except Exception as e:
                logging.warning(f"Erro ao verificar conexão com {site}: {e}")

        if not conectado:
            logging.error("Não foi possível estabelecer conexão com a internet. Isso pode afetar as atualizações.")

        return conectado

    @staticmethod
    def verificar_espaco_disco():
        """Verifica se há espaço em disco suficiente para atualizações."""
        logging.info("Verificando espaço em disco disponível...")

        # Recomendado para Windows 11: 64GB total, sugerimos pelo menos 2GB livres para atualizações
        espaco_minimo_gb = 2.0
        espaco_recomendado_gb = 5.0

        try:
            # Verificar espaço no drive C:
            total, usado, livre = shutil.disk_usage("C:\\")
            livre_gb = livre / (1024**3)  # Converter para GB

            logging.info(f"Espaço livre no disco C: {livre_gb:.2f} GB")

            if livre_gb < espaco_minimo_gb:
                logging.warning(f"Espaço em disco crítico: {livre_gb:.2f} GB. Mínimo recomendado: {espaco_minimo_gb} GB")
                # Tentar limpar espaço automaticamente
                if ConfiguradorWindows.limpar_espaco_disco():
                    # Verificar novamente após limpeza
                    _, _, livre_apos = shutil.disk_usage("C:\\")
                    livre_gb_apos = livre_apos / (1024**3)
                    logging.info(f"Espaço livre após limpeza: {livre_gb_apos:.2f} GB")

                    if livre_gb_apos < espaco_minimo_gb:
                        logging.error(f"Espaço em disco ainda é insuficiente após limpeza: {livre_gb_apos:.2f} GB")
                        return False
                else:
                    logging.error("Falha ao liberar espaço em disco.")
                    return False
            elif livre_gb < espaco_recomendado_gb:
                logging.info(f"Espaço em disco abaixo do recomendado ({espaco_recomendado_gb} GB), mas suficiente para prosseguir: {livre_gb:.2f} GB")
                # Prosseguir, mas talvez limitar algumas atualizações

            return True
        except Exception as e:
            logging.error(f"Erro ao verificar espaço em disco: {e}")
            return False

    @staticmethod
    def limpar_espaco_disco():
        """Executa limpeza de disco para liberar espaço."""
        logging.info("Tentando liberar espaço em disco...")

        try:
            # 1. Limpar arquivos temporários do Windows
            logging.info("Limpando arquivos temporários do Windows...")
            temp_paths = [
                os.path.join(os.environ["WINDIR"], "Temp"),
                os.path.join(os.environ["TEMP"]),
                os.path.join(os.environ["TMP"])
            ]

            for temp_path in temp_paths:
                if os.path.exists(temp_path):
                    for item in os.listdir(temp_path):
                        item_path = os.path.join(temp_path, item)
                        try:
                            if os.path.isfile(item_path):
                                os.unlink(item_path)
                            elif os.path.isdir(item_path):
                                shutil.rmtree(item_path, ignore_errors=True)
                        except Exception as e:
                            logging.debug(f"Não foi possível remover {item_path}: {e}")

            # 2. Limpar pasta SoftwareDistribution (cuidadosamente)
            logging.info("Limpando pasta SoftwareDistribution...")

            # Parar serviço Windows Update temporariamente para limpar
            comando_parar = COMANDO_POWERSHELL + ["Stop-Service -Name wuauserv -Force"]
            executar_comando(comando_parar, "Erro ao parar o serviço Windows Update")

            # Limpar conteúdo da pasta Downloads dentro de SoftwareDistribution
            pasta_downloads = r"C:\Windows\SoftwareDistribution\Downloads"
            if os.path.exists(pasta_downloads):
                try:
                    shutil.rmtree(pasta_downloads, ignore_errors=True)
                    os.makedirs(pasta_downloads, exist_ok=True)
                except Exception as e:
                    logging.debug(f"Erro ao limpar pasta SoftwareDistribution/Downloads: {e}")

            # Reiniciar serviço Windows Update
            comando_iniciar = COMANDO_POWERSHELL + ["Start-Service -Name wuauserv"]
            executar_comando(comando_iniciar, "Erro ao iniciar o serviço Windows Update")

            # 3. Executar cleanmgr (Limpeza de Disco do Windows)
            logging.info("Executando Limpeza de Disco do Windows...")

            # Configurar limpeza de disco automatizada
            comando_sageset = ["cleanmgr.exe", "/sagerun:1"]
            subprocess.run(comando_sageset, shell=True)

            # 4. Limpar lixeira
            logging.info("Esvaziando a Lixeira...")
            try:
                winshell.recycle_bin().empty(confirm=False, show_progress=False, sound=False)
                logging.info("Lixeira esvaziada com sucesso.")
            except Exception as e:
                logging.debug(f"Erro ao esvaziar lixeira: {e}")

            return True
        except Exception as e:
            logging.error(f"Erro ao limpar espaço em disco: {e}")
            return False

    @staticmethod
    def verificar_estado_servico_windows_update():
        """Verifica as propriedades do serviço Windows Update para obter detalhes."""
        logging.info("Verificando propriedades do serviço Windows Update...")

        try:
            # Usar uma abordagem mais simples e robusta primeiro
            comando_status_simples = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                "(Get-Service -Name wuauserv).Status.ToString()"]
            resultado_status = subprocess.run(comando_status_simples, capture_output=True, text=True)

            if resultado_status.returncode == 0 and resultado_status.stdout.strip():
                status = resultado_status.stdout.strip()

                # Verificar tipo de inicialização com método robusto, evitando conversões problemáticas
                comando_starttype = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                    "try {" +
                    "  $startType = (Get-ItemProperty -Path 'HKLM:\\SYSTEM\\CurrentControlSet\\Services\\wuauserv').Start;" +
                    "  switch($startType) {" +
                    "    2 {'Automatic'}; 3 {'Manual'}; 4 {'Disabled'}; default {'Unknown'}" +
                    "  }" +
                    "} catch { 'Unknown' }"]
                resultado_starttype = subprocess.run(comando_starttype, capture_output=True, text=True)
                start_type = resultado_starttype.stdout.strip() if resultado_starttype.returncode == 0 else "Unknown"

                logging.info(f"Serviço Windows Update - Status: {status}, Tipo de Inicialização: {start_type}")

                return {
                    'Status': status,
                    'StartType': start_type,
                    'DisplayName': 'Windows Update'
                }
        except Exception as e:
            logging.warning(f"Erro ao obter detalhes do serviço Windows Update: {e}")

        logging.warning("Método padrão falhou, usando abordagem alternativa...")

        try:
            # Método alternativo: consulta SC diretamente (cmd nativo)
            cmd_sc_query = ["sc", "query", "wuauserv"]
            resultado_sc = subprocess.run(cmd_sc_query, capture_output=True, text=True)

            if resultado_sc.returncode == 0:
                saida = resultado_sc.stdout

                # Extrair status
                match_status = re.search(r'STATE\s+:\s+\d+\s+(\w+)', saida)
                status = match_status.group(1) if match_status else "Unknown"

                # Verificar tipo de inicialização via SC
                cmd_sc_qc = ["sc", "qc", "wuauserv"]
                resultado_sc_qc = subprocess.run(cmd_sc_qc, capture_output=True, text=True)

                # Extrair tipo de inicialização
                match_start = re.search(r'START_TYPE\s+:\s+\d+\s+(\w+)', resultado_sc_qc.stdout)
                start_type = match_start.group(1) if match_start else "Unknown"

                logging.info(f"[Método Alternativo] Serviço Windows Update - Status: {status}, Tipo de Inicialização: {start_type}")

                return {
                    'Status': status,
                    'StartType': start_type,
                    'DisplayName': 'Windows Update'
                }
        except Exception as e:
            logging.error(f"Falha no método alternativo para verificar serviço Windows Update: {e}")

        # Método de último recurso - menos informações, mas mais confiável
        try:
            cmd_service_exists = ["sc", "query", "wuauserv"]
            resultado = subprocess.run(cmd_service_exists, capture_output=True, text=True)
            if resultado.returncode == 0:
                return {
                    'Status': 'Unknown',
                    'StartType': 'Unknown',
                    'DisplayName': 'Windows Update'
                }
        except:
            pass

        logging.error("Não foi possível obter informações do serviço Windows Update com nenhum método.")
        return None

    @staticmethod
    def reparar_servico_windows_update():
        """Tenta reparar o serviço Windows Update se estiver em estado de erro."""
        logging.info("Tentando reparar o serviço Windows Update...")

        # Parar todos os serviços relacionados
        servicos_relacionados = ["bits", "cryptsvc", "wuauserv", "msiserver"]
        for servico in servicos_relacionados:
            comando_parar = COMANDO_POWERSHELL + [f"Stop-Service -Name {servico} -Force -ErrorAction SilentlyContinue"]
            executar_comando(comando_parar, f"Erro ao parar o serviço {servico}")

        time.sleep(2)  # Aguardar para garantir que os serviços parem

        # Renomear pastas do Windows Update
        pastas_para_renomear = [
            (r"C:\Windows\SoftwareDistribution", r"C:\Windows\SoftwareDistribution.bak"),
            (r"C:\Windows\System32\catroot2", r"C:\Windows\System32\catroot2.bak")
        ]

        for origem, destino in pastas_para_renomear:
            if os.path.exists(origem):
                try:
                    # Remover destino se existir
                    if os.path.exists(destino):
                        if os.path.isdir(destino):
                            shutil.rmtree(destino, ignore_errors=True)
                        else:
                            os.remove(destino)

                    # Tentar renomear
                    shutil.move(origem, destino)
                    logging.info(f"Pasta {origem} renomeada para {destino}")
                except Exception as e:
                    logging.warning(f"Não foi possível renomear {origem}: {e}")
                    # Tentar com PowerShell
                    comando_renomear = COMANDO_POWERSHELL + [
                        f"if (Test-Path '{destino}') {{ Remove-Item '{destino}' -Recurse -Force }}; " +
                        f"if (Test-Path '{origem}') {{ Rename-Item '{origem}' '{os.path.basename(destino)}' -Force }}"]
                    executar_comando(comando_renomear, f"Erro ao renomear pasta {origem}")

        # Redefinir componentes Winsock e configurações de rede
        comandos_reparo = [
            ["netsh", "winsock", "reset"],
            ["netsh", "int", "ip", "reset", "reset.log"],
            ["netsh", "advfirewall", "reset"]
        ]
        for cmd in comandos_reparo:
            executar_comando(cmd, f"Erro ao executar {cmd[0]} {cmd[1]}")

        # Verificar e corrigir arquivos de sistema
        comandos_sistema = [
            ["sfc", "/scannow"],
            ["DISM", "/Online", "/Cleanup-Image", "/RestoreHealth"]
        ]
        for cmd in comandos_sistema:
            executar_comando(cmd, f"Erro ao executar {cmd[0]} {cmd[1]}")

        # Reiniciar serviços relacionados na ordem correta
        for servico in ["cryptsvc", "bits", "msiserver", "wuauserv"]:
            comando_iniciar = COMANDO_POWERSHELL + [
                f"Set-Service -Name {servico} -StartupType Automatic -ErrorAction SilentlyContinue; " +
                f"Start-Service -Name {servico} -ErrorAction SilentlyContinue"]
            executar_comando(comando_iniciar, f"Erro ao iniciar o serviço {servico}")

        # Verificar resultado
        time.sleep(3)  # Aguardar para estabilizar os serviços
        detalhes = ConfiguradorWindows.verificar_estado_servico_windows_update()

        if detalhes and detalhes.get('Status') in ['Running', 'StartPending']:
            logging.info("Serviço Windows Update reparado e funcionando.")
            return True
        else:
            logging.warning("Reparo do Windows Update pode não ter sido totalmente bem-sucedido.")
            return False

    @staticmethod
    def ativar_servico_windows_update():
        """Tenta ativar e iniciar o serviço Windows Update."""
        logging.info("Verificando o status do serviço Windows Update...")

        # Obter o estado atual do serviço
        detalhes_servico = ConfiguradorWindows.verificar_estado_servico_windows_update()

        # Se não conseguimos obter os detalhes, tentamos reparar o serviço
        if not detalhes_servico:
            logging.warning("Não foi possível obter detalhes do serviço Windows Update. Tentando reparação.")
            return ConfiguradorWindows.reparar_servico_windows_update()

        # Se o serviço estiver em execução, retornamos sucesso
        if detalhes_servico.get('Status') == 'Running':
            logging.info("O serviço Windows Update já está em execução.")
            return True

        # Se o StartType for Disabled, precisamos habilitá-lo primeiro
        if detalhes_servico.get('StartType') == 'Disabled':
            logging.info("O serviço Windows Update está desabilitado. Alterando para Automático...")
            comando_habilitar = COMANDO_POWERSHELL + [
                "Set-ItemProperty -Path 'HKLM:\\SYSTEM\\CurrentControlSet\\Services\\wuauserv' -Name 'Start' -Value 2; " +
                "Set-Service -Name wuauserv -StartupType Automatic"]
            executar_comando(comando_habilitar, "Erro ao alterar o tipo de inicialização do serviço")

        # Verificar e iniciar dependências primeiro
        servicos_dependencias = ["BITS", "cryptSvc", "TrustedInstaller"]
        for servico in servicos_dependencias:
            logging.info(f"Verificando dependência: {servico}")
            comando_iniciar_dep = COMANDO_POWERSHELL + [
                f"if ((Get-Service -Name {servico}).Status -ne 'Running') {{ " +
                f"Set-Service -Name {servico} -StartupType Automatic; " +
                f"Start-Service -Name {servico} -ErrorAction SilentlyContinue }}"]
            executar_comando(comando_iniciar_dep, f"Erro ao verificar/iniciar {servico}")

        # Tentar iniciar o serviço Windows Update
        logging.info("Tentando iniciar o serviço Windows Update...")
        comando_iniciar = COMANDO_POWERSHELL + [
            "Start-Service -Name wuauserv -ErrorAction SilentlyContinue"]
        resultado = executar_comando(comando_iniciar, "Erro ao iniciar o serviço Windows Update")

        # Verificar se o serviço iniciou corretamente
        time.sleep(3)  # Dar tempo para o serviço iniciar
        detalhes_atuais = ConfiguradorWindows.verificar_estado_servico_windows_update()

        if detalhes_atuais and detalhes_atuais.get('Status') in ['Running', 'StartPending']:
            logging.info("Serviço Windows Update inicializado com sucesso.")
            return True
        else:
            logging.warning("O serviço Windows Update não pôde ser inicializado normalmente. Tentando reparo completo...")
            return ConfiguradorWindows.reparar_servico_windows_update()

    @staticmethod
    def verificar_dependencias_windows_update():
        """Verifica e repara as dependências do serviço Windows Update."""
        logging.info("Verificando dependências do serviço Windows Update...")

        # Lista de serviços dos quais o Windows Update depende
        servicos_dependencias = {
            "BITS": "Background Intelligent Transfer Service",
            "cryptSvc": "Cryptographic Services",
            "TrustedInstaller": "Windows Modules Installer",
            "msiserver": "Windows Installer"
        }

        servicos_com_problema = []

        for servico, descricao in servicos_dependencias.items():
            comando_verificar = COMANDO_POWERSHELL + [f"Get-Service -Name {servico} | Select-Object -ExpandProperty Status"]
            resultado = executar_comando(comando_verificar, f"Erro ao verificar o serviço {descricao}")

            if not resultado or "Running" not in resultado.stdout:
                logging.warning(f"O serviço {descricao} ({servico}) não está em execução.")
                servicos_com_problema.append(servico)

                # Tenta iniciar o serviço
                comando_iniciar = COMANDO_POWERSHELL + [f"Set-Service -Name {servico} -StartupType Automatic; Start-Service -Name {servico}"]
                resultado_iniciar = executar_comando(comando_iniciar, f"Erro ao iniciar o serviço {descricao}")

                if resultado_iniciar and resultado_iniciar.returncode == 0:
                    logging.info(f"Serviço {descricao} iniciado com sucesso.")
                else:
                    logging.error(f"Falha ao iniciar o serviço {descricao}.")

        if servicos_com_problema:
            logging.info(f"Foram encontrados e corrigidos problemas nos seguintes serviços: {', '.join(servicos_com_problema)}")
        else:
            logging.info("Todos os serviços dependentes do Windows Update estão funcionando corretamente.")

    @staticmethod
    def instalar_modulo_pswindowsupdate(tentativa=1, max_tentativas=3):
        """Instala o módulo PSWindowsUpdate se não estiver instalado."""
        if tentativa > max_tentativas:
            logging.error(f"Número máximo de tentativas ({max_tentativas}) excedido para instalação do módulo PSWindowsUpdate.")
            return False

        logging.info(f"Tentativa {tentativa} de {max_tentativas}: Verificando se o módulo PSWindowsUpdate está instalado...")

        # A política de execução já foi configurada pela função chamadora

        # Verificar se o módulo já está instalado
        comando_verificar_modulo = COMANDO_POWERSHELL + ["Get-Module -ListAvailable -Name PSWindowsUpdate"]
        resultado = executar_comando(comando_verificar_modulo, "Erro ao verificar o módulo PSWindowsUpdate")

        # Se o módulo já estiver instalado, retorna sucesso
        if resultado and "PSWindowsUpdate" in resultado.stdout:
            logging.info("Módulo PSWindowsUpdate já está instalado.")
            return True

        logging.info("Módulo PSWindowsUpdate não encontrado. Tentando instalar...")

        # Verificar conexão com a internet antes de tentar instalar
        if not ConfiguradorWindows.verificar_status_rede():
            logging.error("Não foi possível verificar a conexão com a internet. A instalação do módulo pode falhar.")

        # Método direto através de download do arquivo zip usando Python
        try:
            logging.info("Iniciando download direto do módulo PSWindowsUpdate usando Python requests...")

            # URL alternativa mais confiável
            url_modulo = "https://github.com/mgajda83/PSWindowsUpdate/archive/refs/heads/main.zip"

            # Caminhos para salvar e extrair
            temp_dir = os.path.join(os.environ['TEMP'], 'PSWindowsUpdate')
            zip_path = os.path.join(temp_dir, "PSWindowsUpdate.zip")
            extract_dir = os.path.join(temp_dir, "extract")

            # Criar diretórios
            os.makedirs(temp_dir, exist_ok=True)
            os.makedirs(extract_dir, exist_ok=True)

            # Baixar arquivo usando requests
            response = requests.get(url_modulo, stream=True)
            if response.status_code == 200:
                with open(zip_path, 'wb') as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        f.write(chunk)

                logging.info(f"Download concluído: {zip_path}")

                # Extrair o arquivo zip usando Python
                import zipfile
                with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                    zip_ref.extractall(extract_dir)

                logging.info(f"Arquivo extraído para: {extract_dir}")

                # Localizar módulos do PowerShell
                ps_module_paths = [
                    os.path.join(os.environ.get('USERPROFILE', ''), 'Documents', 'WindowsPowerShell', 'Modules'),
                    os.path.join(os.environ.get('PROGRAMFILES', ''), 'WindowsPowerShell', 'Modules')
                ]

                # Determinar caminho do módulo extraído
                extracted_module_path = None
                for root, dirs, _ in os.walk(extract_dir):
                    if "PSWindowsUpdate" in dirs:
                        extracted_module_path = os.path.join(root, "PSWindowsUpdate")
                        break

                if not extracted_module_path:
                    logging.error("Não foi possível localizar a pasta PSWindowsUpdate após extração.")
                    if tentativa < max_tentativas:
                        logging.info(f"Tentando método alternativo na tentativa {tentativa + 1}...")
                        time.sleep(2)
                        return ConfiguradorWindows.instalar_modulo_pswindowsupdate(tentativa + 1, max_tentativas)
                    return False

                # Instalar em uma pasta de módulos
                for modules_path in ps_module_paths:
                    try:
                        if not os.path.exists(modules_path):
                            os.makedirs(modules_path, exist_ok=True)

                        destination_path = os.path.join(modules_path, "PSWindowsUpdate")

                        # Remover pasta existente se houver
                        if os.path.exists(destination_path):
                            shutil.rmtree(destination_path, ignore_errors=True)

                        # Copiar módulo para destino
                        shutil.copytree(extracted_module_path, destination_path)

                        logging.info(f"Módulo instalado em: {destination_path}")

                        # Verificar se o módulo foi instalado corretamente
                        verificacao = executar_comando(comando_verificar_modulo, "Erro ao verificar a instalação do módulo PSWindowsUpdate")
                        if verificacao and "PSWindowsUpdate" in verificacao.stdout:
                            logging.info("Módulo PSWindowsUpdate instalado com sucesso via download direto.")
                            return True
                    except Exception as e:
                        logging.warning(f"Erro ao instalar módulo no caminho {modules_path}: {e}")
            else:
                logging.error(f"Falha ao baixar o módulo. Código HTTP: {response.status_code}")
        except Exception as e:
            logging.error(f"Erro durante o download/instalação do módulo: {e}")

        # Se chegou aqui, tenta outra abordagem alternativa
        logging.warning(f"Tentativa {tentativa} falhou. Tentando novamente...")
        time.sleep(2)
        return ConfiguradorWindows.instalar_modulo_pswindowsupdate(tentativa + 1, max_tentativas)

    @staticmethod
    def verificar_e_instalar_atualizacoes_wua():
        """Método alternativo para verificar e instalar atualizações usando Windows Update Agent API."""
        logging.info("Tentando método alternativo: Windows Update Agent API...")

        script_wua = """
        $UpdateSession = New-Object -ComObject Microsoft.Update.Session
        $UpdateSearcher = $UpdateSession.CreateUpdateSearcher()
        try {
            Write-Output "Procurando atualizações disponíveis..."
            $SearchResult = $UpdateSearcher.Search("IsInstalled=0 and Type='Software'")

            $Updates = $SearchResult.Updates
            if ($Updates.Count -eq 0) {
                Write-Output "Nenhuma atualização disponível."
                exit 0
            }

            Write-Output "Encontradas $($Updates.Count) atualizações disponíveis."

            $Downloader = $UpdateSession.CreateUpdateDownloader()
            $Downloader.Updates = $Updates
            Write-Output "Baixando atualizações..."
            $Downloader.Download()

            $Installer = $UpdateSession.CreateUpdateInstaller()
            $Installer.Updates = $Updates
            Write-Output "Instalando atualizações..."
            $InstallResult = $Installer.Install()

            if ($InstallResult.RebootRequired) {
                Write-Output "REBOOT_REQUIRED"
            } else {
                Write-Output "Instalação concluída."
            }

            exit $InstallResult.ResultCode
        } catch {
            Write-Error "Erro ao instalar atualizações: $_"
            exit 1
        }
        """

        # Salvar o script em um arquivo temporário
        temp_script = os.path.join(os.environ['TEMP'], 'update_wua.ps1')
        with open(temp_script, 'w') as f:
            f.write(script_wua)

        # Executar o script
        comando_executar_wua = COMANDO_POWERSHELL + [
            f"& '{temp_script}'"
        ]
        resultado = executar_comando(comando_executar_wua, "Erro ao executar script de atualizações WUA")

        # Verificar resultado
        if resultado:
            if "REBOOT_REQUIRED" in resultado.stdout:
                logging.info("Atualizações instaladas com sucesso. É necessário reiniciar o sistema.")
                return True, True  # (sucesso, reboot_required)
            elif resultado.returncode == 0:
                logging.info("Atualizações verificadas e instaladas com sucesso via WUA.")
                return True, False  # (sucesso, reboot_required)

        logging.error(f"Falha ao instalar atualizações via WUA: {resultado.stderr if resultado else 'Sem resultado'}")
        return False, False

    @staticmethod
    def verificar_e_instalar_atualizacoes_dism():
        """Método alternativo para verificar e instalar atualizações usando DISM."""
        logging.info("Tentando método alternativo: DISM...")

        try:
            # Verificar atualizações disponíveis
            comando_verificar = ["dism", "/Online", "/Get-PackageInfo"]
            resultado_verificar = executar_comando(comando_verificar, "Erro ao verificar pacotes via DISM")

            if not resultado_verificar or resultado_verificar.returncode != 0:
                logging.error(f"Falha ao verificar pacotes via DISM: {resultado_verificar.stderr if resultado_verificar else 'Sem resultado'}")
                return False

            # Instalar todas as atualizações disponíveis
            comando_instalar = ["dism", "/Online", "/Cleanup-Image", "/RestoreHealth"]
            resultado_instalar = executar_comando(comando_instalar, "Erro ao executar DISM RestoreHealth")

            if resultado_instalar and resultado_instalar.returncode == 0:
                logging.info("DISM RestoreHealth executado com sucesso.")

                # Verificar se é necessário reiniciar o sistema
                if "reboot" in resultado_instalar.stdout.lower():
                    logging.info("É necessário reiniciar o sistema após as atualizações.")
                    return True, True  # (sucesso, reboot_required)
                return True, False  # (sucesso, reboot_required)
        except Exception as e:
            logging.error(f"Erro durante o processo DISM: {e}")

        return False, False

    @staticmethod
    def verificar_e_instalar_atualizacoes_windows_nativo():
        """Método alternativo para verificar e instalar atualizações usando comandos nativos do Windows."""
        logging.info("Tentando método alternativo: Ferramentas Nativas do Windows...")

        try:
            # 1. Tentar usar Windows Update Standalone Installer (wusa.exe)
            logging.info("Verificando atualizações disponíveis...")

            # Primeiro, executar Windows Update Troubleshooter
            logging.info("Executando diagnóstico de problemas do Windows Update...")
            try:
                subprocess.run(["msdt.exe", "/id", "WindowsUpdateDiagnostic"],
                               check=False, timeout=120, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                pass  # Ignorar erros aqui, apenas uma tentativa

            # 2. Tentar com WUAUCLT (comando nativo do Windows)
            logging.info("Tentando forçar verificação de atualizações com WUAUCLT...")
            try:
                subprocess.run(["wuauclt.exe", "/detectnow"], check=False, timeout=30)
                logging.info("Verificação de atualizações iniciada com WUAUCLT.")

                # Dar tempo para o scan completar
                time.sleep(15)

                # Iniciar update
                subprocess.run(["wuauclt.exe", "/updatenow"], check=False, timeout=60)
                logging.info("Atualização iniciada com WUAUCLT.")

                # Dar tempo para processar
                time.sleep(30)

                # Tentar PowerShell como alternativa
                cmd_ps = ["powershell.exe", "-Command", "(New-Object -ComObject Microsoft.Update.AutoUpdate).DetectNow()"]
                subprocess.run(cmd_ps, check=False, timeout=30)
                logging.info("Comando PowerShell complementar executado.")

                return True, True  # (sucesso, possível reboot necessário)

            except subprocess.TimeoutExpired:
                logging.warning("Timeout ao executar WUAUCLT. Processo pode continuar em segundo plano.")
                return True, True
            except Exception as e:
                logging.error(f"Erro ao executar WUAUCLT: {e}")

            # 3. Se o USOClient falhar, tente o WUAUCLT (legado, mas ainda funciona)
            try:
                logging.info("Tentando método legado WUAUCLT...")

                # Detectar atualizações
                subprocess.run(["wuauclt.exe", "/detectnow"], check=False, timeout=30)
                time.sleep(5)

                # Reportar para servidor
                subprocess.run(["wuauclt.exe", "/reportnow"], check=False, timeout=30)

                # Registrar resultado
                logging.info("Comando WUAUCLT executado. Atualizações podem ser aplicadas após reinicialização.")
                return True, True  # (sucesso, possível reboot necessário)

            except Exception as e:
                logging.error(f"Erro ao executar wuauclt: {e}")

            return False, False
        except Exception as e:
            logging.error(f"Erro ao tentar usar ferramentas nativas de atualização: {e}")
            return False, False

    @staticmethod
    def verificar_e_instalar_atualizacoes():
        """Verifica e instala atualizações do Windows, com múltiplas abordagens redundantes."""
        logging.info("Iniciando processo de verificação e instalação de atualizações do Windows...")

        # Garantir que a política de execução esteja configurada
        configurar_politica_execucao()

        # Verificar espaço em disco antes de prosseguir
        if not ConfiguradorWindows.verificar_espaco_disco():
            logging.warning("Espaço em disco insuficiente para atualizações mesmo após tentativa de limpeza.")
            if not ConfiguradorWindows.mostrar_dialogo_espaco_insuficiente():
                logging.info("Processo de atualização cancelado pelo usuário devido a espaço insuficiente.")
                return False
            # Se o usuário quiser continuar mesmo assim, seguimos com o processo

        # Verificar conexão com a internet
        if not ConfiguradorWindows.verificar_status_rede():
            logging.warning("Não foi possível confirmar a conexão com a internet. As atualizações podem falhar.")

        # Ativar o serviço Windows Update
        if not ConfiguradorWindows.ativar_servico_windows_update():
            logging.error("Não foi possível ativar o serviço Windows Update após múltiplas tentativas.")
            # Mesmo assim, tentamos prosseguir com métodos alternativos

        # Abordagem 1: Usando PSWindowsUpdate (método preferido)
        logging.info("Tentando usar o módulo PSWindowsUpdate para atualizações...")

        if ConfiguradorWindows.instalar_modulo_pswindowsupdate():
            # Importar o módulo PSWindowsUpdate explicitamente
            comando_importar = COMANDO_POWERSHELL + ["Import-Module PSWindowsUpdate -Force"]
            resultado_importacao = executar_comando(comando_importar, "Erro ao importar o módulo PSWindowsUpdate")

            if resultado_importacao and resultado_importacao.returncode == 0:
                # Verificar e baixar atualizações com timeout maior
                comando_verificar = COMANDO_POWERSHELL + [
                    "$ProgressPreference = 'SilentlyContinue'; " +

                    "$updateScript = { Get-WindowsUpdate -AcceptAll -IgnoreReboot -Download -Silent -ErrorAction SilentlyContinue | Out-String }; " +
                    "$job = Start-Job -ScriptBlock $updateScript; " +
                    "Wait-Job -Job $job -Timeout 600; " +  # Timeout de 10 minutos
                    "if ($job.State -eq 'Running') { Stop-Job $job; Write-Output 'Timeout ao baixar atualizações' } else { Receive-Job $job }"
                ]
                resultado_verificar = executar_comando(comando_verificar, "Erro ao verificar atualizações via PSWindowsUpdate")

                if resultado_verificar and resultado_verificar.returncode == 0:
                    # Instalar atualizações baixadas com timeout maior
                    comando_instalar = COMANDO_POWERSHELL + [
                        "$ProgressPreference = 'SilentlyContinue'; " +
                        "$installScript = { Install-WindowsUpdate -AcceptAll -IgnoreReboot -Install -Silent -ErrorAction SilentlyContinue | Out-String }; " +
                        "$job = Start-Job -ScriptBlock $installScript; " +
                        "Wait-Job -Job $job -Timeout 1200; " +  # Timeout de 20 minutos
                        "if ($job.State -eq 'Running') { Stop-Job $job; Write-Output 'Timeout ao instalar atualizações' } else { Receive-Job $job }"
                    ]
                    resultado_instalar = executar_comando(comando_instalar, "Erro ao instalar atualizações via PSWindowsUpdate")

                    if resultado_instalar and resultado_instalar.returncode == 0:
                        logging.info("Atualizações instaladas com sucesso via PSWindowsUpdate.")
                        return True
                    else:
                        logging.error(f"Falha ao instalar atualizações via PSWindowsUpdate: {resultado_instalar.stderr if resultado_instalar else 'Sem resultado'}")
                        # Tentar método alternativo
                        return ConfiguradorWindows.verificar_e_instalar_atualizacoes_windows_nativo()
                else:
                    logging.error("Falha ao verificar e baixar atualizações via PSWindowsUpdate")
                    return ConfiguradorWindows.verificar_e_instalar_atualizacoes_windows_nativo()
            else:
                logging.error("Falha ao importar módulo PSWindowsUpdate")
                return ConfiguradorWindows.verificar_e_instalar_atualizacoes_windows_nativo()
        else:
            logging.error("Falha ao instalar módulo PSWindowsUpdate")
            return ConfiguradorWindows.verificar_e_instalar_atualizacoes_windows_nativo()

    @staticmethod
    def mostrar_dialogo_espaco_insuficiente():
        """Mostra um diálogo para o usuário sobre espaço em disco insuficiente."""
        try:
            # Usando PowerShell para mostrar diálogo gráfico
            comando_dialogo = COMANDO_POWERSHELL + [
                "$resultado = [System.Windows.Forms.MessageBox]::Show(" +
                "'Espaço em disco insuficiente detectado! Recomendamos pelo menos 1GB livre para atualizações do Windows. " +
                "Deseja continuar mesmo assim?', " +
                "'Aviso de Espaço em Disco', [System.Windows.Forms.MessageBoxButtons]::YesNo, [System.Windows.Forms.MessageBoxIcon]::Warning); " +
                "if ($resultado -eq 'Yes') { exit 0 } else { exit 1 }"
            ]
            resultado = executar_comando(comando_dialogo, "Erro ao mostrar diálogo")
            return resultado and resultado.returncode == 0
        except Exception as e:
            # Fallback para console se o diálogo gráfico falhar
            logging.error(f"Erro ao mostrar diálogo: {e}")
            print(f"{Fore.YELLOW}⚠ AVISO: Espaço em disco insuficiente detectado!{Style.RESET_ALL}")
            print(f"{Fore.YELLOW}⚠ Recomendamos pelo menos 1GB livre para atualizações do Windows.{Style.RESET_ALL}")
            resposta = input(f"{Fore.LIGHTBLUE_EX}Deseja continuar mesmo assim? (S/N): {Style.RESET_ALL}")
            return resposta.lower().startswith('s')

    @staticmethod
    def desativar_servicos_do_windows():
        """Desativa serviços como SysMain e Windows Update."""
        servicos = {
            "SysMain": "Serviço SysMain (Superfetch)",
            "wuauserv": "Serviço Windows Update"
        }

        for nome_servico, descricao_servico in servicos.items():
            logging.info(f"Desativando {descricao_servico}...")
            print(f"{Fore.LIGHTBLUE_EX}  • Desativando {descricao_servico}...{Style.RESET_ALL}", end="", flush=True)

            comando_parar = COMANDO_POWERSHELL + [f"Stop-Service -Name {nome_servico} -Force; Set-Service -Name {nome_servico} -StartupType Disabled"]
            resultado = executar_e_logar(comando_parar, f"Erro ao desativar o {descricao_servico}")

            if resultado and resultado.returncode == 0:
                print(f"\r{Fore.LIGHTBLUE_EX}  • Desativando {descricao_servico}...{Style.RESET_ALL} {Fore.GREEN}✓ Desativado com sucesso{Style.RESET_ALL}")
                logging.info(f"{descricao_servico} foi desativado com sucesso.")
            else:
                print(f"\r{Fore.LIGHTBLUE_EX}  • Desativando {descricao_servico}...{Style.RESET_ALL} {Fore.RED}✗ Falha na desativação{Style.RESET_ALL}")
                logging.error(f"Falha ao desativar {descricao_servico}")

            time.sleep(0.3)  # Pequena pausa para melhor visualização

    @staticmethod
    def verificar_resolucao_tela():
        """Verifica a resolução da tela para ajustes dinâmicos."""
        try:
            largura_tela, altura_tela = pyautogui.size()
            logging.info(f"Resolução da tela detectada: {largura_tela}x{altura_tela}")
            return largura_tela, altura_tela
        except Exception as e:
            logging.warning(f"Não foi possível detectar resolução da tela: {e}")
            return 1920, 1080  # Resolução padrão como fallback

    @staticmethod
    def reinicializar_pyautogui():
        """Reinicializa o pyautogui em caso de problemas."""
        try:
            logging.info("Reinicializando pyautogui...")
            import importlib
            importlib.reload(pyautogui)

            # Reconfigurar
            pyautogui.FAILSAFE = True
            pyautogui.PAUSE = 0.05
            pyautogui.MINIMUM_DURATION = 0.05
            pyautogui.MINIMUM_SLEEP = 0.02

            # Testar movimento
            pos = pyautogui.position()
            pyautogui.moveTo(pos.x + 1, pos.y + 1, duration=0.1)
            pyautogui.moveTo(pos.x, pos.y, duration=0.1)

            logging.info("PyAutoGUI reinicializado com sucesso")
            return True
        except Exception as e:
            logging.error(f"Falha ao reinicializar pyautogui: {e}")
            return False

    @staticmethod
    def calcular_escala_dpi():
        """Calcula a escala DPI para ajustar posições em telas de alta resolução."""
        try:
            import tkinter as tk
            root = tk.Tk()
            root.withdraw()  # Esconder a janela

            # Obter DPI da tela
            dpi = root.winfo_fpixels('1i')
            root.destroy()

            # DPI padrão é 96, calcular escala
            escala = dpi / 96.0
            logging.info(f"DPI detectado: {dpi}, Escala: {escala}")
            return escala
        except Exception as e:
            logging.warning(f"Erro ao calcular escala DPI: {e}")
            return 1.0  # Escala padrão

    @staticmethod
    def abrir_opcoes_de_desempenho():
        """Abre a janela 'Opções de Desempenho' e aguarda sua abertura."""
        try:
            logging.info("Abrindo janela de Opções de Desempenho...")
            print(f"{Fore.LIGHTBLUE_EX}> Abrindo configurações de desempenho do Windows...{Style.RESET_ALL}")

            # Verificar resolução da tela
            largura_tela, altura_tela = ConfiguradorWindows.verificar_resolucao_tela()

            # Configurar pyautogui de forma mais robusta
            pyautogui.FAILSAFE = True
            pyautogui.PAUSE = 0.05  # Reduzir pausa para movimento mais fluido
            pyautogui.MINIMUM_DURATION = 0.1
            pyautogui.MINIMUM_SLEEP = 0.05

            # Salvar posição original do mouse
            pos_original = pyautogui.position()
            logging.info(f"Posição original do mouse: {pos_original}")

            # Iniciar o aplicativo
            logging.info("Executando SystemPropertiesPerformance.exe...")
            app = Application().start('SystemPropertiesPerformance.exe')

            # Aguardar mais tempo para o carregamento
            timeout_inicial = 5 if largura_tela > 1920 else 3
            time.sleep(timeout_inicial)

            # Verificar se a janela abriu testando movimento do mouse
            try:
                pyautogui.moveTo(pos_original.x + 10, pos_original.y + 10, duration=0.1)
                pyautogui.moveTo(pos_original.x, pos_original.y, duration=0.1)
                logging.info("Mouse funcionando corretamente")
            except Exception as e:
                logging.warning(f"Problema com movimento do mouse: {e}")

            return app
        except Exception as e:
            logging.error(f"Erro ao abrir a janela de Opções de Desempenho: {e}")
            print(f"{Fore.RED}✗ Erro ao abrir as configurações: {e}{Style.RESET_ALL}")
            return None

    @staticmethod
    def configurar_melhor_desempenho(app):
        """Segue o passo a passo exato: 1-Melhor desempenho, 2-Fontes arredondadas, 3-Sombras ícones, 4-Aplicar, 5-OK"""
        # Salvar posição original do mouse
        pos_original = pyautogui.position()
        pos_original_x, pos_original_y = pos_original.x, pos_original.y
        logging.info(f"Posição original do mouse salva: ({pos_original_x}, {pos_original_y})")

        try:
            # Conectar à janela principal com várias tentativas
            dlg = None
            tentativas_conexao = 0
            max_tentativas = 5

            while tentativas_conexao < max_tentativas and dlg is None:
                try:
                    # Tentar diferentes títulos de janela
                    titulos_possiveis = [
                        "Opções de Desempenho",
                        "Performance Options",
                        "Propriedades do Sistema",
                        "System Properties"
                    ]

                    for titulo in titulos_possiveis:
                        try:
                            dlg_temp = app.window(title=titulo)
                            dlg_temp.wait("visible", timeout=15)  # Aumentar timeout
                            dlg = dlg_temp
                            logging.info(f"Janela encontrada com título: '{titulo}'")
                            break
                        except Exception:
                            continue

                    if dlg is None:
                        # Tentar conectar a qualquer janela da aplicação
                        janelas = app.windows()
                        if janelas:
                            dlg = janelas[0]
                            logging.info("Conectado à primeira janela disponível")
                        else:
                            raise Exception("Nenhuma janela encontrada")

                except Exception as e:
                    tentativas_conexao += 1
                    logging.warning(f"Tentativa {tentativas_conexao} falhou: {e}")
                    if tentativas_conexao < max_tentativas:
                        time.sleep(2)
                        continue
                    else:
                        raise Exception(f"Falha ao conectar à janela após {max_tentativas} tentativas")

            if dlg is None:
                raise Exception("Não foi possível conectar à janela")

            logging.info("Janela 'Opções de Desempenho' conectada com sucesso.")

            # Obter informações da janela para posicionamento dinâmico
            rect = dlg.rectangle()
            janela_x = rect.left
            janela_y = rect.top
            janela_largura = rect.width()
            janela_altura = rect.height()

            logging.info(f"Janela detectada - Posição: ({janela_x}, {janela_y}), Tamanho: {janela_largura}x{janela_altura}")

            # Aguardar carregamento e testar movimento do mouse
            time.sleep(1.0)
            try:
                pos_teste = pyautogui.position()
                pyautogui.moveTo(pos_teste.x + 5, pos_teste.y + 5, duration=0.1)
                pyautogui.moveTo(pos_teste.x, pos_teste.y, duration=0.1)
                logging.info("Teste de movimento do mouse bem-sucedido")
            except Exception as e:
                logging.warning(f"Problema no teste de movimento: {e}")
                # Reconfigurar pyautogui se houver problema
                pyautogui.PAUSE = 0.05
                pyautogui.MINIMUM_DURATION = 0.05

            # PASSO 1: Clicar em "Ajustar para obter melhor desempenho"
            logging.info("PASSO 1: Clicando em 'Ajustar para obter melhor desempenho'...")

            try:
                # Procurar pelo radio button "melhor desempenho" usando pywinauto
                radio_desempenho = dlg.child_window(title="Ajustar para obter um &melhor desempenho", class_name="Button")
                if radio_desempenho.exists():
                    radio_rect = radio_desempenho.rectangle()
                    desempenho_x = radio_rect.left + 15
                    desempenho_y = radio_rect.top + (radio_rect.height() // 2)
                else:
                    # Buscar por texto alternativo
                    for ctrl in dlg.descendants():
                        if hasattr(ctrl, 'window_text') and "melhor desempenho" in ctrl.window_text().lower():
                            radio_rect = ctrl.rectangle()
                            desempenho_x = radio_rect.left + 15
                            desempenho_y = radio_rect.top + (radio_rect.height() // 2)
                            break
                    else:
                        # Posição estimada (geralmente é a terceira opção)
                        desempenho_x = janela_x + 35
                        desempenho_y = janela_y + 125  # Abaixo das outras duas opções

                try:
                    pyautogui.moveTo(desempenho_x, desempenho_y, duration=0.3)
                    time.sleep(0.2)
                    pyautogui.click()
                    logging.info(f"✓ Clicou em 'Melhor desempenho' na posição ({desempenho_x}, {desempenho_y})")
                except Exception as mouse_error:
                    logging.warning(f"Erro no movimento do mouse: {mouse_error}. Tentando reinicializar...")
                    if ConfiguradorWindows.reinicializar_pyautogui():
                        pyautogui.moveTo(desempenho_x, desempenho_y, duration=0.5)
                        pyautogui.click()
                        logging.info("✓ Clique realizado após reinicialização")
                    else:
                        raise mouse_error

                time.sleep(1)  # Aguardar interface atualizar

            except Exception as e:
                logging.warning(f"Erro ao clicar em 'melhor desempenho': {e}")
                # Fallback com posição estimada e tentativa de recuperação
                try:
                    desempenho_x = janela_x + 35
                    desempenho_y = janela_y + 125

                    # Tentar reinicializar pyautogui se houver problema
                    ConfiguradorWindows.reinicializar_pyautogui()

                    pyautogui.moveTo(desempenho_x, desempenho_y, duration=0.5)
                    pyautogui.click()
                    logging.info(f"✓ Fallback: Clicou em posição estimada ({desempenho_x}, {desempenho_y})")
                except Exception as fallback_error:
                    logging.error(f"Falha total no PASSO 1: {fallback_error}")

                time.sleep(1)

            # PASSO 2: Marcar as duas últimas opções usando abordagem visual direta
            logging.info("PASSO 2: Marcando as duas últimas opções usando coordenadas da lista...")

            try:
                # Primeiro, vamos garantir que temos a janela e aguardar estabilizar
                time.sleep(3)

                # Obter dimensões da janela principal
                dlg_rect = dlg.rectangle()
                logging.info(f"Dimensões da janela: {dlg_rect}")

                # Localizar a área da lista de opções (geralmente ocupa a maior parte da janela)
                lista_x = dlg_rect.left + 20  # Margem esquerda
                lista_y = dlg_rect.top + 100  # Abaixo dos radio buttons
                lista_largura = dlg_rect.width() - 40  # Largura com margens
                lista_altura = dlg_rect.height() - 200  # Altura disponível para lista

                logging.info(f"Área estimada da lista: x={lista_x}, y={lista_y}, largura={lista_largura}, altura={lista_altura}")

                # ABORDAGEM POR TECLADO: Marcar opções 10, 16 e 17
                logging.info("MARCANDO OPÇÕES 10, 16 e 17 POR NAVEGAÇÃO DE TECLADO...")

                # Primeiro garantir que o foco está na janela
                try:
                    dlg.set_focus()
                    time.sleep(0.5)
                    logging.info("✅ Foco definido na janela de Performance Options")
                except Exception as e:
                    logging.warning(f"Erro ao definir foco: {e}")

                # Encontrar o TreeView para definir foco inicial
                tree_view = None
                try:
                    tree_view = dlg.child_window(class_name="SysTreeView32")
                    if tree_view.exists():
                        tree_view.set_focus()
                        time.sleep(0.3)
                        logging.info("✅ Foco definido no TreeView")
                    else:
                        logging.warning("⚠️ TreeView não encontrado")
                except Exception as e:
                    logging.warning(f"Erro ao focar TreeView: {e}")

                # Ir para a primeira opção apenas uma vez
                pyautogui.press('home')
                time.sleep(0.3)
                logging.info("🔝 Navegou para a primeira opção (Home)")

                # Marcar as opções em sequência otimizada (10, 16, 17)
                opcoes_marcadas = 0
                posicao_atual = 1  # Começamos na posição 1 (após Home)

                try:
                    # 1. Navegar para a opção 10
                    logging.info("📍 Navegando para a opção 10...")
                    for i in range(9):  # 9 setas para baixo (de 1 para 10)
                        pyautogui.press('down')
                        time.sleep(0.08)

                    posicao_atual = 10
                    logging.info("✅ Chegou na opção 10")

                    # Marcar opção 10
                    pyautogui.press('space')
                    time.sleep(0.3)
                    opcoes_marcadas += 1
                    logging.info("✅ Opção 10 marcada! (1/3)")

                    # 2. Navegar da opção 10 para a opção 16
                    logging.info("📍 Navegando da opção 10 para 16 (+6 posições)...")
                    for i in range(6):  # 6 setas para baixo (de 10 para 16)
                        pyautogui.press('down')
                        time.sleep(0.08)

                    posicao_atual = 16
                    logging.info("✅ Chegou na opção 16")

                    # Marcar opção 16
                    pyautogui.press('space')
                    time.sleep(0.3)
                    opcoes_marcadas += 1
                    logging.info("✅ Opção 16 marcada! (2/3)")

                    # 3. Navegar da opção 16 para a opção 17
                    logging.info("📍 Navegando da opção 16 para 17 (+1 posição)...")
                    pyautogui.press('down')
                    time.sleep(0.08)

                    posicao_atual = 17
                    logging.info("✅ Chegou na opção 17")

                    # Marcar opção 17
                    pyautogui.press('space')
                    time.sleep(0.3)
                    opcoes_marcadas += 1
                    logging.info("✅ Opção 17 marcada! (3/3)")

                except Exception as e:
                    logging.error(f"❌ Erro durante a navegação otimizada: {e}")

                logging.info(f"🎯 Marcação otimizada concluída: {opcoes_marcadas}/3 opções marcadas")

                # PASSO 3: Aplicar as configurações
                logging.info("PASSO 3: Aplicando configurações...")

                try:
                    # Navegar corretamente: Lista → OK(1) → Cancelar(2) → Aplicar(3)
                    logging.info("Navegando para APLICAR (3º botão)...")

                    # TAB 1: Lista → OK
                    pyautogui.press('tab')
                    time.sleep(0.3)
                    logging.info("TAB 1: Agora em OK")

                    # TAB 2: OK → Cancelar
                    pyautogui.press('tab')
                    time.sleep(0.3)
                    logging.info("TAB 2: Agora em Cancelar")

                    # TAB 3: Cancelar → Aplicar
                    pyautogui.press('tab')
                    time.sleep(0.3)
                    logging.info("TAB 3: Agora em APLICAR")

                    # Pressionar ENTER para aplicar
                    pyautogui.press('enter')
                    logging.info("✅ Aplicou configurações via teclado (APLICAR)")

                    time.sleep(2)  # Aguardar aplicar as mudanças

                except Exception as e:
                    logging.error(f"Erro ao aplicar via teclado: {e}")

                    # Fallback: usar coordenadas melhoradas
                    try:
                        dlg_rect = dlg.rectangle()
                        # Coordenadas mais precisas baseadas no layout típico
                        aplicar_x = dlg_rect.right - 95   # Ajustado
                        aplicar_y = dlg_rect.bottom - 35  # Ajustado

                        logging.info(f"Fallback: movendo para Aplicar em ({aplicar_x}, {aplicar_y})")
                        pyautogui.moveTo(aplicar_x, aplicar_y, duration=0.5)
                        time.sleep(0.3)
                        pyautogui.click()
                        logging.info("✅ Aplicou via coordenadas melhoradas")
                        time.sleep(2)
                    except Exception as e2:
                        logging.error(f"Erro no fallback: {e2}")

                # PASSO 4: Clicar em OK para fechar a janela
                logging.info("PASSO 4: Fechando a janela com OK...")

                try:
                    # Abordagem mais segura: navegar em círculo até voltar ao OK
                    logging.info("Navegando para botão OK usando TAB circular...")

                    # Estamos em Aplicar(3), vamos dar TAB até voltar ao OK(1)
                    # Aplicar → (volta para o início) → OK
                    pyautogui.press('tab')
                    time.sleep(0.5)
                    logging.info("TAB: Aplicar → OK (navegação circular)")

                    # Agora deve estar em OK, pressionar ENTER
                    pyautogui.press('enter')
                    logging.info("✅ Clicou em OK via navegação circular")

                    time.sleep(1)
                    logging.info("🎉 Configuração de Performance concluída com sucesso!")

                except Exception as e:
                    logging.error(f"Erro ao fechar via teclado: {e}")

                    # Fallback: usar coordenadas melhoradas para OK
                    try:
                        dlg_rect = dlg.rectangle()
                        # OK geralmente fica à direita do botão Aplicar
                        ok_x = dlg_rect.right - 50    # Mais à direita
                        ok_y = dlg_rect.bottom - 35   # Mesma altura dos botões

                        logging.info(f"Fallback: movendo para OK em ({ok_x}, {ok_y})")
                        pyautogui.moveTo(ok_x, ok_y, duration=0.5)
                        time.sleep(0.3)
                        pyautogui.click()
                        logging.info("✅ Clicou em OK via coordenadas melhoradas")
                        time.sleep(1)
                        logging.info("🎉 Configuração concluída!")
                    except Exception as e2:
                        logging.error(f"Erro no fallback do OK: {e2}")

                return True  # Indicar sucesso

            except Exception as e:
                logging.error(f"Erro geral na configuração de Performance: {e}")
                return False

                # Se não encontrou checkboxes específicas, tentar método por posição
                if len(checkboxes_encontradas) < 2:
                    logging.info("Método alternativo: busca por posição das duas últimas opções")

                    # Usar coordenadas baseadas na posição na lista
                    if tree_view and tree_view.exists():
                        tree_rect = tree_view.rectangle()

                        # Calcular posições corretas das duas últimas opções
                        linha_altura = 18    # Altura de cada linha da lista
                        margem_x = 25       # Posição horizontal da checkbox
                        margem_bottom = 5   # Margem do fundo da lista

                        # CORRIGIDO: A última opção (sombras) fica no fundo
                        # A penúltima opção (fontes) fica uma linha ACIMA
                        ultima_y = tree_rect.bottom - linha_altura - margem_bottom  # Última = mais baixo
                        penultima_y = ultima_y - linha_altura  # Penúltima = mais alto (acima da última)
                        checkbox_x = tree_rect.left + margem_x

                        logging.info(f"TreeView dimensões: left={tree_rect.left}, bottom={tree_rect.bottom}")
                        logging.info(f"Posições corretas calculadas:")
                        logging.info(f"  1. FONTES (mais acima): ({checkbox_x}, {penultima_y})")
                        logging.info(f"  2. SOMBRAS (mais abaixo): ({checkbox_x}, {ultima_y})")

                        # ORDEM CORRETA: Primeiro a de cima (fontes), depois a de baixo (sombras)
                        checkboxes_posicao = [
                            (checkbox_x, penultima_y, "1ª: Usar fontes de tela com cantos arredondados"),
                            (checkbox_x, ultima_y, "2ª: Usar sombras subjacentes para rótulos de ícones")
                        ]
                        logging.info("✅ Usando posições estimadas das duas últimas opções")
                    else:
                        # Fallback baseado na janela inteira
                        checkboxes_posicao = []
                        logging.warning("⚠️ Não foi possível determinar posições das checkboxes")                # Processar checkboxes encontradas ou usar posições estimadas
                opcoes_marcadas = 0

                if len(checkboxes_encontradas) >= 2:
                    # Usar as checkboxes detectadas - pegar as 2 últimas
                    checkboxes_para_usar = checkboxes_encontradas[-2:]
                    logging.info(f"✅ Usando {len(checkboxes_para_usar)} checkboxes detectadas")

                    for i, (ctrl, texto, rect, classe) in enumerate(checkboxes_para_usar):
                        try:
                            logging.info(f"Marcando checkbox {i+1}/2: '{texto}' [{classe}]")

                            # Calcular posição da checkbox (à esquerda do texto)
                            checkbox_x = rect.left - 15 if rect.left > 15 else rect.left + 5
                            checkbox_y = rect.top + (rect.height() // 2)

                            logging.info(f"Movendo suavemente para ({checkbox_x}, {checkbox_y})")

                            # Movimento suave do mouse
                            pyautogui.moveTo(checkbox_x, checkbox_y, duration=0.5)
                            time.sleep(0.3)

                            # Clique preciso
                            pyautogui.click()
                            time.sleep(0.8)

                            opcoes_marcadas += 1
                            logging.info(f"✅ Checkbox {i+1}/2 marcada com sucesso!")

                        except Exception as e:
                            logging.error(f"Erro ao marcar checkbox {i+1}: {e}")

                # MÉTODO PRINCIPAL: Usar navegação por teclado
                logging.info("🎯 NOVO MÉTODO: Navegação por teclado para marcar as duas últimas opções")

                try:
                    # Garantir que a janela está em foco
                    dlg.set_focus()
                    time.sleep(0.5)

                    # Clicar na área da lista para garantir foco
                    if tree_view and tree_view.exists():
                        tree_view.click_input()
                        time.sleep(0.5)
                        logging.info("✅ Foco definido na lista de opções")

                    # Navegar até o final da lista usando Ctrl+End
                    logging.info("📍 Navegando para o final da lista...")
                    pyautogui.hotkey('ctrl', 'end')
                    time.sleep(0.8)

                    # Navegar para a penúltima opção (seta para cima 1 vez)
                    logging.info("⬆️ Navegando para a penúltima opção...")
                    pyautogui.press('up')
                    time.sleep(0.5)

                    # Marcar a penúltima opção (Usar fontes...)
                    logging.info("✅ Marcando 1ª opção: Usar fontes de tela com cantos arredondados")
                    pyautogui.press('space')
                    time.sleep(0.8)
                    opcoes_marcadas += 1

                    # Navegar para a última opção (seta para baixo 1 vez)
                    logging.info("⬇️ Navegando para a última opção...")
                    pyautogui.press('down')
                    time.sleep(0.5)

                    # Marcar a última opção (Usar sombras...)
                    logging.info("✅ Marcando 2ª opção: Usar sombras subjacentes para rótulos de ícones")
                    pyautogui.press('space')
                    time.sleep(0.8)
                    opcoes_marcadas += 1

                    logging.info("🎉 Ambas as opções foram marcadas com navegação por teclado!")

                except Exception as e:
                    logging.error(f"Erro na navegação por teclado: {e}")
                    logging.info("Tentando método de fallback com posições estimadas...")

                    # Fallback: usar posições se o teclado falhar
                    if 'checkboxes_posicao' in locals() and checkboxes_posicao:
                        for i, (x, y, descricao) in enumerate(checkboxes_posicao):
                            try:
                                logging.info(f"Fallback - Clicando em: {descricao}")
                                pyautogui.click(x, y)
                                time.sleep(0.8)
                                opcoes_marcadas += 1
                            except Exception as fallback_e:
                                logging.error(f"Erro no fallback {i+1}: {fallback_e}")

                logging.info(f"🎯 Total de opções marcadas: {opcoes_marcadas}")

                # Pular toda a lógica antiga
                if False:  # Desabilitando o código antigo
                    # Separar por tipo para garantir que temos uma de cada
                    opcao_fontes = None
                    opcao_sombras = None

                    for ctrl, texto, tipo in opcoes_encontradas:
                        if tipo == "fontes":
                            opcao_fontes = (ctrl, texto, tipo)
                        elif tipo == "sombras":
                            opcao_sombras = (ctrl, texto, tipo)

                    if opcao_fontes and opcao_sombras:
                        logging.info("✅ Encontrou exatamente as duas opções corretas!")

                        # Marcar as duas opções específicas
                        for ctrl, nome, tipo in [opcao_fontes, opcao_sombras]:
                            logging.info(f"Tentando marcar opção {tipo}: '{nome}'")

                            try:
                                # Verificar se já está marcada
                                try:
                                    if hasattr(ctrl, 'get_toggle_state') and ctrl.get_toggle_state() == 1:
                                        logging.info(f"✓ '{nome}' já está marcada")
                                        continue
                                except:
                                    pass

                                # Obter posição do controle
                                rect = ctrl.rectangle()

                                # Calcular posição do checkbox (início da linha)
                                checkbox_x = rect.left - 15  # Checkbox fica antes do texto
                                checkbox_y = rect.top + (rect.height() // 2)

                                logging.info(f"Clicando em '{nome}' na posição: ({checkbox_x}, {checkbox_y})")

                                # Clique preciso
                                pyautogui.moveTo(checkbox_x, checkbox_y, duration=0.3)
                                time.sleep(0.2)
                                pyautogui.click()
                                time.sleep(1)

                                logging.info(f"✅ Clique executado em '{nome}'")
                                opcoes_marcadas += 1

                            except Exception as e:
                                logging.error(f"Erro ao marcar '{nome}': {e}")
                    else:
                        logging.warning("⚠️ Não encontrou as duas opções específicas esperadas")

                # MÉTODO ALTERNATIVO: Pegar TODAS as opções "Usar" e selecionar as 2 últimas
                logging.info("MÉTODO ALTERNATIVO: Buscando todas as opções 'Usar'...")

                todas_usar_opcoes = []

                for ctrl in todos_controles:
                    try:
                        texto = ctrl.window_text().strip()
                        if texto and texto.startswith("Usar") and len(texto) > 20:
                            # Excluir especificamente opções indesejadas
                            texto_lower = texto.lower()
                            if ("salvar" not in texto_lower and "visualiza" not in texto_lower and
                                "miniatura" not in texto_lower and "barra de tarefas" not in texto_lower):
                                todas_usar_opcoes.append((ctrl, texto))
                                logging.info(f"✅ Opção 'Usar' válida: '{texto}'")
                            else:
                                logging.info(f"❌ Opção 'Usar' EXCLUÍDA: '{texto}'")

                    except:
                        continue

                logging.info(f"Total de opções 'Usar' válidas: {len(todas_usar_opcoes)}")

                if len(todas_usar_opcoes) >= 2:
                    # Pegar as 2 ÚLTIMAS opções válidas (que devem ser as corretas)
                    opcoes_finais = todas_usar_opcoes[-2:]
                    logging.info("✅ Usando as 2 últimas opções 'Usar' válidas!")

                    for i, (ctrl, nome) in enumerate(opcoes_finais):
                        try:
                            logging.info(f"Marcando opção {i+1}/2: '{nome}'")

                            rect = ctrl.rectangle()
                            checkbox_x = rect.left - 15
                            checkbox_y = rect.top + (rect.height() // 2)

                            logging.info(f"Clicando em ({checkbox_x}, {checkbox_y})")
                            pyautogui.moveTo(checkbox_x, checkbox_y, duration=0.3)
                            time.sleep(0.2)
                            pyautogui.click()
                            time.sleep(1)

                            logging.info(f"✅ Opção {i+1} marcada: '{nome}'")
                            opcoes_marcadas += 1

                        except Exception as e:
                            logging.error(f"Erro ao marcar opção {i+1}: '{nome}' - {e}")
                # Código antigo removido - não usado mais

                logging.info("🎉 Processo de marcação concluído")

            except Exception as e:
                logging.error(f"Erro na marcação das opções: {e}")

                # Fallback final: tentar método básico por posição
                try:
                    logging.info("Tentando fallback por posição básica...")
                    dlg_rect = dlg.rectangle()

                    # Calcular posições aproximadas das duas últimas opções
                    base_x = dlg_rect.left + 30
                    base_y = dlg_rect.bottom - 100  # Próximo ao final da janela

                    # Primeira opção (fontes)
                    pyautogui.moveTo(base_x, base_y - 25, duration=0.3)
                    time.sleep(0.2)
                    pyautogui.click()
                    time.sleep(1)

                    # Segunda opção (sombras)
                    pyautogui.moveTo(base_x, base_y, duration=0.3)
                    time.sleep(0.2)
                    pyautogui.click()
                    time.sleep(1)

                    logging.info("✅ Fallback básico executado")

                except Exception as fallback_error:
                    logging.error(f"Fallback também falhou: {fallback_error}")

            except Exception as e:
                logging.warning(f"Erro ao marcar as duas últimas opções: {e}")

            # Verificação final: mostrar quais opções estão marcadas
            try:
                logging.info("VERIFICAÇÃO FINAL: Opções que estão marcadas na lista:")
                tree = dlg.child_window(class_name="SysTreeView32")
                if tree.exists():
                    opcoes_marcadas = []
                    for item in tree.descendants():
                        try:
                            if hasattr(item, 'window_text') and hasattr(item, 'get_toggle_state'):
                                texto = item.window_text().strip()
                                if texto and item.get_toggle_state():  # Se a opção estiver marcada
                                    opcoes_marcadas.append(texto)
                        except Exception:
                            continue

                    if opcoes_marcadas:
                        for i, opcao in enumerate(opcoes_marcadas):
                            logging.info(f"  ✓ Marcada {i+1}: '{opcao}'")
                    else:
                        logging.info("  Nenhuma opção detectada como marcada")
            except Exception as e:
                logging.warning(f"Erro ao verificar opções marcadas: {e}")            # PASSO 4: Aplicar as configurações usando pywinauto para maior precisão
            logging.info("PASSO 4: Aplicando configurações...")

            try:
                # Tentar encontrar os botões usando pywinauto primeiro
                aplicar_btn = dlg.child_window(title="Ap&licar", class_name="Button")
                if aplicar_btn.exists():
                    btn_rect = aplicar_btn.rectangle()
                    aplicar_x = btn_rect.left + (btn_rect.width() // 2)
                    aplicar_y = btn_rect.top + (btn_rect.height() // 2)
                else:
                    # Fallback: posição estimada mais precisa
                    aplicar_x = janela_x + janela_largura - 150  # 150px da borda direita
                    aplicar_y = janela_y + janela_altura - 40    # 40px da borda inferior

                pyautogui.moveTo(aplicar_x, aplicar_y, duration=0.2)
                time.sleep(0.1)
                pyautogui.click()
                logging.info(f"✓ Clicou em 'Aplicar' na posição ({aplicar_x}, {aplicar_y})")
                time.sleep(1.5)  # Aguardar aplicação das configurações

                # Localizar e clicar no botão OK
                ok_btn = dlg.child_window(title="OK", class_name="Button")
                if ok_btn.exists():
                    btn_rect = ok_btn.rectangle()
                    ok_x = btn_rect.left + (btn_rect.width() // 2)
                    ok_y = btn_rect.top + (btn_rect.height() // 2)
                else:
                    # Fallback: posição estimada (geralmente ao lado do Aplicar)
                    ok_x = janela_x + janela_largura - 70   # 70px da borda direita
                    ok_y = janela_y + janela_altura - 40    # Mesma altura do Aplicar

                pyautogui.moveTo(ok_x, ok_y, duration=0.2)
                time.sleep(0.1)
                pyautogui.click()
                logging.info(f"✓ Clicou em 'OK' na posição ({ok_x}, {ok_y})")
                time.sleep(0.5)

            except Exception as e:
                logging.warning(f"Erro ao localizar botões: {e}")
                # Usar posições estimadas como último recurso
                aplicar_x = janela_x + janela_largura - 150
                aplicar_y = janela_y + janela_altura - 40
                pyautogui.moveTo(aplicar_x, aplicar_y, duration=0.2)
                pyautogui.click()
                time.sleep(1.5)

                ok_x = janela_x + janela_largura - 70
                ok_y = janela_y + janela_altura - 40
                pyautogui.moveTo(ok_x, ok_y, duration=0.2)
                pyautogui.click()
                time.sleep(0.5)

            logging.info("Configuração de aparência aplicada com sucesso!")
            return True

        except Exception as e:
            logging.error(f"Erro ao configurar aparência: {e}")
            try:
                # Tentar fechar a janela em caso de erro
                pyautogui.press('escape')
                time.sleep(0.5)
            except:
                pass
            return False

        finally:
            # Restaurar posição original do mouse
            try:
                logging.info(f"Restaurando posição original do mouse: ({pos_original_x}, {pos_original_y})")
                pyautogui.moveTo(pos_original_x, pos_original_y, duration=0.3)
                time.sleep(0.2)
            except Exception as e:
                logging.warning(f"Erro ao restaurar posição do mouse: {e}")

    @staticmethod
    def configurar_aparencia_desempenho():
        """Método principal para configurar aparência visual com opções específicas."""
        print(f"{Fore.LIGHTBLUE_EX}╔════════════════════════════════════════════════╗{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.YELLOW}      CONFIGURAÇÃO DE APARÊNCIA VISUAL      {Fore.LIGHTBLUE_EX}║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}╚════════════════════════════════════════════════╝{Style.RESET_ALL}")

        # Verificar se o pyautogui está disponível e funcionando
        try:
            import pyautogui
            # Configurar pyautogui
            pyautogui.FAILSAFE = True
            pyautogui.PAUSE = 0.05
            pyautogui.MINIMUM_DURATION = 0.05
            pyautogui.MINIMUM_SLEEP = 0.02

            # Teste rápido de funcionamento
            pos_inicial = pyautogui.position()
            pyautogui.moveTo(pos_inicial.x + 2, pos_inicial.y + 2, duration=0.1)
            pyautogui.moveTo(pos_inicial.x, pos_inicial.y, duration=0.1)
            logging.info("PyAutoGUI testado e funcionando corretamente")

        except ImportError:
            print(f"{Fore.RED}✗ Biblioteca pyautogui não encontrada. Instale com: pip install pyautogui{Style.RESET_ALL}")
            return False
        except Exception as e:
            print(f"{Fore.YELLOW}⚠ Problema com pyautogui: {e}. Tentando continuar...{Style.RESET_ALL}")
            # Reconfigurar em caso de erro
            try:
                pyautogui.FAILSAFE = True
                pyautogui.PAUSE = 0.1
            except:
                pass

        app = ConfiguradorWindows.abrir_opcoes_de_desempenho()
        if app:
            print(f"{Fore.LIGHTBLUE_EX}> Configurando aparência visual...{Style.RESET_ALL}")
            print(f"{Fore.CYAN}  • Selecionando 'Ajustar para obter uma melhor aparência'{Style.RESET_ALL}")
            print(f"{Fore.CYAN}  • Configurando opções específicas de fonte e sombra{Style.RESET_ALL}")

            with Spinner("Aplicando configurações de aparência"):
                resultado = ConfiguradorWindows.configurar_melhor_desempenho(app)

            if resultado:
                print(f"{Fore.GREEN}✓ Configurações de aparência visual aplicadas com sucesso.{Style.RESET_ALL}")
                print(f"{Fore.LIGHTCYAN_EX}  • Configurado para melhor aparência{Style.RESET_ALL}")
                print(f"{Fore.LIGHTCYAN_EX}  • Fontes com cantos arredondados ativadas{Style.RESET_ALL}")
                print(f"{Fore.LIGHTCYAN_EX}  • Sombras de ícones na área de trabalho ativadas{Style.RESET_ALL}")
                print(f"{Fore.LIGHTCYAN_EX}  • Outras opções desmarcadas para otimização{Style.RESET_ALL}")
            else:
                print(f"{Fore.YELLOW}⚠ Configuração de aparência parcialmente aplicada.{Style.RESET_ALL}")
                print(f"{Fore.YELLOW}  • Algumas opções podem não ter sido configuradas corretamente{Style.RESET_ALL}")
                print(f"{Fore.YELLOW}  • Tente executar novamente ou configure manualmente{Style.RESET_ALL}")
            return resultado
        else:
            print(f"{Fore.RED}✗ Não foi possível abrir as configurações de aparência.{Style.RESET_ALL}")
            return False

# Variável global para controlar duplicação
_politica_configurada_recentemente = False

# Função aprimorada para configurar política de execução do PowerShell
def configurar_politica_execucao():
    """Configura a política de execução do PowerShell para permitir scripts."""
    global _politica_configurada_recentemente

    # Evitar duplicação se foi chamada recentemente (nos últimos 30 segundos)
    import time
    current_time = time.time()
    if hasattr(configurar_politica_execucao, 'last_called'):
        if current_time - configurar_politica_execucao.last_called < 30:
            return True  # Retorna sucesso sem fazer nada se chamada recentemente

    configurar_politica_execucao.last_called = current_time

    logging.info("Configurando política de execução do PowerShell...")
    print(f"{Fore.LIGHTBLUE_EX}> Configurando política de execução do PowerShell...{Style.RESET_ALL}")

    try:
        # Verifica a política atual
        with Spinner("Verificando política atual"):
            cmd_verificar = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", "Get-ExecutionPolicy"]
            # Adicionado stdin=subprocess.DEVNULL e timeout para evitar travamentos
            resultado = subprocess.run(cmd_verificar, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)

        politica_atual = resultado.stdout.strip()
        logging.info(f"Política de execução atual: {politica_atual}")

        if politica_atual.lower() in ["restricted", "allsigned"]:
            # Usar método com maior probabilidade de sucesso (sequência de comandos)
            logging.info("Tentando alterar política de execução do PowerShell...")
            print(f"{Fore.YELLOW}⚠ Política atual ({politica_atual}) é restritiva. Tentando ajustar...{Style.RESET_ALL}")

            with Spinner("Configurando política para processo atual"):
                # Método 1: Configurar via comando PowerShell para processo atual
                cmd_processo = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                               "Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force; Get-ExecutionPolicy -Scope Process"]
                resultado = subprocess.run(cmd_processo, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)

            logging.info(f"Configurando política para processo: {resultado.stdout.strip()}")

            # Método 2: Configurar via registro do Windows (requer admin)
            with Spinner("Configurando via registro do Windows"):
                cmd_registro = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                               "Set-ItemProperty -Path 'HKLM:\\SOFTWARE\\Microsoft\\PowerShell\\1\\ShellIds\\Microsoft.PowerShell' -Name ExecutionPolicy -Value Bypass -Force"]
                subprocess.run(cmd_registro, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)

            # Método 3: Configurar para usuário atual
            with Spinner("Configurando para usuário atual"):
                cmd_usuario = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                              "Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy Bypass -Force"]
                subprocess.run(cmd_usuario, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)

            # Método 4: Adicionalmente, tentar definir para máquina
            with Spinner("Configurando para máquina local"):
                cmd_maquina = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                              "Set-ExecutionPolicy -Scope LocalMachine -ExecutionPolicy Bypass -Force -ErrorAction SilentlyContinue"]
                subprocess.run(cmd_maquina, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)

            # Verificar se a alteração teve efeito
            with Spinner("Verificando política após alterações"):
                resultado = subprocess.run(cmd_verificar, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)

            nova_politica = resultado.stdout.strip()
            logging.info(f"Política de execução após alterações: {nova_politica}")
            print(f"{Fore.GREEN}✓ Política de execução agora é: {nova_politica}{Style.RESET_ALL}")

            return nova_politica.lower() in ["bypass", "unrestricted"]
        else:
            logging.info("Política de execução já está configurada adequadamente.")
            print(f"{Fore.GREEN}✓ Política de execução já está configurada adequadamente: {politica_atual}{Style.RESET_ALL}")
            return True
    except subprocess.TimeoutExpired:
        logging.error("Tempo limite esgotado ao configurar política de execução.")
        print(f"{Fore.RED}✗ Tempo limite esgotado ao verificar/configurar PowerShell.{Style.RESET_ALL}")
        return False
    except Exception as e:
        logging.error(f"Erro ao configurar política de execução do PowerShell: {e}")
        print(f"{Fore.RED}✗ Erro ao configurar política de execução do PowerShell: {e}{Style.RESET_ALL}")
        return False

# Função para emitir som de conclusão
def emitir_som_conclusao():
    """Emite um som de conclusão."""
    if not IS_WINDOWS or winsound is None:
        return
    try:
        # Determina o caminho correto para o arquivo dentro do executável
        if getattr(sys, 'frozen', False):  # Caso seja executável PyInstaller
            base_path = sys._MEIPASS
        else:  # Durante execução do script no ambiente local
            base_path = os.path.dirname(__file__)

        caminho_audio = os.path.join(base_path, 'audio_conclusao.wav')

        if not os.path.exists(caminho_audio):
            print(f"{Fore.YELLOW}⚠ Arquivo de som não encontrado: {caminho_audio}{Style.RESET_ALL}")
            return

        # Reproduz o som usando winsound
        winsound.PlaySound(caminho_audio, winsound.SND_FILENAME | winsound.SND_ASYNC)
        print(f"{Fore.GREEN}♪ Som de conclusão reproduzido{Style.RESET_ALL}")

    except Exception as e:
        print(f"{Fore.RED}✗ Erro ao reproduzir som de conclusão: {e}{Style.RESET_ALL}")

# Função para exibir mensagem final e esperar interação do usuário
def esperar_usuario():
    try:
        # Banner de conclusão
        print(f"\n{Fore.LIGHTBLUE_EX}╔══════════════════════════════════════════════════════╗{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.GREEN}      PROCESSO CONCLUÍDO COM SUCESSO!             {Fore.LIGHTBLUE_EX}║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║                                                      ║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.WHITE}  Verifique se tudo foi realizado corretamente.    {Fore.LIGHTBLUE_EX}║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}╚══════════════════════════════════════════════════════╝{Style.RESET_ALL}")

        # Conclusão automática sem input manual
        print(f"\n{Fore.GREEN}✓ Atalhos criados e organizados automaticamente.{Style.RESET_ALL}")
        print(f"{Fore.GREEN}✓ Processo finalizado. Retornando ao menu principal...{Style.RESET_ALL}")

    except Exception as e:
        logging.error(f"Erro na finalização: {e}")
    finally:
        # Contagem regressiva automática
        for i in range(3, 0, -1):
            print(f"{Fore.LIGHTBLUE_EX}Retornando ao menu em {i} segundos...{Style.RESET_ALL}", end="\r")
            time.sleep(1)
        print(f"{Fore.LIGHTBLUE_EX}Retornando ao menu principal!      {Style.RESET_ALL}")
        time.sleep(0.5)

# Função principal
def executar_script_completo():
    """
    Executa todas as etapas do script original de forma sequencial.
    """
    try:
        # Limpeza de terminal para evitar sobreposição de texto
        os.system('cls' if os.name == 'nt' else 'clear')

        # Mostrar banner ASCII inicial
        mostrar_banner()

        # Verificar versão do Windows
        ConfiguradorWindows.verificar_versao_do_windows()

        # Verificar espaço em disco logo no início
        espaco_livre_gb = shutil.disk_usage("C:\\")[2] / (1024**3)
        if espaco_livre_gb < 1.0:
            logging.info(f"Espaço em disco insuficiente ({espaco_livre_gb:.2f} GB). Iniciando limpeza...")
            print(f"{Fore.YELLOW}⚠ Espaço em disco insuficiente ({espaco_livre_gb:.2f} GB). Iniciando limpeza...{Style.RESET_ALL}")
            ConfiguradorWindows.limpar_espaco_disco()
        else:
            logging.info(f"Espaço em disco suficiente ({espaco_livre_gb:.2f} GB). Não é necessário liberar espaço.")
            print(f"{Fore.GREEN}✓ Espaço em disco suficiente: {espaco_livre_gb:.2f} GB{Style.RESET_ALL}")

        # Verificação e ativação do Windows
        AtivadorWindows.verificar_e_ativar_windows()

        # Verificar e instalar Chocolatey
        if not InstaladorSoftware.verificar_instalacao_do_chocolatey():
            logging.error("Falha ao instalar o Chocolatey.")
            print(f"{Fore.RED}✗ Falha ao instalar o Chocolatey, algumas funcionalidades podem estar comprometidas.{Style.RESET_ALL}")
            return

        # Instalar softwares com barra de progresso personalizada
        print(f"\n{Fore.LIGHTBLUE_EX}╔══════════════════════════════════════════════╗{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.YELLOW}        INSTALAÇÃO DE SOFTWARES          {Fore.LIGHTBLUE_EX}║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}╚══════════════════════════════════════════════╝{Style.RESET_ALL}")

        softwares = [k for k in CONFIGURACAO_DE_SOFTWARE.keys() if k not in ["Word", "Excel", "PowerPoint"]]
        total_softwares = len(softwares)

        # Tempo de início
        inicio_instalacao = time.time()

        # Evitar sobreposição com outras mensagens
        time.sleep(0.3)

        for i, software in enumerate(softwares, 1):
            # Limpar linha anterior completamente
            print("\r" + " " * 120, end="\r", flush=True)

            # Verificar se software já está instalado
            config = CONFIGURACAO_DE_SOFTWARE.get(software)
            if config and verificar_instalado_por_executavel(config['caminho_executavel']):
                # Software já instalado - pular
                nome_limpo = software.ljust(30)  # Garantir espaço suficiente
                print(f"\r{Fore.GREEN}Instalando softwares: {(i/total_softwares)*100:3.0f}%|{'█' * int((i/total_softwares)*50)}{'░' * (50-int((i/total_softwares)*50))}| {i}/{total_softwares} - {Fore.CYAN}{nome_limpo} (já instalado){Style.RESET_ALL}", end="", flush=True)
                time.sleep(1)  # Pausa para mostrar o status
                continue

            # Atualização do tempo em tempo real durante instalação
            import threading
            import sys

            instalacao_concluida = threading.Event()

            def atualizar_tempo_real():
                while not instalacao_concluida.is_set():
                    tempo_atual = time.time()
                    tempo_decorrido = tempo_atual - inicio_instalacao

                    horas = int(tempo_decorrido // 3600)
                    minutos = int((tempo_decorrido % 3600) // 60)
                    segundos = int(tempo_decorrido % 60)

                    if horas > 0:
                        tempo_str = f"{horas:02d}:{minutos:02d}:{segundos:02d}"
                    else:
                        tempo_str = f"{minutos:02d}:{segundos:02d}"

                    # Barra de progresso visual
                    progresso_percent = ((i-1) / total_softwares) * 100
                    barra_completa = int(progresso_percent / 2)
                    barra = "█" * barra_completa + "░" * (50 - barra_completa)


                    # Verificar se software já está instalado
                    config = CONFIGURACAO_DE_SOFTWARE.get(software)
                    if config and verificar_instalado_por_executavel(config['caminho_executavel']):
                        nome_limpo = software.ljust(30)
                        progresso_percent = (i / total_softwares) * 100
                        barra_completa = int(progresso_percent / 2)
                        barra = "█" * barra_completa + "░" * (50 - barra_completa)
                        tempo_atual = time.time()
                        tempo_decorrido = tempo_atual - inicio_instalacao
                        horas = int(tempo_decorrido // 3600)
                        minutos = int((tempo_decorrido % 3600) // 60)
                        segundos = int(tempo_decorrido % 60)
                        tempo_str = f"{horas:02d}:{minutos:02d}:{segundos:02d}" if horas > 0 else f"{minutos:02d}:{segundos:02d}"
                        print(f"\r{Fore.GREEN}Instalando softwares: {progresso_percent:3.0f}%|{barra}| {i}/{total_softwares} [{tempo_str}] - {Fore.CYAN}{nome_limpo} (já instalado){Style.RESET_ALL}", end="\r", flush=True)
                        time.sleep(1)
                        continue

                    # Atualização do tempo em tempo real durante instalação
                    import threading
                    instalacao_concluida = threading.Event()

                    def atualizar_tempo_real():
                        while not instalacao_concluida.is_set():
                            tempo_atual = time.time()
                            tempo_decorrido = tempo_atual - inicio_instalacao
                            horas = int(tempo_decorrido // 3600)
                            minutos = int((tempo_decorrido % 3600) // 60)
                            segundos = int(tempo_decorrido % 60)
                            tempo_str = f"{horas:02d}:{minutos:02d}:{segundos:02d}" if horas > 0 else f"{minutos:02d}:{segundos:02d}"
                            progresso_percent = ((i-1) / total_softwares) * 100
                            barra_completa = int(progresso_percent / 2)
                            barra = "█" * barra_completa + "░" * (50 - barra_completa)
                            nome_limpo = software.ljust(30)
                            print(f"\r{Fore.GREEN}Instalando softwares: {progresso_percent:3.0f}%|{barra}| {i-1}/{total_softwares} [{tempo_str}] - {Fore.YELLOW}{nome_limpo}{Style.RESET_ALL}", end="\r", flush=True)
                            time.sleep(1)

                    thread_tempo = threading.Thread(target=atualizar_tempo_real, daemon=True)
                    thread_tempo.start()

                    InstaladorSoftware.instalar_software(software)
                    instalacao_concluida.set()

                    tempo_atual = time.time()
                    tempo_decorrido = tempo_atual - inicio_instalacao
                    horas = int(tempo_decorrido // 3600)
                    minutos = int((tempo_decorrido % 3600) // 60)
                    segundos = int(tempo_decorrido % 60)
                    tempo_str = f"{horas:02d}:{minutos:02d}:{segundos:02d}" if horas > 0 else f"{minutos:02d}:{segundos:02d}"
                    progresso_percent = (i / total_softwares) * 100
                    barra_completa = int(progresso_percent / 2)
                    barra = "█" * barra_completa + "░" * (50 - barra_completa)
                    nome_limpo = software.ljust(30)
                    print(f"\r{Fore.GREEN}Instalando softwares: {progresso_percent:3.0f}%|{barra}| {i}/{total_softwares} [{tempo_str}] - {Fore.GREEN}{nome_limpo} ✓{Style.RESET_ALL}", end="\r", flush=True)
                    time.sleep(0.5)
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.YELLOW}       ATUALIZAÇÃO DO WINDOWS           {Fore.LIGHTBLUE_EX}║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}╚══════════════════════════════════════════════╝{Style.RESET_ALL}")

        # Pequena pausa para garantir que a interface esteja limpa
        time.sleep(0.3)

        ConfiguradorWindows.verificar_e_instalar_atualizacoes()
        logging.info("Atualizações verificadas e instaladas com sucesso.")

        # Desativar serviços do Windows
        print(f"\n{Fore.LIGHTBLUE_EX}╔══════════════════════════════════════════════╗{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.YELLOW}      OTIMIZAÇÃO DE DESEMPENHO          {Fore.LIGHTBLUE_EX}║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}╚══════════════════════════════════════════════╝{Style.RESET_ALL}")

        # Pequena pausa para garantir que a interface esteja limpa
        time.sleep(0.3)

        print(f"{Fore.LIGHTBLUE_EX}> Desativando serviços desnecessários...{Style.RESET_ALL}")
        ConfiguradorWindows.desativar_servicos_do_windows()
        print(f"{Fore.GREEN}✓ Todos os serviços foram processados com sucesso.{Style.RESET_ALL}")

        # Configurar aparência e desempenho usando pyautogui
        print(f"{Fore.LIGHTBLUE_EX}> Configurando aparência para melhor desempenho...{Style.RESET_ALL}")
        ConfiguradorWindows.configurar_aparencia_desempenho()
        print(f"{Fore.GREEN}✓ Configuração de aparência e desempenho concluída.{Style.RESET_ALL}")

        # Organizar atalhos na área de trabalho
        print(f"{Fore.LIGHTBLUE_EX}> Organizando atalhos da área de trabalho...{Style.RESET_ALL}")
        with Spinner("Organizando atalhos"):
            InstaladorSoftware.organizar_atalhos()
        print(f"{Fore.GREEN}✓ Atalhos organizados com sucesso.{Style.RESET_ALL}")

        # Emitir som de conclusão
        emitir_som_conclusao()

        # Exibir mensagem final para o usuário e esperar entrada
        esperar_usuario()

    except Exception as e:
        logging.error(f"Erro ao executar o script completo: {e}")
        print(f"{Fore.RED}✗ Erro ao executar o script completo: {e}{Style.RESET_ALL}")
        print(f"{Fore.YELLOW}Retornando ao menu em 3 segundos...{Style.RESET_ALL}")
        time.sleep(3)

# Interação do Usuário com interface colorida
def atualizar_sistema():
    """Atualiza o sistema operacional por completo (Windows ou Linux) até a última versão disponível."""
    if not IS_WINDOWS:
        print(f"\n{Fore.CYAN}╔═══════════════════════════════════════════════════════════╗{Style.RESET_ALL}")
        print(f"{Fore.CYAN}║ {Fore.YELLOW}                 ATUALIZAR SISTEMA (LINUX)             {Fore.CYAN}   ║{Style.RESET_ALL}")
        print(f"{Fore.CYAN}╚═══════════════════════════════════════════════════════════╝{Style.RESET_ALL}")
        comandos = []
        if shutil.which("apt-get"):
            comandos.append(("Atualizando lista de pacotes (APT)", ["apt-get", "update"]))
            comandos.append(("Atualizando todos os pacotes até a última versão (APT full-upgrade)", ["apt-get", "full-upgrade", "-y"]))
            comandos.append(("Removendo pacotes obsoletos (APT autoremove)", ["apt-get", "autoremove", "-y"]))
        elif shutil.which("pacman"):
            comandos.append(("Atualizando sistema completo (Pacman)", ["pacman", "-Syu", "--noconfirm"]))
        elif shutil.which("dnf"):
            comandos.append(("Atualizando sistema completo (DNF)", ["dnf", "upgrade", "--refresh", "-y"]))
        elif shutil.which("zypper"):
            comandos.append(("Atualizando sistema completo (Zypper)", ["zypper", "dup", "-y"]))

        if shutil.which("flatpak"):
            comandos.append(("Atualizando aplicativos Flatpak", ["flatpak", "update", "-y"]))

        if not comandos:
            logging.error("Nenhum gerenciador de pacotes suportado encontrado neste Linux.")
            print(f"{Fore.RED}✗ Nenhum gerenciador de pacotes suportado encontrado.{Style.RESET_ALL}")
            return False

        sucesso_geral = True
        for desc, cmd in comandos:
            logging.info(desc)
            print(f"{Fore.LIGHTBLUE_EX}➤ {desc}...{Style.RESET_ALL}")
            res = subprocess.run(cmd, capture_output=True, text=True)
            if res.returncode == 0:
                print(f"{Fore.GREEN}✓ Concluído: {desc}{Style.RESET_ALL}")
            else:
                sucesso_geral = False
                logging.error(f"Erro em '{desc}': {res.stderr.strip()}")
                print(f"{Fore.RED}✗ Erro em '{desc}': {res.stderr.strip()}{Style.RESET_ALL}")
        return sucesso_geral

    # No Windows: executa atualização completa (PSWindowsUpdate + Windows Update nativo + Winget)
    logging.info("Iniciando atualização completa do Windows...")
    ok = ConfiguradorWindows.verificar_e_instalar_atualizacoes()
    if shutil.which("winget"):
        logging.info("Atualizando aplicativos instalados via Winget...")
        subprocess.run(["winget", "upgrade", "--all", "--silent", "--accept-package-agreements", "--accept-source-agreements"], check=False)
    return ok


def atualizar_computador():
    """Executa a atualização do Windows usando Windows Update."""
    print(f"\n{Fore.CYAN}╔═══════════════════════════════════════════════════════════╗{Style.RESET_ALL}")
    print(f"{Fore.CYAN}║ {Fore.YELLOW}              ATUALIZAÇÃO DO WINDOWS                 {Fore.CYAN}   ║{Style.RESET_ALL}")
    print(f"{Fore.CYAN}╚═══════════════════════════════════════════════════════════╝{Style.RESET_ALL}")

    try:
        print(f"\n{Fore.LIGHTBLUE_EX}🔄 Iniciando verificação de atualizações...{Style.RESET_ALL}")

        # Método simplificado: Usar comandos nativos do Windows
        print(f"{Fore.WHITE}➤ Verificando atualizações disponíveis...{Style.RESET_ALL}")

        # Primeiro, tentar verificar com comando nativo
        print(f"{Fore.WHITE}➤ Executando verificação...{Style.RESET_ALL}")

        try:
            # Verificar se Windows Update service está rodando
            comando_servico = ["Get-Service", "-Name", "wuauserv", "|", "Select-Object", "Status"]
            sucesso, resultado = executar_comando_powershell(comando_servico)

            if sucesso and "Running" in resultado:
                print(f"{Fore.GREEN}✓ Serviço Windows Update ativo{Style.RESET_ALL}")
                # Iniciar verificação usando comando nativo
                subprocess.run(["wuauclt.exe", "/detectnow"], check=False, timeout=5)
                print(f"{Fore.GREEN}✓ Verificação de atualizações iniciada{Style.RESET_ALL}")
            else:
                raise Exception("Serviço Windows Update não está rodando")

        except Exception:
            # Fallback: Abrir Windows Update diretamente
            print(f"{Fore.YELLOW}📱 Abrindo Windows Update para verificação manual...{Style.RESET_ALL}")

            opcao_update = input(f"\n{Fore.LIGHTBLUE_EX}Escolha uma opção:{Style.RESET_ALL}\n"
                                f"{Fore.WHITE}1. Abrir Configurações do Windows Update{Style.RESET_ALL}\n"
                                f"{Fore.WHITE}2. Executar verificação automática{Style.RESET_ALL}\n"
                                f"{Fore.WHITE}3. Voltar ao menu{Style.RESET_ALL}\n"
                                f"{Fore.LIGHTBLUE_EX}Opção (1-3): {Style.RESET_ALL}")

            if opcao_update == "1":
                try:
                    subprocess.run(['ms-settings:windowsupdate'], check=False)
                    print(f"{Fore.GREEN}✓ Windows Update aberto. Verifique manualmente.{Style.RESET_ALL}")
                except Exception as e:
                    print(f"{Fore.RED}✗ Erro ao abrir: {e}{Style.RESET_ALL}")

            elif opcao_update == "2":
                print(f"{Fore.LIGHTBLUE_EX}🔄 Executando verificação automática...{Style.RESET_ALL}")

                # Usar UsoClient (Windows Update Orchestrator)
                try:
                    subprocess.run(['wuauclt.exe', '/detectnow'], check=False, timeout=10)
                    print(f"{Fore.GREEN}✓ Verificação iniciada em segundo plano.{Style.RESET_ALL}")

                    time.sleep(3)

                    # Oferecer opção de instalar
                    instalar_auto = input(f"\n{Fore.YELLOW}Deseja tentar instalar atualizações automaticamente? (S/N): {Style.RESET_ALL}").upper()
                    if instalar_auto == 'S':
                        print(f"{Fore.LIGHTBLUE_EX}� Iniciando instalação automática...{Style.RESET_ALL}")
                        subprocess.run(['wuauclt.exe', '/updatenow'], check=False, timeout=10)
                        print(f"{Fore.GREEN}✓ Instalação iniciada. Acompanhe o progresso nas configurações.{Style.RESET_ALL}")

                        # Perguntar sobre reinicialização
                        reiniciar = input(f"\n{Fore.YELLOW}Abrir configurações para acompanhar o progresso? (S/N): {Style.RESET_ALL}").upper()
                        if reiniciar == 'S':
                            subprocess.run(['ms-settings:windowsupdate'], check=False)

                except Exception as e:
                    print(f"{Fore.RED}✗ Erro na instalação automática: {e}{Style.RESET_ALL}")

            elif opcao_update == "3":
                print(f"{Fore.WHITE}Voltando ao menu...{Style.RESET_ALL}")
                return
            else:
                print(f"{Fore.RED}✗ Opção inválida.{Style.RESET_ALL}")

    except Exception as e:
        print(f"{Fore.RED}✗ Erro na atualização via PowerShell: {e}{Style.RESET_ALL}")

        # Fallback: Abrir Windows Update manualmente
        print(f"\n{Fore.YELLOW}📋 Abrindo Windows Update manualmente...{Style.RESET_ALL}")
        try:
            subprocess.run(['ms-settings:windowsupdate'], check=False)
            print(f"{Fore.GREEN}✓ Windows Update aberto. Verifique manualmente as atualizações.{Style.RESET_ALL}")
        except Exception as e2:
            print(f"{Fore.RED}✗ Erro ao abrir Windows Update: {e2}{Style.RESET_ALL}")

            # Último fallback: Comando tradicional
            try:
                subprocess.run(['control', 'update'], check=False)
                print(f"{Fore.GREEN}✓ Painel de atualizações aberto.{Style.RESET_ALL}")
            except Exception as e3:
                print(f"{Fore.RED}✗ Erro ao abrir painel: {e3}{Style.RESET_ALL}")

    print(f"\n{Fore.LIGHTBLUE_EX}Pressione Enter para continuar...{Style.RESET_ALL}")
    input()

def menu_interativo():
    """Apresenta um menu inicial para o usuário escolher a funcionalidade desejada."""
    # Inicialização e banner
    colorama.init(autoreset=True)
    mostrar_banner()

    while True:
        # Menu com cores e formatação
        print(f"\n{Fore.LIGHTBLUE_EX}╔══════════════════════════════════════════════════════╗{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.YELLOW}                 MENU PRINCIPAL                 {Fore.LIGHTBLUE_EX}     ║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}╠══════════════════════════════════════════════════════╣{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.GREEN}1. Executar o script completo{Fore.LIGHTBLUE_EX}                        ║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.WHITE}2. Ativar o Windows{Fore.LIGHTBLUE_EX}                                  ║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.WHITE}3. Ativar o Office{Fore.LIGHTBLUE_EX}                                   ║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.WHITE}4. Instalar softwares{Fore.LIGHTBLUE_EX}                                ║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.WHITE}5. Atualizar Sistema{Fore.LIGHTBLUE_EX}                                 ║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.WHITE}6. Configurações de desempenho{Fore.LIGHTBLUE_EX}                       ║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.RED}7. Sair{Fore.LIGHTBLUE_EX}                                              ║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}╚══════════════════════════════════════════════════════╝{Style.RESET_ALL}")

        opcao = input(f"{Fore.LIGHTBLUE_EX}Escolha uma opção (1-7): {Style.RESET_ALL}")

        if not IS_WINDOWS and opcao in {"1", "2", "3", "6"}:
            print(f"{Fore.YELLOW}⚠ Modo Linux detectado: esta funcionalidade depende de recursos exclusivos do Windows.{Style.RESET_ALL}")
            continue

        if opcao == "1":
            print(f"{Fore.GREEN}> Executando script completo...{Style.RESET_ALL}")
            executar_script_completo()  # Chama a função completa
            emitir_som_conclusao()

        elif opcao == "2":
            print(f"{Fore.WHITE}> Ativando Windows...{Style.RESET_ALL}")
            AtivadorWindows.verificar_e_ativar_windows()  # Chama a função que ativa o Windows
            emitir_som_conclusao()

        elif opcao == "3":
            print(f"{Fore.WHITE}> Ativando Pacote Office...{Style.RESET_ALL}")
            ativar_office()  # Chama a função que ativa o pacote office
            emitir_som_conclusao()

        elif opcao == "4":
            menu_softwares()  # Chama o submenu de softwares

        elif opcao == "5":
            print(f"{Fore.WHITE}> Atualizando Sistema...{Style.RESET_ALL}")
            atualizar_sistema()  # Chama a função multiplataforma de atualização
            emitir_som_conclusao()

        elif opcao == "6":
            menu_desempenho()  # Chama o submenu de desempenho

        elif opcao == "7":
            print(f"{Fore.YELLOW}Encerrando...{Style.RESET_ALL}")
            # Contador regressivo para saída
            for i in range(3, 0, -1):
                print(f"{Fore.LIGHTBLUE_EX}Saindo em {i}...{Style.RESET_ALL}", end="\r")
                time.sleep(1)
            break

        else:
            print(f"{Fore.RED}✗ Opção inválida. Por favor, escolha novamente.{Style.RESET_ALL}")

# Submenu Softwares
def menu_softwares():
    """
    Submenu para instalação de softwares.
    """
    # Verificar e instalar Chocolatey se necessário
    if not InstaladorSoftware.verificar_instalacao_do_chocolatey():
        logging.error("Falha ao instalar o Chocolatey.")
        print(f"{Fore.RED}✗ Falha ao instalar o Chocolatey. Não será possível instalar softwares.{Style.RESET_ALL}")
        return

    # Lista de softwares disponíveis na ordem desejada, excluindo Microsoft Edge
    softwares_disponiveis = [
        software for software in CONFIGURACAO_DE_SOFTWARE.keys()
        if software not in ['Word', 'Excel', 'PowerPoint', 'Microsoft Edge']
    ]

    while True:
        print(f"\n{Fore.LIGHTBLUE_EX}╔══════════════════════════════════════════════╗{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.YELLOW}        INSTALAÇÃO DE SOFTWARES          {Fore.LIGHTBLUE_EX}    ║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}╠══════════════════════════════════════════════╣{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.GREEN}1. Instalar todos os softwares{Fore.LIGHTBLUE_EX}               ║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.WHITE}2. Escolher um software específico{Fore.LIGHTBLUE_EX}           ║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.RED}3. Voltar{Fore.LIGHTBLUE_EX}                                    ║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}╚══════════════════════════════════════════════╝{Style.RESET_ALL}")

        sub_opcao = input(f"{Fore.LIGHTBLUE_EX}Escolha uma opção (escolha 1 para instalar todos, 2 para escolher individual ou 3 para voltar): {Style.RESET_ALL}")

        if sub_opcao == "1":
            # Calcular o número total de softwares a serem instalados
            total_softwares = len(softwares_disponiveis)
            # Instalar todos os softwares disponíveis
            print(f"{Fore.GREEN}> Iniciando instalação de {total_softwares} softwares...{Style.RESET_ALL}")
            for software in mostrar_progresso(softwares_disponiveis, f"Instalando {total_softwares} softwares", cor=Fore.GREEN):
                InstaladorSoftware.instalar_software(software)

            # Verificar e configurar atalhos para TODOS os programas instalados
            print(f"\n{Fore.LIGHTBLUE_EX}> Configurando e organizando atalhos dos programas instalados...{Style.RESET_ALL}")

            # Usar a função existente que já verifica duplicidades antes de criar atalhos
            with Spinner("Organizando atalhos"):
                InstaladorSoftware.organizar_atalhos()

            # Garantir que o spinner termine completamente antes da próxima mensagem
            time.sleep(0.5)
            print(f"{Fore.GREEN}✓ Atalhos verificados e configurados com sucesso!{Style.RESET_ALL}")

            # Adicionar uma pequena pausa antes de reproduzir o som
            time.sleep(0.3)
            emitir_som_conclusao()
            print(f"{Fore.LIGHTBLUE_EX}▶ Processo de instalação concluído com sucesso!{Style.RESET_ALL}")

        elif sub_opcao == "2":
            while True:
                print(f"\n{Fore.LIGHTBLUE_EX}Softwares disponíveis:{Style.RESET_ALL}")
                for idx, software in enumerate(softwares_disponiveis, start=1):
                    print(f"{Fore.LIGHTBLUE_EX}{idx}. {Fore.YELLOW}{software}{Style.RESET_ALL}")
                print(f"{Fore.LIGHTBLUE_EX}{len(softwares_disponiveis) + 1}. {Fore.RED}Voltar{Style.RESET_ALL}")

                try:
                    software_idx = int(input(f"{Fore.LIGHTBLUE_EX}Escolha o número do software (1-{len(softwares_disponiveis) + 1}): {Style.RESET_ALL}")) - 1

                    if 0 <= software_idx < len(softwares_disponiveis):
                        software_escolhido = softwares_disponiveis[software_idx]
                        print(f"{Fore.GREEN}> Instalando {software_escolhido}...{Style.RESET_ALL}")
                        InstaladorSoftware.instalar_software(software_escolhido)
                        print(f"{Fore.GREEN}✓ Processo de instalação de {software_escolhido} concluído!{Style.RESET_ALL}")
                        time.sleep(1)  # Pequena pausa para leitura

                    elif software_idx == len(softwares_disponiveis):
                        break  # Voltar ao menu anterior
                    else:
                        print(f"{Fore.RED}✗ Opção inválida. Por favor, escolha um número entre 1 e {len(softwares_disponiveis) + 1}.{Style.RESET_ALL}")
                except ValueError:
                    print(f"{Fore.RED}✗ Por favor, digite um número válido.{Style.RESET_ALL}")

        elif sub_opcao == "3":
            break  # Voltar ao menu principal

        else:
            print(f"{Fore.RED}✗ Opção inválida. Por favor, tente novamente.{Style.RESET_ALL}")

# Submenu desempenho
def menu_desempenho():
    """
    Submenu para configurações de desempenho.
    """
    while True:
        print(f"\n{Fore.LIGHTBLUE_EX}╔═══════════════════════════════════════════════╗{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.YELLOW}      CONFIGURAÇÕES DE DESEMPENHO         {Fore.LIGHTBLUE_EX}    ║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}╠═══════════════════════════════════════════════╣{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.GREEN}1. Aplicar todas as configurações{Fore.LIGHTBLUE_EX}             ║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.WHITE}2. Desativar serviços do Windows{Fore.LIGHTBLUE_EX}              ║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.WHITE}3. Configurar aparência para melhor desempenho{Fore.LIGHTBLUE_EX}║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.RED}4. Voltar{Fore.LIGHTBLUE_EX}                                     ║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}╚═══════════════════════════════════════════════╝{Style.RESET_ALL}")

        desempenho_opcao = input(f"{Fore.LIGHTBLUE_EX}Escolha uma opção (1-4): {Style.RESET_ALL}")

        if desempenho_opcao == "1":
            print(f"{Fore.GREEN}> Aplicando todas as configurações de desempenho...{Style.RESET_ALL}")
            ConfiguradorWindows.desativar_servicos_do_windows()
            ConfiguradorWindows.configurar_aparencia_desempenho()
            emitir_som_conclusao()
            print(f"{Fore.GREEN}✓ Todas as configurações de desempenho aplicadas com sucesso!{Style.RESET_ALL}")

        elif desempenho_opcao == "2":
            print(f"{Fore.WHITE}> Desativando serviços desnecessários para melhor desempenho...{Style.RESET_ALL}")
            ConfiguradorWindows.desativar_servicos_do_windows()
            emitir_som_conclusao()
            print(f"{Fore.GREEN}✓ Serviços desativados com sucesso!{Style.RESET_ALL}")

        elif desempenho_opcao == "3":
            print(f"{Fore.WHITE}> Configurando aparência para melhor desempenho...{Style.RESET_ALL}")
            ConfiguradorWindows.configurar_aparencia_desempenho()
            emitir_som_conclusao()
            print(f"{Fore.GREEN}✓ Configurações visuais aplicadas com sucesso!{Style.RESET_ALL}")
            with Spinner("Finalizando configurações"):
                time.sleep(2)  # Tempo breve para mostrar o spinner e depois desaparecer

        elif desempenho_opcao == "4":
            break  # Voltar ao menu principal

        else:
            print(f"{Fore.RED}✗ Opção inválida. Por favor, tente novamente.{Style.RESET_ALL}")

def main():
    """
    Ponto de entrada principal para o script.
    """
    # Verificar se stdin está disponível (executável vs script)
    if not sys.stdin or not sys.stdin.isatty():
        if hasattr(sys, 'frozen') and IS_WINDOWS:  # Executável PyInstaller no Windows
            os.system('title Automacao Windows - Sistema de Performance')

    # Verificar se já é admin (elevação automática apenas no Windows)
    if IS_WINDOWS and not verificar_admin():
        print(f"{Fore.YELLOW}Solicitando privilégios de administrador...{Style.RESET_ALL}")
        try:
            elevate()  # Eleva permissões para executar como administrador
        except Exception as e:
            logging.error(f"Não foi possível obter privilégios de administrador: {e}")
            pausar_console()
        sys.exit(0)  # Fecha o processo original não-elevado

    # Antes, um erro dentro do menu mostrava "Retornando ao menu em 3 segundos..."
    # mas o programa terminava e a janela do .exe fechava. Agora volta mesmo
    # ao menu; só desiste se o erro se repetir logo em seguida várias vezes.
    erros_seguidos = 0
    while True:
        inicio = time.monotonic()
        try:
            menu_interativo()
            break  # Saiu pela opção "Sair"

        except KeyboardInterrupt:
            print(f"\n{Fore.YELLOW}Programa encerrado pelo usuário.{Style.RESET_ALL}")
            break

        except (EOFError, RuntimeError) as e:
            if isinstance(e, RuntimeError) and "lost sys.stdin" not in str(e):
                erro = e
            else:
                # Sem entrada de teclado (console fechado/redirecionado): não dá
                # para continuar o menu, e repetir só geraria um loop de erros.
                print(f"\n{Fore.RED}✗ Entrada do teclado indisponível. Execute o programa em um terminal/CMD.{Style.RESET_ALL}")
                registrar_erro_em_arquivo(e, "menu sem stdin")
                break

        except Exception as e:
            erro = e

        # Erro inesperado dentro do menu
        caminho_log = registrar_erro_em_arquivo(erro, "menu terminal")
        logging.error(f"Erro inesperado: {erro}")
        print(f"\n{Fore.RED}✗ Erro inesperado: {erro}{Style.RESET_ALL}")
        if caminho_log:
            print(f"{Fore.YELLOW}Detalhes salvos em: {caminho_log}{Style.RESET_ALL}")

        erros_seguidos = erros_seguidos + 1 if time.monotonic() - inicio < 10 else 1
        if erros_seguidos >= 3:
            print(f"{Fore.RED}✗ O erro se repetiu várias vezes seguidas. Encerrando.{Style.RESET_ALL}")
            pausar_console()
            break

        print(f"{Fore.YELLOW}Retornando ao menu em 3 segundos...{Style.RESET_ALL}")
        time.sleep(3)

if __name__ == "__main__":
    main()
