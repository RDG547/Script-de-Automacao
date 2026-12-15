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
import tempfile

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
        LIGHTWHITE_EX = "[97m"
        LIGHTBLACK_EX = "[90m"
        LIGHTBLUE_EX = "[94m"
        LIGHTCYAN_EX = "[96m"

    class Style:
        RESET_ALL = "[0m"

    colorama = _ColoramaFallback()

IS_WINDOWS = platform.system() == "Windows"

# Imports exclusivos do Windows (protegidos para abrir normalmente no Linux)
# pywinauto e elevate são carregados só quando usados: o pywinauto inicializa
# o COM/UI Automation ao ser importado, o que deixava a abertura do programa
# (e da interface gráfica) lenta e podia travar num Windows recém-formatado.
if IS_WINDOWS:
    import winshell
    import winsound
    # O mesmo ajuste de DPI que o pywinauto fazia ao ser importado: cliques do
    # pyautogui/pywinauto nas coordenadas reais da tela.
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
else:
    winshell = None
    winsound = None

# As cores do console (colorama) são configuradas em execucao.instalar_console(),
# logo abaixo, por baixo do console dinâmico: assim a interface gráfica recebe
# as mesmas cores do terminal.

# Importar funções utilitárias do utils.py
from utils import (
    descartar_teclas_pendentes,
    desativar_edicao_rapida,
    executar_comando_powershell,
    obter_pasta_logs,
    pausar_console,
    registrar_erro_em_arquivo,
    verificar_e_iniciar_servico,
)
from execucao import (
    AcaoCancelada,
    EtapaPulada,
    aguardar,
    baixar_arquivo,
    controle,
    etapa,
    executar_acao,
    imprimir_secao,
    instalar_console,
    perguntar_sim_nao,
    progresso,
    rodar,
)
from versao import TITULO_COMPLETO, VERSAO
from perfis import PERFIS, limite, escolher_terminal
from execucao import executar_paralelo

# Instalações que podem compartilhar MSI ou gerenciadores ficam coordenadas.
_trava_instalador = threading.RLock()
_trava_exe = threading.RLock()
_perfil_execucao = 'equilibrado'

# Barra de progresso fixa na última linha + espelho para a interface gráfica
instalar_console()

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
    """Mostra o que está sendo feito na linha de progresso (que já tem a animação)."""
    def __init__(self, message="Processando", delay=0.1):
        self.message = message

    def __enter__(self):
        progresso.atualizar(detalhe=f"{self.message}...")
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        progresso.atualizar(detalhe="")
        return False

# Animações - Texto com efeito digitado
def imprimir_digitado(texto, velocidade=0.03, cor=Fore.WHITE):
    """Imprime texto com efeito de digitação."""
    for char in texto:
        sys.stdout.write(f"{cor}{char}{Style.RESET_ALL}")
        sys.stdout.flush()
        time.sleep(velocidade)
    print()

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
        f"{Fore.GREEN}    Sistema de Otimização e Automação Multiplataforma v{VERSAO}",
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
    """Log no terminal: hora (HH:MM:SS) em verde, " - " e a mensagem em branco.

    Avisos ficam em amarelo e erros em vermelho, para continuarem chamando atenção.
    """
    CORES = {
        logging.ERROR: Fore.RED,
        logging.WARNING: Fore.YELLOW,
        logging.INFO: Fore.LIGHTWHITE_EX,
        logging.DEBUG: Fore.CYAN,
    }

    def emit(self, record):
        # Um erro ao escrever um log (console sem suporte a algum caractere,
        # janela fechada...) não pode derrubar o programa inteiro.
        try:
            hora = time.strftime("%H:%M:%S", time.localtime(record.created))
            mensagem = record.getMessage()
            if record.exc_info:
                mensagem += "\n" + logging.Formatter().formatException(record.exc_info)
            nivel = max(n for n in self.CORES if n <= max(record.levelno, logging.DEBUG))
            cor = self.CORES[nivel]
            print(f"{Fore.GREEN}{hora}{Style.RESET_ALL} - {cor}{mensagem}{Style.RESET_ALL}")
        except Exception:
            self.handleError(record)

def _somente_mensagens_do_programa(record):
    """Bibliotecas (Flet, urllib3...) só aparecem a partir de aviso."""
    return record.name == "root" or record.levelno >= logging.WARNING or bool(os.getenv("FLET_LOG_LEVEL"))


def configurar_logging():
    """Configura o sistema de logging com suporte a cores."""
    logger = logging.getLogger()
    if not logger.handlers:
        # DEBUG chega só ao arquivo; o console mostra a partir de INFO.
        logger.setLevel(logging.DEBUG)

        # O arquivo de log vai para uma pasta gravável (ao lado do .exe ou na
        # pasta temporária) e em UTF-8: no Windows o padrão é cp1252, que não
        # aceita ✓, ⚠, emojis etc. e enchia o console de "--- Logging error ---".
        # No arquivo a data fica completa, no padrão brasileiro.
        try:
            caminho_log = os.path.join(obter_pasta_logs(), 'meu_script.log')
            file_handler = logging.FileHandler(caminho_log, mode='w', encoding='utf-8')
            file_handler.setLevel(logging.DEBUG)  # Logs detalhados no arquivo
            file_handler.addFilter(_somente_mensagens_do_programa)
            file_handler.setFormatter(logging.Formatter(
                '%(asctime)s - %(levelname)s - %(message)s', datefmt='%d/%m/%Y %H:%M:%S'))
            logger.addHandler(file_handler)
        except OSError as e:
            print(f"{Fore.YELLOW}⚠ Não foi possível criar o arquivo de log ({e}). Seguindo sem ele.{Style.RESET_ALL}")

        console_handler = ColoredConsoleHandler()  # Handler customizado com cores
        console_handler.setLevel(logging.INFO)  # Logs simplificados no terminal
        console_handler.addFilter(_somente_mensagens_do_programa)
        logger.addHandler(console_handler)

        # Mensagens internas das bibliotecas só a partir de aviso, para não
        # poluir o console (FLET_LOG_LEVEL continua funcionando para depurar).
        if not os.getenv("FLET_LOG_LEVEL"):
            for nome in ("flet", "flet_desktop", "comtypes", "urllib3", "asyncio", "httpx",
                         "httpcore", "websockets", "PIL", "charset_normalizer"):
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
        resultado = rodar(comando, capture_output=True, text=True)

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
        aguardar(0.3)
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
        logging.debug("Massgrave (MAS) só pode ser executado no Windows.")
        print(f"{Fore.YELLOW}⚠ Massgrave (MAS) disponível apenas no Windows.{Style.RESET_ALL}")
        return False

    try:
        logging.debug(f"Iniciando ativação via Massgrave (MAS) - Modo: /{modo}...")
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
            logging.debug(f"Massgrave (/{modo}) executado com sucesso.")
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
            logging.debug(f"Erro: {erro_msg}")
            print(f"Erro: {erro_msg}")
            return False

        # Comando para verificar status atual da licença
        verificar_cmd = f'cscript "{ospp_path}" /dstatus'
        logging.info(f"Verificando status atual do Office: {verificar_cmd}")

        # Executar verificação inicial para ver se já está ativado
        resultado_verificacao = subprocess.run(verificar_cmd, capture_output=True, text=True, shell=True)
        if "LICENSE STATUS:  ---LICENSED---" in resultado_verificacao.stdout.upper() or "STATUS DA LICENÇA:  ---LICENCIADO---" in resultado_verificacao.stdout.upper():
            logging.debug("O pacote Office já está ativado.")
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
            logging.debug("Ativação do pacote Office confirmada com sucesso!")
            print(f"{Fore.GREEN}✓ Ativação do pacote Office concluída com sucesso!{Style.RESET_ALL}")
            return True
        else:
            if servidor_sucesso:
                logging.debug("O servidor KMS relatou sucesso, mas a verificação final não confirma a ativação.")
                print(f"{Fore.YELLOW}⚠ Ativação do pacote Office parcialmente concluída. Pode ser necessário reiniciar o sistema.{Style.RESET_ALL}")
            else:
                logging.debug("KMS padrão falhou para o Office. Tentando Massgrave (MAS /Ohook)...")
                print(f"{Fore.YELLOW}⚠ KMS padrão falhou. Tentando método alternativo (Massgrave /Ohook)...{Style.RESET_ALL}")
                if ativar_via_massgrave("Ohook"):
                    return True
                logging.warning("MAS /Ohook falhou. Tentando Massgrave (/OnlineKMS)...")
                if ativar_via_massgrave("OnlineKMS"):
                    return True
                logging.debug("Não foi possível ativar o pacote Office com nenhum método disponível.")
                print(f"{Fore.RED}✗ Não foi possível ativar o pacote Office com os métodos disponíveis.{Style.RESET_ALL}")
            return False

    except Exception as e:
        logging.debug(f"Erro ao ativar pacote Office: {e}")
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
                logging.debug("Windows já está ativado.")
                return True

        # Só verifica: quem chama mostra o resultado uma única vez no console.
        logging.debug("Windows não está ativado.")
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
                logging.debug(f"Tentando ativação KMS com servidor: {servidor}")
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
        logging.debug("Verificando ativação do Windows...")
        print(f"{Fore.CYAN}Verificando status de ativação do Windows...{Style.RESET_ALL}")

        if AtivadorWindows.verificar_ativacao_do_windows():
            print(f"{Fore.GREEN}✓ Windows já está ativado.{Style.RESET_ALL}")
        else:
            print(f"{Fore.YELLOW}! Windows não está ativado.{Style.RESET_ALL}")
            logging.debug("Ativando o Windows...")
            print(f"{Fore.CYAN}Iniciando processo de ativação...{Style.RESET_ALL}")
            AtivadorWindows.ativar_windows()

            # Verificar novamente após tentar ativar
            if AtivadorWindows.verificar_ativacao_do_windows():
                logging.debug("Windows ativado com sucesso.")
                print(f"{Fore.GREEN}✓ Windows ativado com sucesso!{Style.RESET_ALL}")
            else:
                logging.debug("Falha ao ativar o Windows.")
                print(f"{Fore.RED}✗ Não foi possível ativar o Windows. Verifique o log para mais detalhes.{Style.RESET_ALL}")

# Dicionário de configuração de software
# ---------------------------------------------------------------------------
# Catálogo de softwares (Windows)
#   caminhos: onde o executável pode estar (64 e 32 bits)
#   choco:    pacote e parâmetros do Chocolatey (1ª opção)
#   winget:   id do Winget (2ª opção)
#   download: instalador direto (3ª opção) -> (url, tipo) com tipo "msi" ou "exe:<args>"
# ---------------------------------------------------------------------------
_PF = os.environ.get("ProgramFiles", r"C:\Program Files")
_PF86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
_LOCALAPPDATA = os.environ.get("LOCALAPPDATA", r"C:\Users\Default\AppData\Local")

CONFIGURACAO_DE_SOFTWARE = {
    'Adobe Acrobat Reader': {
        'caminhos': [
            rf'{_PF}\Adobe\Acrobat DC\Acrobat\Acrobat.exe',
            rf'{_PF86}\Adobe\Acrobat Reader DC\Reader\AcroRd32.exe',
            rf'{_PF}\Adobe\Acrobat Reader DC\Reader\AcroRd32.exe',
            rf'{_PF86}\Adobe\Acrobat DC\Acrobat\Acrobat.exe',
        ],
        'choco': ['adobereader'],
        'winget': 'Adobe.Acrobat.Reader.64-bit',
    },
    'Google Chrome': {
        'caminhos': [
            rf'{_PF}\Google\Chrome\Application\chrome.exe',
            rf'{_PF86}\Google\Chrome\Application\chrome.exe',
            rf'{_LOCALAPPDATA}\Google\Chrome\Application\chrome.exe',
        ],
        'choco': ['googlechrome', '--params', '/NoDesktopShortcut'],
        'winget': 'Google.Chrome',
        'download': ('https://dl.google.com/chrome/install/googlechromestandaloneenterprise64.msi', 'msi'),
    },
    'Mozilla Firefox': {
        'caminhos': [
            rf'{_PF}\Mozilla Firefox\firefox.exe',
            rf'{_PF86}\Mozilla Firefox\firefox.exe',
        ],
        'choco': ['firefox', '--params', '/l:pt-BR /NoDesktopShortcut'],
        'winget': 'Mozilla.Firefox.pt-BR',
        'download': ('https://download.mozilla.org/?product=firefox-latest-ssl&os=win64&lang=pt-BR', 'exe:/S'),
    },
    'Microsoft Edge': {
        'caminhos': [
            rf'{_PF86}\Microsoft\Edge\Application\msedge.exe',
            rf'{_PF}\Microsoft\Edge\Application\msedge.exe',
        ],
        'somente_atalho': True,  # já vem com o Windows: só garante o atalho
    },
    'WinRAR': {
        'caminhos': [rf'{_PF}\WinRAR\WinRAR.exe', rf'{_PF86}\WinRAR\WinRAR.exe'],
        'choco': ['winrar'],
        'winget': 'RARLab.WinRAR',
        'sem_atalho': True,
    },
    'VLC Media Player': {
        'caminhos': [rf'{_PF}\VideoLAN\VLC\vlc.exe', rf'{_PF86}\VideoLAN\VLC\vlc.exe'],
        'choco': ['vlc'],
        'winget': 'VideoLAN.VLC',
        'fora_do_script_completo': True,
    },
    'Microsoft Office': {
        'caminhos': [
            rf'{_PF}\Microsoft Office\root\Office16\WINWORD.EXE',
            rf'{_PF86}\Microsoft Office\root\Office16\WINWORD.EXE',
        ],
        # Office 2019 Pro Plus pela Office Deployment Tool oficial da Microsoft
        'choco': ['office2019proplus', '--params', '/Language:pt-br'],
        'atalhos': ['Word', 'Excel', 'PowerPoint'],
        'sem_atalho': True,
        'demorado': True,
    },
    # Só atalhos (instalados junto com o Office)
    'Word': {'caminhos': [rf'{_PF}\Microsoft Office\root\Office16\WINWORD.EXE', rf'{_PF86}\Microsoft Office\root\Office16\WINWORD.EXE'], 'interno': True},
    'Excel': {'caminhos': [rf'{_PF}\Microsoft Office\root\Office16\EXCEL.EXE', rf'{_PF86}\Microsoft Office\root\Office16\EXCEL.EXE'], 'interno': True},
    'PowerPoint': {'caminhos': [rf'{_PF}\Microsoft Office\root\Office16\POWERPNT.EXE', rf'{_PF86}\Microsoft Office\root\Office16\POWERPNT.EXE'], 'interno': True},
}

# Compatibilidade com o código antigo, que usa config['caminho_executavel']
for _cfg in CONFIGURACAO_DE_SOFTWARE.values():
    _cfg['caminho_executavel'] = _cfg['caminhos'][0]

# Programas que aparecem para instalação (menu, interface e script completo)
SOFTWARES_INSTALAVEIS = [n for n, c in CONFIGURACAO_DE_SOFTWARE.items() if not c.get('interno') and not c.get('somente_atalho')]
SOFTWARES_SCRIPT_COMPLETO = [n for n, c in CONFIGURACAO_DE_SOFTWARE.items() if not c.get('interno') and not c.get('fora_do_script_completo')]

# Códigos de saída que significam "instalou" (3010/1641 = precisa reiniciar)
CODIGOS_SUCESSO_INSTALACAO = {0, 1641, 3010}

# Variável para rastrear as atividades executadas
atividades_realizadas = []


def localizar_executavel(nome_do_software):
    """Retorna o caminho do executável instalado, ou None."""
    config = CONFIGURACAO_DE_SOFTWARE.get(nome_do_software) or {}
    for caminho in config.get('caminhos', []):
        if caminho and os.path.exists(caminho):
            return caminho
    return None


# Função genérica para executar comandos
def executar_comando(comando, mensagem_de_erro):
    """Executa um comando (pode ser pulado/cancelado) e registra erro se houver."""
    try:
        env = os.environ.copy()
        env["PATH"] = f"{os.path.dirname(CAMINHO_CHOCOLATEY)}{os.pathsep}{env.get('PATH', '')}"
        resultado = rodar(comando, capture_output=True, text=True, env=env)

        # Avaliar sucesso ou falha com base no código de retorno
        if resultado.returncode != 0:
            saida = (resultado.stderr or resultado.stdout or 'Nenhuma saída capturada.').strip()
            logging.error(f"{mensagem_de_erro}: Código {resultado.returncode}, Saída: {saida[-500:]}")
        return resultado
    except (FileNotFoundError, OSError) as e:
        logging.error(f"{mensagem_de_erro}: {e}")
        return None


def _localizar_winget():
    caminho = shutil.which("winget")
    if caminho:
        return caminho
    alternativo = os.path.join(_LOCALAPPDATA, "Microsoft", "WindowsApps", "winget.exe")
    return alternativo if os.path.exists(alternativo) else None


class InstaladorSoftware:
    """Instala softwares: Chocolatey -> Winget -> download direto (Windows) ou gerenciador nativo (Linux)."""

    @staticmethod
    def verificar_instalacao_do_chocolatey():
        """Garante o Chocolatey (no Linux retorna True se houver gerenciador de pacotes)."""
        if not IS_WINDOWS:
            return InstaladorSoftware.detectar_gerenciador_linux() is not None
        if os.path.exists(CAMINHO_CHOCOLATEY) or shutil.which(GERENCIADOR_DE_PACOTES_CHOCOLATEY):
            logging.debug("Chocolatey já está instalado.")
            return True
        return InstaladorSoftware.instalar_chocolatey()

    @staticmethod
    def instalar_chocolatey():
        """Instala o Chocolatey pelo script oficial (com TLS 1.2) e atualiza o PATH."""
        global CAMINHO_CHOCOLATEY
        logging.info("Preparando o instalador de programas...")
        progresso.atualizar(detalhe="Preparando o instalador de programas")
        script = (
            "Set-ExecutionPolicy Bypass -Scope Process -Force; "
            "[System.Net.ServicePointManager]::SecurityProtocol = "
            "[System.Net.ServicePointManager]::SecurityProtocol -bor 3072; "
            "iex ((New-Object System.Net.WebClient).DownloadString('https://community.chocolatey.org/install.ps1'))"
        )
        try:
            resultado = rodar(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-InputFormat", "None",
                 "-ExecutionPolicy", "Bypass", "-Command", script],
                ao_ler_linha=lambda linha: logging.debug(f"[preparo] {linha}"),
                detalhe_fixo="Preparando o instalador de programas", timeout=900,
            )
        except subprocess.TimeoutExpired:
            logging.error("Tempo esgotado ao preparar o instalador de programas.")
            return False
        except OSError as e:
            logging.error(f"Erro ao preparar o instalador de programas: {e}")
            return False

        pasta_bin = r"C:\ProgramData\chocolatey\bin"
        if pasta_bin.lower() not in os.environ.get("PATH", "").lower():
            os.environ["PATH"] = f"{pasta_bin}{os.pathsep}{os.environ.get('PATH', '')}"
        CAMINHO_CHOCOLATEY = shutil.which("choco") or os.path.join(pasta_bin, "choco.exe")

        if resultado.returncode == 0 and os.path.exists(CAMINHO_CHOCOLATEY):
            logging.debug("Chocolatey instalado com sucesso.")
            return True
        logging.debug(f"Erro ao instalar Chocolatey (código {resultado.returncode}).")
        logging.warning("Não foi possível preparar o instalador de programas; usando outros métodos.")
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
            "Microsoft Office": {
                "apt-get": ["apt-get", "install", "-y", "libreoffice"],
                "pacman": ["pacman", "-S", "--noconfirm", "libreoffice-fresh"],
                "dnf": ["dnf", "install", "-y", "libreoffice"],
                "flatpak": ["flatpak", "install", "-y", "flathub", "org.libreoffice.LibreOffice"],
            },
        }
        mapa_linux["Firefox"] = mapa_linux["Mozilla Firefox"]
        mapa_linux["Adobe Reader"] = mapa_linux["Adobe Acrobat Reader"]

        pm = InstaladorSoftware.detectar_gerenciador_linux()
        if not pm:
            logging.error("Nenhum gerenciador de pacotes Linux suportado foi encontrado.")
            return False

        opcoes = mapa_linux.get(nome_do_software)
        if not opcoes:
            logging.warning(f"'{nome_do_software}' não está disponível para instalação automática no Linux.")
            return False

        cmd = opcoes.get(pm) or opcoes.get("flatpak")
        if not cmd:
            logging.warning(f"{nome_do_software} não está disponível para instalação automática nesta distribuição.")
            return False

        if nome_do_software == "Microsoft Office":
            logging.info("No Linux, o equivalente instalado é o LibreOffice.")
        logging.info(f"Instalando {nome_do_software}...")
        env = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
        res = rodar(cmd, env=env, porcentagem_da_saida=True, detalhe_fixo=f"Instalando {nome_do_software}",
                    ao_ler_linha=lambda linha: logging.debug(f"[{nome_do_software}] {linha}"))
        if res.returncode == 0:
            logging.info(f"{nome_do_software} instalado com sucesso.")
            return True
        logging.debug(f"{pm} terminou com código {res.returncode} instalando {nome_do_software}.")
        logging.error(f"Não foi possível instalar {nome_do_software}.")
        return False

    @staticmethod
    def _criar_atalhos(nome_do_software):
        """Cria/remove atalhos da área de trabalho conforme o programa."""
        if not IS_WINDOWS or winshell is None:
            return
        config = CONFIGURACAO_DE_SOFTWARE.get(nome_do_software, {})
        try:
            desktop = winshell.desktop()
        except Exception as e:
            logging.warning(f"Não foi possível localizar a área de trabalho: {e}")
            return
        if config.get('sem_atalho'):
            atalho = os.path.join(desktop, f"{nome_do_software}.lnk")
            if os.path.exists(atalho):
                try:
                    os.remove(atalho)
                except OSError:
                    pass
        else:
            caminho = localizar_executavel(nome_do_software)
            if caminho:
                criar_atalho(nome_do_software, caminho, desktop)
        for sub in config.get('atalhos', []):
            caminho = localizar_executavel(sub)
            if caminho:
                criar_atalho(sub, caminho, desktop)

    @staticmethod
    def _via_chocolatey(nome_do_software, config):
        if not config.get('choco'):
            return None
        if not (os.path.exists(CAMINHO_CHOCOLATEY) or shutil.which("choco")):
            if not InstaladorSoftware.instalar_chocolatey():
                return False
        choco = CAMINHO_CHOCOLATEY if os.path.exists(CAMINHO_CHOCOLATEY) else "choco"
        comando = [choco, 'install', '-y', '--ignore-detected-reboot'] + config['choco']
        logging.debug(f"Instalando {nome_do_software} via Chocolatey...")
        progresso.atualizar(fracao=0.0, detalhe=f"Instalando {nome_do_software}")
        resultado = rodar(comando, porcentagem_da_saida=True, detalhe_fixo=f"Instalando {nome_do_software}",
                          ao_ler_linha=lambda linha: logging.debug(f"[{nome_do_software}] {linha}"))
        if resultado.returncode in CODIGOS_SUCESSO_INSTALACAO:
            if resultado.returncode != 0:
                logging.warning(f"{nome_do_software} instalado; o Windows pede reinicialização.")
            return True
        logging.debug(f"Chocolatey não conseguiu instalar {nome_do_software} (código {resultado.returncode}).")
        return False

    @staticmethod
    def _via_winget(nome_do_software, config):
        if not config.get('winget'):
            return None
        winget = _localizar_winget()
        if not winget:
            logging.debug("Winget não está disponível neste Windows.")
            return None
        logging.debug(f"Tentando instalar {nome_do_software} via Winget...")
        progresso.atualizar(fracao=0.0, detalhe=f"Instalando {nome_do_software}")
        resultado = rodar(
            [winget, 'install', '--id', config['winget'], '-e', '--silent',
             '--accept-package-agreements', '--accept-source-agreements', '--disable-interactivity'],
            porcentagem_da_saida=True, detalhe_fixo=f"Instalando {nome_do_software}",
            ao_ler_linha=lambda linha: logging.debug(f"[{nome_do_software}] {linha}"),
        )
        if resultado.returncode in CODIGOS_SUCESSO_INSTALACAO or localizar_executavel(nome_do_software):
            return True
        logging.debug(f"Winget não conseguiu instalar {nome_do_software} (código {resultado.returncode}).")
        return False

    @staticmethod
    def _via_download(nome_do_software, config):
        if not config.get('download'):
            return None
        url, tipo = config['download']
        extensao = ".msi" if tipo == "msi" else ".exe"
        destino = os.path.join(os.environ.get("TEMP", r"C:\Temp"), f"AutoTEC_{nome_do_software.replace(' ', '_')}{extensao}")
        logging.debug(f"Tentando instalar {nome_do_software} pelo instalador oficial...")
        if not baixar_arquivo(url, destino, f"instalador do {nome_do_software}"):
            return False
        if not verificar_assinatura_instalador(destino):
            try:
                os.remove(destino)
            except OSError:
                pass
            return False
        progresso.atualizar(fracao=None, detalhe=f"Instalando {nome_do_software}")
        if tipo == "msi":
            comando = ["msiexec.exe", "/i", destino, "/qn", "/norestart"]
        else:
            comando = [destino] + tipo.split(":", 1)[1].split()
        try:
            resultado = rodar(comando, capture_output=True, text=True, timeout=1800)
        finally:
            try:
                os.remove(destino)
            except OSError:
                pass
        return resultado.returncode in CODIGOS_SUCESSO_INSTALACAO or bool(localizar_executavel(nome_do_software))

    @staticmethod
    def instalar(nome_do_software, anunciado=False):
        # Verificação e downloads oficiais são concorrentes; instalação é protegida.
        with _trava_instalador, _trava_exe:
            controle.checar()
            return InstaladorSoftware._instalar_serial(nome_do_software, anunciado)

    @staticmethod
    def _instalar_serial(nome_do_software, anunciado=False):
        """Instala um programa. Retorna 'instalado', 'ja_instalado' ou 'falhou'."""
        if not IS_WINDOWS:
            return "instalado" if InstaladorSoftware.instalar_software_linux(nome_do_software) else "falhou"

        config = CONFIGURACAO_DE_SOFTWARE.get(nome_do_software)
        if not config:
            logging.error(f"Configuração para {nome_do_software} não encontrada.")
            return "falhou"

        if config.get('somente_atalho') or config.get('interno'):
            if localizar_executavel(nome_do_software):
                InstaladorSoftware._criar_atalhos(nome_do_software)
                logging.info(f"{nome_do_software}: atalho verificado.")
                return "ja_instalado"
            logging.warning(f"{nome_do_software} não foi encontrado neste computador.")
            return "falhou"

        if localizar_executavel(nome_do_software):
            logging.info(f"{nome_do_software} já está instalado.")
            InstaladorSoftware._criar_atalhos(nome_do_software)
            return "ja_instalado"

        if config.get('demorado'):
            print(f"{Fore.YELLOW}  » {nome_do_software} é grande (vários GB) e pode levar bastante tempo.{Style.RESET_ALL}")
        if not anunciado:
            logging.info(f"Instalando {nome_do_software}...")
        tentativas = []
        for metodo, rotulo in ((InstaladorSoftware._via_chocolatey, "Chocolatey"),
                               (InstaladorSoftware._via_winget, "Winget"),
                               (InstaladorSoftware._via_download, "download direto")):
            if tentativas:
                logging.debug(f"{nome_do_software}: tentando outro método ({rotulo}).")
            try:
                ok = metodo(nome_do_software, config)
            except subprocess.TimeoutExpired:
                ok = False
                logging.debug(f"Tempo esgotado instalando {nome_do_software} via {rotulo}.")
            except OSError as e:
                ok = False
                logging.debug(f"Erro instalando {nome_do_software} via {rotulo}: {e}")
            if ok is None:
                continue
            tentativas.append(rotulo)
            if ok:
                InstaladorSoftware._criar_atalhos(nome_do_software)
                logging.debug(f"{nome_do_software} instalado via {rotulo}.")
                logging.info(f"{nome_do_software} instalado com sucesso.")
                return "instalado"

        logging.debug(f"{nome_do_software}: tentado {', '.join(tentativas) or 'nenhum método disponível'}.")
        logging.error(f"Não foi possível instalar {nome_do_software}.")
        return "falhou"

    @staticmethod
    def instalar_software(nome_do_software):
        """Compatibilidade: retorna True se o programa ficou instalado."""
        return InstaladorSoftware.instalar(nome_do_software) in ("instalado", "ja_instalado")

    @staticmethod
    def remover_chocolatey():
        """Remove completamente o Chocolatey e seus arquivos residuais."""
        executar_comando(['choco', 'uninstall', 'chocolatey', '-y'], "Erro ao desinstalar o Chocolatey")
        pasta_choco = r"C:\ProgramData\chocolatey"
        if os.path.exists(pasta_choco):
            shutil.rmtree(pasta_choco, ignore_errors=True)
        chave_registro_choco = r"HKLM:\Software\Chocolatey"
        resultado = executar_comando(COMANDO_POWERSHELL + [f"Test-Path '{chave_registro_choco}'"], "Erro ao verificar o registro do Chocolatey")
        if resultado and resultado.stdout.strip().lower() == 'true':
            executar_comando(COMANDO_POWERSHELL + [f"Remove-Item -Path '{chave_registro_choco}' -Recurse -Force"], "Erro ao remover o registro do Chocolatey")

    @staticmethod
    def organizar_atalhos():
        """
        Deixa um único atalho por programa e organiza a área de trabalho:
        Lixeira em cima e, abaixo, Adobe, Edge, Chrome, Firefox, Word, Excel e
        PowerPoint (os demais ícones vêm depois). Apenas Windows.
        """
        if not IS_WINDOWS or winshell is None:
            return
        usuario = winshell.desktop()
        try:
            publica = winshell.desktop(common=True)
        except Exception:
            publica = usuario
        grupo_do_exe = {exe: nome for nome, exes, _ in GRUPOS_ATALHOS for exe in exes}

        # 1. Um atalho por programa (o mesmo programa pode ter vários nomes:
        #    "Adobe Acrobat" do instalador e "Adobe Acrobat Reader" do AutoTEC).
        candidatos = {}
        for pasta in dict.fromkeys([publica, usuario]):
            try:
                arquivos = os.listdir(pasta)
            except OSError:
                continue
            for arquivo in arquivos:
                if not arquivo.lower().endswith(".lnk"):
                    continue
                caminho = os.path.join(pasta, arquivo)
                try:
                    atalho = winshell.shortcut(caminho)
                    alvo = os.path.expandvars(atalho.path or "")
                    argumentos = (atalho.arguments or "").strip()
                except Exception as exc:
                    logging.debug(f"Não foi possível ler o atalho {caminho}: {exc}")
                    continue
                nome = grupo_do_exe.get(os.path.basename(alvo).lower()) if alvo else None
                if not nome or argumentos:
                    continue
                prioridade = (not os.path.exists(alvo), pasta != publica,
                              arquivo[:-4].casefold() != nome.casefold(), arquivo.casefold())
                candidatos.setdefault(nome, []).append((prioridade, caminho))
        mantidos = {}
        for nome, lista in candidatos.items():
            lista.sort()
            mantidos[nome] = lista[0][1]
            for _, caminho in lista[1:]:
                try:
                    os.remove(caminho)
                    logging.debug(f"Atalho duplicado removido: {caminho}")
                except OSError as exc:
                    logging.debug(f"Não foi possível remover {caminho}: {exc}")

        # 2. Cria os atalhos que faltam (programas instalados sem atalho).
        for nome, _exes, criar in GRUPOS_ATALHOS:
            if nome in mantidos or not criar:
                continue
            executavel = localizar_executavel(nome)
            if executavel:
                criar_atalho(nome, executavel, usuario)
                destino = os.path.join(usuario, f"{nome}.lnk")
                if os.path.exists(destino):
                    mantidos[nome] = destino

        # 3. Posiciona os ícones na ordem pedida.
        ordem = [LIXEIRA_AREA_DE_TRABALHO] + [mantidos[n] for n, _, _ in GRUPOS_ATALHOS if n in mantidos]
        with tempfile.TemporaryDirectory(prefix="autotec_atalhos_") as pasta:
            script = os.path.join(pasta, "organizar.ps1")
            with open(script, "w", encoding="utf-8-sig") as f:
                f.write(SCRIPT_ORGANIZAR_AREA_DE_TRABALHO)
            env = dict(os.environ, AUTOTEC_ORDEM="|".join(ordem))
            try:
                res = rodar(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                             "-File", script], capture_output=True, text=True, timeout=180, env=env)
                if res.returncode != 0:
                    logging.debug(f"Organização dos ícones: {(res.stderr or res.stdout).strip()[-500:]}")
            except (OSError, subprocess.TimeoutExpired) as exc:
                logging.debug(f"Não foi possível posicionar os ícones: {exc}")


# Atalhos da área de trabalho, na ordem em que ficam (abaixo da Lixeira):
#   (nome, executáveis que identificam o programa, cria o atalho se faltar)
GRUPOS_ATALHOS = [
    ("Adobe Acrobat Reader", ("acrord32.exe", "acrobat.exe"), True),
    ("Microsoft Edge", ("msedge.exe",), True),
    ("Google Chrome", ("chrome.exe",), True),
    ("Mozilla Firefox", ("firefox.exe",), True),
    ("Word", ("winword.exe",), True),
    ("Excel", ("excel.exe",), True),
    ("PowerPoint", ("powerpnt.exe",), True),
    ("VLC Media Player", ("vlc.exe",), True),
]
LIXEIRA_AREA_DE_TRABALHO = "::{645FF040-5081-101B-9F08-00AA002F954E}"

# Mostra a Lixeira e posiciona os ícones da área de trabalho (IFolderView do
# Explorer). Recebe a ordem em AUTOTEC_ORDEM (caminhos separados por "|").
SCRIPT_ORGANIZAR_AREA_DE_TRABALHO = r'''function Organizar-AreaDeTrabalho([string[]]$Ordem) {
    # Mostra a Lixeira na área de trabalho e posiciona os ícones na ordem pedida
    # (coluna da esquerda, de cima para baixo); os demais ícones vêm em seguida.
    $chave = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\HideDesktopIcons\NewStartPanel'
    try {
        if (-not (Test-Path -LiteralPath $chave)) { New-Item -Path $chave -Force | Out-Null }
        Set-ItemProperty -LiteralPath $chave -Name '{645FF040-5081-101B-9F08-00AA002F954E}' -Value 0 -Type DWord -Force
    } catch { }
    if (-not ('AutoTEC.AreaDeTrabalho' -as [type])) {
        Add-Type -ErrorAction Stop -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

namespace AutoTEC {
    [StructLayout(LayoutKind.Sequential)] public struct Ponto { public int X; public int Y; }
    [StructLayout(LayoutKind.Sequential)] public struct Retangulo { public int Left; public int Top; public int Right; public int Bottom; }

    [ComImport, Guid("85CB6900-4D95-11CF-960C-0080C7F4EE85"), InterfaceType(ComInterfaceType.InterfaceIsDual)]
    interface IShellWindows {
        void a1(); void a2(); void a3(); void a4(); void a5(); void a6(); void a7(); void a8();
        [return: MarshalAs(UnmanagedType.IDispatch)]
        object FindWindowSW([MarshalAs(UnmanagedType.Struct)] ref object local, [MarshalAs(UnmanagedType.Struct)] ref object raiz,
                            int classe, out int hwnd, int opcoes);
    }

    [ComImport, Guid("6D5140C1-7436-11CE-8034-00AA006009FA"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IProvedorServico {
        [return: MarshalAs(UnmanagedType.IUnknown)] object QueryService(ref Guid servico, ref Guid riid);
    }

    [ComImport, Guid("000214E2-0000-0000-C000-000000000046"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IShellBrowser {
        void b1(); void b2(); void b3(); void b4(); void b5(); void b6(); void b7(); void b8(); void b9(); void b10(); void b11(); void b12();
        void QueryActiveShellView([MarshalAs(UnmanagedType.IUnknown)] out object visao);
    }

    [ComImport, Guid("1af3a467-214f-4298-908e-06b03e0b39f9"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IFolderView2 {
        void GetCurrentViewMode(out uint modo);
        void SetCurrentViewMode(uint modo);
        void GetFolder(ref Guid riid, [MarshalAs(UnmanagedType.IUnknown)] out object pasta);
        void Item(int indice, out IntPtr pidl);
        void ItemCount(uint flags, out int total);
        void Items(uint flags, ref Guid riid, [MarshalAs(UnmanagedType.IUnknown)] out object itens);
        void GetSelectionMarkedItem(out int item);
        void GetFocusedItem(out int item);
        void GetItemPosition(IntPtr pidl, out Ponto ponto);
        void GetSpacing(ref Ponto ponto);
        void GetDefaultSpacing(out Ponto ponto);
        [PreserveSig] int GetAutoArrange();
        void SelectItem(int item, uint flags);
        void SelectAndPositionItems(uint quantidade, [MarshalAs(UnmanagedType.LPArray)] IntPtr[] pidls,
                                    [MarshalAs(UnmanagedType.LPArray)] Ponto[] pontos, uint flags);
        void c1(); void c2(); void c3(); void c4(); void c5(); void c6(); void c7();
        void SetCurrentFolderFlags(uint mascara, uint flags);
        void GetCurrentFolderFlags(out uint flags);
    }

    public static class AreaDeTrabalho {
        [DllImport("shell32.dll")] static extern int SHGetNameFromIDList(IntPtr pidl, uint sigdn, out IntPtr nome);
        [DllImport("shell32.dll")] static extern void SHChangeNotify(int evento, uint flags, IntPtr a, IntPtr b);
        [DllImport("user32.dll")] static extern bool SystemParametersInfo(uint acao, uint param, ref Retangulo area, uint ini);
        [DllImport("user32.dll")] static extern bool SetProcessDPIAware();

        class Icone { public IntPtr Pidl; public string Nome; public Ponto Posicao; }

        public static void Atualizar() { SHChangeNotify(0x08000000, 0, IntPtr.Zero, IntPtr.Zero); }

        static IFolderView2 Visao() {
            var janelas = (IShellWindows)Activator.CreateInstance(Type.GetTypeFromCLSID(new Guid("9BA05972-F6A8-11CF-A442-00A0C90A8F39")));
            object local = 0, raiz = null; int hwnd;
            var provedor = (IProvedorServico)janelas.FindWindowSW(ref local, ref raiz, 8, out hwnd, 1);
            Guid sid = new Guid("4C96BE40-915C-11CF-99D3-00AA004AE837"), iid = new Guid("000214E2-0000-0000-C000-000000000046");
            var navegador = (IShellBrowser)provedor.QueryService(ref sid, ref iid);
            object visao; navegador.QueryActiveShellView(out visao);
            return (IFolderView2)visao;
        }

        // Retorna quantos itens de "ordem" ainda não apareceram na área de trabalho.
        public static int Organizar(string[] ordem) {
            try { SetProcessDPIAware(); } catch { }
            var visao = Visao();
            uint flags; visao.GetCurrentFolderFlags(out flags);
            if ((flags & 1) != 0) visao.SetCurrentFolderFlags(1, 0); // desliga "Organizar ícones automaticamente"

            int total; visao.ItemCount(2, out total);
            var icones = new List<Icone>();
            try {
                for (int i = 0; i < total; i++) {
                    var icone = new Icone(); visao.Item(i, out icone.Pidl);
                    IntPtr nome; icone.Nome = "";
                    if (SHGetNameFromIDList(icone.Pidl, 0x80028000, out nome) == 0) { icone.Nome = Marshal.PtrToStringUni(nome); Marshal.FreeCoTaskMem(nome); }
                    visao.GetItemPosition(icone.Pidl, out icone.Posicao);
                    icones.Add(icone);
                }
                if (icones.Count == 0) return ordem.Length;

                var espaco = new Ponto(); visao.GetSpacing(ref espaco);
                if (espaco.X <= 0 || espaco.Y <= 0) { espaco.X = 75; espaco.Y = 100; }
                var origem = new Ponto { X = int.MaxValue, Y = int.MaxValue };
                foreach (var ic in icones) { origem.X = Math.Min(origem.X, ic.Posicao.X); origem.Y = Math.Min(origem.Y, ic.Posicao.Y); }
                var area = new Retangulo();
                int linhas = SystemParametersInfo(0x30, 0, ref area, 0) ? Math.Max(1, (area.Bottom - area.Top - origem.Y) / espaco.Y) : 8;

                var final = new List<Icone>(); int faltando = 0;
                foreach (var nome in ordem) {
                    var achado = icones.Find(ic => !final.Contains(ic) && string.Equals(ic.Nome, nome, StringComparison.OrdinalIgnoreCase));
                    if (achado != null) final.Add(achado); else faltando++;
                }
                var resto = icones.FindAll(ic => !final.Contains(ic));
                resto.Sort((a, b) => {
                    int ca = (a.Posicao.X - origem.X + espaco.X / 2) / espaco.X, cb = (b.Posicao.X - origem.X + espaco.X / 2) / espaco.X;
                    return ca != cb ? ca.CompareTo(cb) : a.Posicao.Y.CompareTo(b.Posicao.Y);
                });
                final.AddRange(resto);

                var pidls = new IntPtr[final.Count]; var pontos = new Ponto[final.Count];
                for (int i = 0; i < final.Count; i++) {
                    pidls[i] = final[i].Pidl;
                    pontos[i] = new Ponto { X = origem.X + (i / linhas) * espaco.X, Y = origem.Y + (i % linhas) * espaco.Y };
                }
                visao.SelectAndPositionItems((uint)final.Count, pidls, pontos, 0x80);
                return faltando;
            } finally {
                foreach (var ic in icones) Marshal.FreeCoTaskMem(ic.Pidl);
            }
        }
    }
}
'@
    }
    [AutoTEC.AreaDeTrabalho]::Atualizar()
    for ($tentativa = 0; $tentativa -lt 10; $tentativa++) {
        Start-Sleep -Milliseconds 700
        if ([AutoTEC.AreaDeTrabalho]::Organizar($Ordem) -eq 0) { break }
    }
}

Organizar-AreaDeTrabalho ($env:AUTOTEC_ORDEM -split '\|')
'''


def verificar_assinatura_instalador(caminho):
    """Não executar um download direto sem assinatura Authenticode válida."""
    caminho_ps = caminho.replace("'", "''")
    comando = f"(Get-AuthenticodeSignature -LiteralPath '{caminho_ps}').Status.ToString()"
    res = rodar(COMANDO_POWERSHELL + [comando], capture_output=True, text=True, timeout=60)
    ok = res.returncode == 0 and res.stdout.strip() == 'Valid'
    if not ok:
        logging.warning('Assinatura do instalador não confirmada; usando gerenciador de pacotes.')
    return ok


def instalar_softwares(lista=None):
    """
    Instala uma lista de programas, um por etapa (cada um pode ser pulado).
    Mostra um resumo no final. Retorna o dicionário {programa: resultado}.
    """
    lista = list(lista or SOFTWARES_INSTALAVEIS)
    total = len(lista)
    resultados = {}

    if IS_WINDOWS:
        precisa_choco = any(CONFIGURACAO_DE_SOFTWARE.get(n, {}).get('choco') and not localizar_executavel(n) for n in lista)
        if precisa_choco and not (os.path.exists(CAMINHO_CHOCOLATEY) or shutil.which("choco")):
            with etapa("Preparando o instalador de programas"):
                InstaladorSoftware.verificar_instalacao_do_chocolatey()

    def instalar_um(nome):
        config = CONFIGURACAO_DE_SOFTWARE.get(nome, {})
        # Download direto oficial, quando disponível, antes de entrar na fila MSI.
        if IS_WINDOWS and config.get('download') and not localizar_executavel(nome):
            logging.info(f"Instalando {nome}...")
            url, tipo = config['download']
            with tempfile.TemporaryDirectory(prefix="autotec_instalador_") as pasta:
                destino = os.path.join(pasta, "setup.msi" if tipo == "msi" else "setup.exe")
                if baixar_arquivo(url, destino, nome) and verificar_assinatura_instalador(destino):
                    # Somente o instalador EXE independente do Firefox é
                    # elegível para sobreposição com o MSI oficial do Chrome.
                    trava = _trava_exe if nome == 'Mozilla Firefox' and tipo.startswith('exe:') else _trava_instalador
                    with trava:
                        controle.checar()
                        comando = (["msiexec.exe", "/i", destino, "/qn", "/norestart"]
                                   if tipo == "msi" else [destino] + tipo.split(":", 1)[1].split())
                        try:
                            res = rodar(comando, capture_output=True, text=True, timeout=1800)
                            # MSI ocupado: aguardar, sem iniciar fallback concorrente.
                            for _ in range(12):
                                if res.returncode != 1618:
                                    break
                                aguardar(5)
                                res = rodar(comando, capture_output=True, text=True, timeout=1800)
                            if res.returncode in CODIGOS_SUCESSO_INSTALACAO or localizar_executavel(nome):
                                InstaladorSoftware._criar_atalhos(nome)
                                logging.info(f"{nome} instalado com sucesso.")
                                return "instalado"
                        except (OSError, subprocess.TimeoutExpired):
                            logging.debug(f"{nome}: instalação direta falhou; tentando gerenciador.")
            return InstaladorSoftware.instalar(nome, anunciado=True)
        return InstaladorSoftware.instalar(nome)

    respostas = executar_paralelo({nome: lambda nome=nome: instalar_um(nome) for nome in lista},
                                  limite(_perfil_execucao))
    resultados = {nome: (respostas.get(nome) if respostas.get(nome) in
                  ("instalado", "ja_instalado", "pulado") else "falhou") for nome in lista}

    if IS_WINDOWS:
        try:
            InstaladorSoftware.organizar_atalhos()
        except Exception as e:
            logging.warning(f"Não foi possível organizar os atalhos: {e}")

    contagem = {chave: sum(1 for v in resultados.values() if v == chave)
                for chave in ("instalado", "ja_instalado", "falhou", "pulado")}
    print(f"\n{Fore.LIGHTBLUE_EX}Resumo da instalação:{Style.RESET_ALL} "
          f"{Fore.GREEN}{contagem['instalado']} instalado(s){Style.RESET_ALL}, "
          f"{Fore.GREEN}{contagem['ja_instalado']} já instalado(s){Style.RESET_ALL}, "
          f"{Fore.RED}{contagem['falhou']} com falha{Style.RESET_ALL}, "
          f"{Fore.YELLOW}{contagem['pulado']} pulado(s){Style.RESET_ALL}")
    for nome, res in resultados.items():
        if res == "falhou":
            print(f"{Fore.RED}  ✗ {nome}: não instalado (veja as mensagens acima){Style.RESET_ALL}")
    return resultados

# Script PowerShell do Windows Update. Fala com o Python por linhas
# "@@AUTOTEC|TIPO|campo|..." para a barra de progresso andar de verdade.
SCRIPT_WINDOWS_UPDATE = r'''
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}

function Emitir([string]$Tipo, [object[]]$Campos) {
    $limpos = @($Campos | ForEach-Object { ("$_" -replace '[\r\n|]', ' ').Trim() })
    [Console]::Out.WriteLine("@@AUTOTEC|$Tipo|" + ($limpos -join '|'))
    [Console]::Out.Flush()
}

try {
    # Optional updates: apply only on a supported, locally managed Windows edition.
    try {
        $key = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate'
        $os = Get-CimInstance Win32_OperatingSystem
        $computer = Get-CimInstance Win32_ComputerSystem
        $join = (& dsregcmd.exe /status | Out-String)
        $local = (-not $computer.PartOfDomain) -and ($join -match 'AzureAdJoined\s*:\s*NO') -and ($join -match 'DomainJoined\s*:\s*NO') -and ($join -notmatch '(EnterpriseJoined|WorkplaceJoined)\s*:\s*YES')
        $enrollments = @(Get-ChildItem 'HKLM:\SOFTWARE\Microsoft\Enrollments' -ErrorAction SilentlyContinue | Where-Object { (Get-ItemProperty -LiteralPath $_.PSPath -ErrorAction SilentlyContinue).ProviderID })
        $existing = Get-ItemProperty -LiteralPath $key -ErrorAction SilentlyContinue
        $supported = ([int]$os.BuildNumber -ge 19045) -and ($os.Caption -match 'Pro|Enterprise|Education|IoT')
        if ($local -and $enrollments.Count -eq 0 -and $supported -and $null -eq $existing.SetAllowOptionalContent -and $null -eq $existing.AllowOptionalContent -and $null -eq $existing.WUServer) {
            New-Item -Path $key -Force | Out-Null
            New-ItemProperty -LiteralPath $key -Name SetAllowOptionalContent -PropertyType DWord -Value 2 -Force | Out-Null
            Emitir 'POLITICA' @('Atualizacoes opcionais habilitadas localmente')
        } else {
            Emitir 'POLITICA' @('Politica existente preservada; buscando opcionais oferecidos')
        }
    } catch {
        Emitir 'POLITICA' @('Politica nao alterada; buscando opcionais oferecidos')
    }
    $sessao = New-Object -ComObject Microsoft.Update.Session
    try { $sessao.ClientApplicationID = 'AutoTEC Plus' } catch {}
    $buscador = $sessao.CreateUpdateSearcher()

    Emitir 'FASE' @('buscando')
    $busca = $buscador.Search("(IsInstalled=0 and IsHidden=0 and Type='Software') or (IsInstalled=0 and IsHidden=0 and Type='Driver') or (IsInstalled=0 and IsHidden=0 and BrowseOnly=1)")

    $lista = @()
    foreach ($u in $busca.Updates) {
        if ($u.InstallationBehavior.CanRequestUserInput) {
            Emitir 'IGNORADA' @($u.Title)
            continue
        }
        $lista += $u
    }
    $total = $lista.Count
    Emitir 'TOTAL' @($total)
    if ($total -eq 0) { Emitir 'FIM' @(0, 0, 0); exit 0 }

    $i = 0; $falhas = 0; $reiniciar = $false
    # Baixar antes de aguardar a fila de instalação de aplicativos.
    $downloads = New-Object -ComObject Microsoft.Update.UpdateColl
    foreach ($u in $lista) {
        if (-not $u.EulaAccepted) { try { $u.AcceptEula() } catch {} }
        if (-not $u.IsDownloaded) { [void]$downloads.Add($u) }
    }
    if ($downloads.Count -gt 0) {
        Emitir 'FASE' @('baixando')
        $baixador = $sessao.CreateUpdateDownloader()
        $baixador.Updates = $downloads
        try { [void]$baixador.Download() } catch { Emitir 'IGNORADA' @('Download em lote: tentando individualmente') }
    }
    if ($env:AUTOTEC_UPDATE_GATE) {
        Emitir 'FASE' @('aguardando')
        while (-not (Test-Path -LiteralPath $env:AUTOTEC_UPDATE_GATE)) { Start-Sleep -Seconds 1 }
    }
    foreach ($u in $lista) {
        $i++
        $titulo = $u.Title
        $mb = [math]::Round(([double]$u.MaxDownloadSize / 1MB), 1)
        try {
            if (-not $u.EulaAccepted) { try { $u.AcceptEula() } catch {} }
            $colecao = New-Object -ComObject Microsoft.Update.UpdateColl
            [void]$colecao.Add($u)

            if (-not $u.IsDownloaded) {
                Emitir 'ITEM' @($i, $total, 'baixando', $titulo, $mb)
                $baixador = $sessao.CreateUpdateDownloader()
                $baixador.Updates = $colecao
                $r = $baixador.Download()
                Emitir 'RESULTADO' @($i, 'download', [int]$r.ResultCode, ('0x{0:X8}' -f $r.HResult))
                if ($r.ResultCode -ne 2 -and $r.ResultCode -ne 3) { $falhas++; continue }
            }

            Emitir 'ITEM' @($i, $total, 'instalando', $titulo, $mb)
            $instalador = $sessao.CreateUpdateInstaller()
            try { $instalador.ForceQuiet = $true } catch {}
            $instalador.Updates = $colecao
            $r = $instalador.Install()
            Emitir 'RESULTADO' @($i, 'instalacao', [int]$r.ResultCode, ('0x{0:X8}' -f $r.HResult))
            if ($r.RebootRequired) { $reiniciar = $true; Emitir 'REINICIAR' @($i) }
            if ($r.ResultCode -ne 2 -and $r.ResultCode -ne 3) { $falhas++ }
        } catch {
            $falhas++
            Emitir 'RESULTADO' @($i, 'instalacao', 4, ('0x{0:X8}' -f $_.Exception.HResult))
        }
    }
    Emitir 'FIM' @($total, $falhas, [int]$reiniciar)
    exit 0
} catch {
    Emitir 'ERRO' @($_.Exception.Message, ('0x{0:X8}' -f $_.Exception.HResult))
    exit 1
}
'''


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

            logging.debug(f"Sistema: {sistema} {release} | Versão: {versao} | Edição: {edicao}")

            print(f"{Fore.CYAN}📟 Sistema Operacional:{Style.RESET_ALL}")
            print(f"   • Sistema: {sistema} {release}")
            print(f"   • Versão: {versao}")
            print(f"   • Edição: {edicao}")
            print()

        except Exception as e:
            logging.debug(f"Erro ao verificar versão do Windows: {e}")
            print(f"{Fore.YELLOW}⚠ Não foi possível verificar detalhes do sistema{Style.RESET_ALL}")

    @staticmethod
    def verificar_status_rede():
        """Verifica se a conexão com a internet está funcionando (sites HTTPS)."""
        texto = "Verificando conexão com a internet..."
        progresso.atualizar(detalhe=texto)
        sites_teste = ['https://www.google.com', 'https://www.microsoft.com', 'https://www.github.com']
        conectado = False
        for site in sites_teste:
            try:
                if requests is not None:
                    status = requests.get(site, timeout=5).status_code
                else:
                    import urllib.request
                    with urllib.request.urlopen(site, timeout=5) as resposta:
                        status = resposta.status
                if status < 500:
                    logging.debug(f"Conexão com a internet confirmada ({site}).")
                    conectado = True
                    break
            except Exception as e:
                logging.debug(f"Sem resposta de {site}: {e}")
        marca = f"{Fore.GREEN}✓" if conectado else f"{Fore.RED}✗"
        print(f"{Fore.LIGHTBLUE_EX}  • {texto}{Style.RESET_ALL} {marca}{Style.RESET_ALL}")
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
            rodar(comando_sageset, shell=True)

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
            resultado_status = rodar(comando_status_simples, capture_output=True, text=True)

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
                resultado_starttype = rodar(comando_starttype, capture_output=True, text=True)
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
            resultado_sc = rodar(cmd_sc_query, capture_output=True, text=True)

            if resultado_sc.returncode == 0:
                saida = resultado_sc.stdout

                # Extrair status
                match_status = re.search(r'STATE\s+:\s+\d+\s+(\w+)', saida)
                status = match_status.group(1) if match_status else "Unknown"

                # Verificar tipo de inicialização via SC
                cmd_sc_qc = ["sc", "qc", "wuauserv"]
                resultado_sc_qc = rodar(cmd_sc_qc, capture_output=True, text=True)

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
            resultado = rodar(cmd_service_exists, capture_output=True, text=True)
            if resultado.returncode == 0:
                return {
                    'Status': 'Unknown',
                    'StartType': 'Unknown',
                    'DisplayName': 'Windows Update'
                }
        except Exception:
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

        aguardar(2)  # Aguardar para garantir que os serviços parem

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
        aguardar(3)  # Aguardar para estabilizar os serviços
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
        aguardar(3)  # Dar tempo para o serviço iniciar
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
    def instalar_atualizacoes_windows_update(gate=None):
        """
        Procura, baixa e instala as atualizações pela API nativa do Windows Update
        (a mesma que o PSWindowsUpdate usa por baixo), uma por vez, mostrando o
        progresso de cada uma. Retorna (sucesso, precisa_reiniciar).
        """
        caminho_script = os.path.join(tempfile.gettempdir(), "autotec_windows_update.ps1")
        with open(caminho_script, "w", encoding="utf-8-sig") as f:  # BOM: o PowerShell 5.1 lê acentos certo
            f.write(SCRIPT_WINDOWS_UPDATE)

        est = {"total": None, "i": 0, "fase": "iniciando", "titulo": "", "mb": "",
               "inicio_fase": time.monotonic(), "instaladas": 0, "falhas": 0,
               "reiniciar": False, "erro": None, "fim": False, "avisou_demora": False}
        nomes_fase = {"buscando": "Procurando atualizações", "baixando": "Baixando", "instalando": "Instalando"}

        def mudar_fase(fase):
            est["fase"] = fase
            est["inicio_fase"] = time.monotonic()
            est["avisou_demora"] = False

        def ao_ler_linha(linha):
            linha = linha.lstrip("\ufeff")  # BOM do UTF-8 no começo da saída do PowerShell
            if not linha.startswith("@@AUTOTEC|"):
                logging.info(linha.strip())
                return
            partes = linha.strip().split("|")
            tipo, campos = partes[1], partes[2:]
            if tipo == "FASE" and campos and campos[0] == "buscando":
                mudar_fase("buscando")
                print(f"{Fore.LIGHTBLUE_EX}» Procurando atualizações disponíveis (pode levar alguns minutos)...{Style.RESET_ALL}")
                progresso.atualizar(fracao=None, detalhe="Procurando atualizações")
            elif tipo == "FASE" and campos and campos[0] == "baixando":
                mudar_fase('baixando')
                progresso.atualizar(detalhe='Baixando atualizações em lote')
            elif tipo == 'FASE' and campos and campos[0] == 'aguardando':
                mudar_fase('aguardando')
                progresso.atualizar(detalhe='Aguardando a conclusão dos instaladores')
            elif tipo == "POLITICA":
                logging.info(" ".join(campos))
            elif tipo == "IGNORADA":
                logging.warning(f"Atualização ignorada (precisa de interação manual): {campos[0] if campos else ''}")
            elif tipo == "TOTAL":
                est["total"] = int(campos[0]) if campos and campos[0].isdigit() else 0
                if est["total"] == 0:
                    print(f"{Fore.GREEN}✓ Nenhuma atualização pendente. O Windows já está atualizado.{Style.RESET_ALL}")
                    progresso.atualizar(fracao=1.0, detalhe="Nada a instalar")
                else:
                    print(f"{Fore.LIGHTBLUE_EX}» {est['total']} atualização(ões) encontrada(s).{Style.RESET_ALL}")
            elif tipo == "ITEM" and len(campos) >= 5:
                est["i"] = int(campos[0]); est["total"] = int(campos[1])
                est["titulo"], est["mb"] = campos[3], campos[4]
                mudar_fase(campos[2])
                n, i = est["total"], est["i"]
                if campos[2] == "baixando":
                    print(f"{Fore.CYAN}↓ [{i}/{n}] Baixando: {est['titulo']} ({est['mb']} MB){Style.RESET_ALL}")
                    progresso.atualizar(fracao=(i - 1) / n)
                else:
                    print(f"{Fore.CYAN}► [{i}/{n}] Instalando: {est['titulo']}{Style.RESET_ALL}")
                    progresso.atualizar(fracao=(i - 1 + 0.6) / n)
            elif tipo == "RESULTADO" and len(campos) >= 4:
                i, operacao, codigo, hresult = int(campos[0]), campos[1], campos[2], campos[3]
                n = est["total"] or 1
                if codigo in ("2", "3"):
                    if operacao == "instalacao":
                        est["instaladas"] += 1
                        print(f"{Fore.GREEN}✓ [{i}/{n}] Instalada{' (com avisos)' if codigo == '3' else ''}.{Style.RESET_ALL}")
                        progresso.atualizar(fracao=i / n)
                else:
                    est["falhas"] += 1
                    acao_txt = "baixar" if operacao == "download" else "instalar"
                    print(f"{Fore.RED}✗ [{i}/{n}] Não foi possível {acao_txt} (resultado {codigo}, código {hresult}).{Style.RESET_ALL}")
                    progresso.atualizar(fracao=i / n)
            elif tipo == "REINICIAR":
                est["reiniciar"] = True
            elif tipo == "FIM":
                est["fim"] = True
                if len(campos) >= 3 and campos[2] == "1":
                    est["reiniciar"] = True
            elif tipo == "ERRO":
                est["erro"] = " ".join(campos)

        def ao_aguardar():
            # A API do Windows Update não dá porcentagem dentro de cada download/
            # instalação: mostra em que atualização está e há quanto tempo.
            if est["fase"] not in nomes_fase:
                return
            tempo = time.monotonic() - est["inicio_fase"]
            mm, ss = divmod(int(tempo), 60)
            if est["fase"] == "buscando":
                detalhe = f"Procurando atualizações • {mm:02d}:{ss:02d}"
            else:
                detalhe = f"{nomes_fase[est['fase']]} {est['i']}/{est['total']} ({est['mb']} MB) • {mm:02d}:{ss:02d}"
            progresso.atualizar(detalhe=detalhe)
            if tempo > 900 and not est["avisou_demora"]:
                est["avisou_demora"] = True
                logging.warning(f"{nomes_fase[est['fase']]} está demorando mais de 15 minutos. "
                                "Se quiser, use 'Pular' para seguir sem esta etapa.")

        logging.info("Usando a API nativa do Windows Update...")
        try:
            resultado = rodar(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                 "-File", caminho_script],
                env=dict(os.environ, AUTOTEC_UPDATE_GATE=gate or ""),
                ao_ler_linha=ao_ler_linha, ao_aguardar=ao_aguardar,
            )
        except OSError as e:
            logging.error(f"Não foi possível iniciar o PowerShell: {e}")
            return False, False
        finally:
            try:
                os.remove(caminho_script)
            except OSError:
                pass

        if est["erro"] or resultado.returncode != 0:
            logging.error(f"O Windows Update retornou erro: {est['erro'] or f'código {resultado.returncode}'}")
            return False, est["reiniciar"]

        total = est["total"] or 0
        if total:
            cor = Fore.GREEN if not est["falhas"] else Fore.YELLOW
            print(f"{cor}Resumo do Windows Update: {est['instaladas']} de {total} instalada(s), {est['falhas']} com falha.{Style.RESET_ALL}")
        if est["reiniciar"]:
            print(f"{Fore.YELLOW}⚠ Reinicie o computador para concluir a instalação das atualizações.{Style.RESET_ALL}")
        return est["fim"] and est["falhas"] == 0, est["reiniciar"]

    @staticmethod
    def verificar_e_instalar_atualizacoes_windows_nativo():
        """Plano B: pede ao próprio Windows para procurar/baixar/instalar em segundo plano."""
        logging.info("Plano B: acionando o Windows Update do próprio sistema (UsoClient)...")
        usoclient = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "UsoClient.exe")
        try:
            if os.path.exists(usoclient):
                for comando in ("StartScan", "StartDownload", "StartInstall"):
                    progresso.atualizar(detalhe=f"UsoClient {comando}")
                    rodar([usoclient, comando], capture_output=True, timeout=180)
                    aguardar(2)
            else:
                rodar(["wuauclt.exe", "/detectnow", "/updatenow"], capture_output=True, timeout=120)
            rodar(["explorer.exe", "ms-settings:windowsupdate"], capture_output=True, timeout=30)
            logging.info("O Windows Update vai continuar em segundo plano; a tela do Windows Update foi aberta para acompanhar.")
            return True, True
        except (subprocess.TimeoutExpired, OSError) as e:
            logging.error(f"Erro ao acionar o Windows Update nativo: {e}")
            return False, False

    @staticmethod
    def verificar_e_instalar_atualizacoes(gate=None, disco_verificado=False, preparado=False):
        """Prepara o Windows Update e instala as atualizações, com progresso. Retorna True/False."""
        logging.info("Iniciando processo de verificação e instalação de atualizações do Windows...")
        resultado = {"ok": False}

        with etapa("Preparando o Windows Update", 1, 2):
            if not preparado:
                configurar_politica_execucao()
            if not disco_verificado and not ConfiguradorWindows.verificar_espaco_disco():
                logging.warning("Espaço em disco insuficiente para atualizações mesmo após tentativa de limpeza.")
                if not ConfiguradorWindows.mostrar_dialogo_espaco_insuficiente():
                    logging.info("Atualização cancelada por falta de espaço em disco.")
                    return False
            if not ConfiguradorWindows.verificar_status_rede():
                logging.warning("Sem conexão com a internet: as atualizações podem falhar.")
            if not preparado and not ConfiguradorWindows.ativar_servico_windows_update():
                logging.error("Não foi possível ativar o serviço Windows Update. Tentando mesmo assim...")

        with etapa("Baixando e instalando atualizações", 2, 2):
            ok, _ = ConfiguradorWindows.instalar_atualizacoes_windows_update(gate)
            if not ok:
                logging.warning('Windows Update não confirmou a conclusão; execute novamente. Não será iniciado um fallback em segundo plano.')
            resultado["ok"] = ok
        return resultado["ok"]

    @staticmethod
    def mostrar_dialogo_espaco_insuficiente():
        """Pergunta (no terminal ou numa janela da interface) se continua mesmo com pouco espaço."""
        return perguntar_sim_nao(
            "⚠ Pouco espaço em disco (recomendado: pelo menos 2 GB livres). Deseja continuar mesmo assim?",
            padrao=False,
        )

    @staticmethod
    def desativar_servicos_do_windows():
        """Ajusta SysMain sem desativar o Windows Update."""
        servicos = {
            "SysMain": "Serviço SysMain (Superfetch)"
        }

        for nome_servico, descricao_servico in servicos.items():
            logging.debug(f"Desativando {descricao_servico}...")
            print(f"{Fore.LIGHTBLUE_EX}  • Desativando {descricao_servico}...{Style.RESET_ALL}", end="", flush=True)

            comando_parar = COMANDO_POWERSHELL + [f"Stop-Service -Name {nome_servico} -Force; Set-Service -Name {nome_servico} -StartupType Disabled"]
            resultado = executar_e_logar(comando_parar, f"Erro ao desativar o {descricao_servico}")

            if resultado and resultado.returncode == 0:
                print(f"\r{Fore.LIGHTBLUE_EX}  • Desativando {descricao_servico}...{Style.RESET_ALL} {Fore.GREEN}✓ Desativado com sucesso{Style.RESET_ALL}")
                logging.debug(f"{descricao_servico} foi desativado com sucesso.")
            else:
                print(f"\r{Fore.LIGHTBLUE_EX}  • Desativando {descricao_servico}...{Style.RESET_ALL} {Fore.RED}✗ Falha na desativação{Style.RESET_ALL}")
                logging.debug(f"Falha ao desativar {descricao_servico}")

            aguardar(0.3)  # Pequena pausa para melhor visualização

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
            # Obter DPI da tela (direto do Windows; o .exe não leva mais o tkinter)
            user32 = ctypes.windll.user32
            try:
                dpi = float(user32.GetDpiForSystem())
            except AttributeError:  # Windows anterior ao 10 (1607)
                hdc = user32.GetDC(0)
                dpi = float(ctypes.windll.gdi32.GetDeviceCaps(hdc, 88))  # LOGPIXELSX
                user32.ReleaseDC(0, hdc)
            if dpi <= 0:
                raise ValueError("DPI inválido")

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
            logging.debug("Abrindo janela de Opções de Desempenho...")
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
            from pywinauto import Application
            app = Application().start('SystemPropertiesPerformance.exe')

            # Aguardar mais tempo para o carregamento
            timeout_inicial = 5 if largura_tela > 1920 else 3
            aguardar(timeout_inicial)

            # Verificar se a janela abriu testando movimento do mouse
            try:
                pyautogui.moveTo(pos_original.x + 10, pos_original.y + 10, duration=0.1)
                pyautogui.moveTo(pos_original.x, pos_original.y, duration=0.1)
                logging.info("Mouse funcionando corretamente")
            except Exception as e:
                logging.warning(f"Problema com movimento do mouse: {e}")

            return app
        except Exception as e:
            logging.debug(f"Erro ao abrir a janela de Opções de Desempenho: {e}")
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
                        aguardar(2)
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
            aguardar(1.0)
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
                    aguardar(0.2)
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

                aguardar(1)  # Aguardar interface atualizar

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

                aguardar(1)

            # PASSO 2: Marcar as duas últimas opções usando abordagem visual direta
            logging.info("PASSO 2: Marcando as duas últimas opções usando coordenadas da lista...")

            try:
                # Primeiro, vamos garantir que temos a janela e aguardar estabilizar
                aguardar(3)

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
                    aguardar(0.5)
                    logging.info("✅ Foco definido na janela de Performance Options")
                except Exception as e:
                    logging.warning(f"Erro ao definir foco: {e}")

                # Encontrar o TreeView para definir foco inicial
                tree_view = None
                try:
                    tree_view = dlg.child_window(class_name="SysTreeView32")
                    if tree_view.exists():
                        tree_view.set_focus()
                        aguardar(0.3)
                        logging.info("✅ Foco definido no TreeView")
                    else:
                        logging.warning("⚠️ TreeView não encontrado")
                except Exception as e:
                    logging.warning(f"Erro ao focar TreeView: {e}")

                # Ir para a primeira opção apenas uma vez
                pyautogui.press('home')
                aguardar(0.3)
                logging.info("🔝 Navegou para a primeira opção (Home)")

                # Marcar as opções em sequência otimizada (10, 16, 17)
                opcoes_marcadas = 0
                posicao_atual = 1  # Começamos na posição 1 (após Home)

                try:
                    # 1. Navegar para a opção 10
                    logging.info("📍 Navegando para a opção 10...")
                    for i in range(9):  # 9 setas para baixo (de 1 para 10)
                        pyautogui.press('down')
                        aguardar(0.08)

                    posicao_atual = 10
                    logging.info("✅ Chegou na opção 10")

                    # Marcar opção 10
                    pyautogui.press('space')
                    aguardar(0.3)
                    opcoes_marcadas += 1
                    logging.info("✅ Opção 10 marcada! (1/3)")

                    # 2. Navegar da opção 10 para a opção 16
                    logging.info("📍 Navegando da opção 10 para 16 (+6 posições)...")
                    for i in range(6):  # 6 setas para baixo (de 10 para 16)
                        pyautogui.press('down')
                        aguardar(0.08)

                    posicao_atual = 16
                    logging.info("✅ Chegou na opção 16")

                    # Marcar opção 16
                    pyautogui.press('space')
                    aguardar(0.3)
                    opcoes_marcadas += 1
                    logging.info("✅ Opção 16 marcada! (2/3)")

                    # 3. Navegar da opção 16 para a opção 17
                    logging.info("📍 Navegando da opção 16 para 17 (+1 posição)...")
                    pyautogui.press('down')
                    aguardar(0.08)

                    posicao_atual = 17
                    logging.info("✅ Chegou na opção 17")

                    # Marcar opção 17
                    pyautogui.press('space')
                    aguardar(0.3)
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
                    aguardar(0.3)
                    logging.info("TAB 1: Agora em OK")

                    # TAB 2: OK → Cancelar
                    pyautogui.press('tab')
                    aguardar(0.3)
                    logging.info("TAB 2: Agora em Cancelar")

                    # TAB 3: Cancelar → Aplicar
                    pyautogui.press('tab')
                    aguardar(0.3)
                    logging.info("TAB 3: Agora em APLICAR")

                    # Pressionar ENTER para aplicar
                    pyautogui.press('enter')
                    logging.info("✅ Aplicou configurações via teclado (APLICAR)")

                    aguardar(2)  # Aguardar aplicar as mudanças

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
                        aguardar(0.3)
                        pyautogui.click()
                        logging.info("✅ Aplicou via coordenadas melhoradas")
                        aguardar(2)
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
                    aguardar(0.5)
                    logging.info("TAB: Aplicar → OK (navegação circular)")

                    # Agora deve estar em OK, pressionar ENTER
                    pyautogui.press('enter')
                    logging.info("✅ Clicou em OK via navegação circular")

                    aguardar(1)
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
                        aguardar(0.3)
                        pyautogui.click()
                        logging.info("✅ Clicou em OK via coordenadas melhoradas")
                        aguardar(1)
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
                            aguardar(0.3)

                            # Clique preciso
                            pyautogui.click()
                            aguardar(0.8)

                            opcoes_marcadas += 1
                            logging.info(f"✅ Checkbox {i+1}/2 marcada com sucesso!")

                        except Exception as e:
                            logging.error(f"Erro ao marcar checkbox {i+1}: {e}")

                # MÉTODO PRINCIPAL: Usar navegação por teclado
                logging.info("🎯 NOVO MÉTODO: Navegação por teclado para marcar as duas últimas opções")

                try:
                    # Garantir que a janela está em foco
                    dlg.set_focus()
                    aguardar(0.5)

                    # Clicar na área da lista para garantir foco
                    if tree_view and tree_view.exists():
                        tree_view.click_input()
                        aguardar(0.5)
                        logging.info("✅ Foco definido na lista de opções")

                    # Navegar até o final da lista usando Ctrl+End
                    logging.info("📍 Navegando para o final da lista...")
                    pyautogui.hotkey('ctrl', 'end')
                    aguardar(0.8)

                    # Navegar para a penúltima opção (seta para cima 1 vez)
                    logging.info("⬆️ Navegando para a penúltima opção...")
                    pyautogui.press('up')
                    aguardar(0.5)

                    # Marcar a penúltima opção (Usar fontes...)
                    logging.info("✅ Marcando 1ª opção: Usar fontes de tela com cantos arredondados")
                    pyautogui.press('space')
                    aguardar(0.8)
                    opcoes_marcadas += 1

                    # Navegar para a última opção (seta para baixo 1 vez)
                    logging.info("⬇️ Navegando para a última opção...")
                    pyautogui.press('down')
                    aguardar(0.5)

                    # Marcar a última opção (Usar sombras...)
                    logging.info("✅ Marcando 2ª opção: Usar sombras subjacentes para rótulos de ícones")
                    pyautogui.press('space')
                    aguardar(0.8)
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
                                aguardar(0.8)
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
                                except Exception:
                                    pass

                                # Obter posição do controle
                                rect = ctrl.rectangle()

                                # Calcular posição do checkbox (início da linha)
                                checkbox_x = rect.left - 15  # Checkbox fica antes do texto
                                checkbox_y = rect.top + (rect.height() // 2)

                                logging.info(f"Clicando em '{nome}' na posição: ({checkbox_x}, {checkbox_y})")

                                # Clique preciso
                                pyautogui.moveTo(checkbox_x, checkbox_y, duration=0.3)
                                aguardar(0.2)
                                pyautogui.click()
                                aguardar(1)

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

                    except Exception:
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
                            aguardar(0.2)
                            pyautogui.click()
                            aguardar(1)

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
                    aguardar(0.2)
                    pyautogui.click()
                    aguardar(1)

                    # Segunda opção (sombras)
                    pyautogui.moveTo(base_x, base_y, duration=0.3)
                    aguardar(0.2)
                    pyautogui.click()
                    aguardar(1)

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
                aguardar(0.1)
                pyautogui.click()
                logging.info(f"✓ Clicou em 'Aplicar' na posição ({aplicar_x}, {aplicar_y})")
                aguardar(1.5)  # Aguardar aplicação das configurações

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
                aguardar(0.1)
                pyautogui.click()
                logging.info(f"✓ Clicou em 'OK' na posição ({ok_x}, {ok_y})")
                aguardar(0.5)

            except Exception as e:
                logging.warning(f"Erro ao localizar botões: {e}")
                # Usar posições estimadas como último recurso
                aplicar_x = janela_x + janela_largura - 150
                aplicar_y = janela_y + janela_altura - 40
                pyautogui.moveTo(aplicar_x, aplicar_y, duration=0.2)
                pyautogui.click()
                aguardar(1.5)

                ok_x = janela_x + janela_largura - 70
                ok_y = janela_y + janela_altura - 40
                pyautogui.moveTo(ok_x, ok_y, duration=0.2)
                pyautogui.click()
                aguardar(0.5)

            logging.info("Configuração de aparência aplicada com sucesso!")
            return True

        except Exception as e:
            logging.error(f"Erro ao configurar aparência: {e}")
            try:
                # Tentar fechar a janela em caso de erro
                pyautogui.press('escape')
                aguardar(0.5)
            except Exception:
                pass
            return False

        finally:
            # Restaurar posição original do mouse
            try:
                logging.info(f"Restaurando posição original do mouse: ({pos_original_x}, {pos_original_y})")
                pyautogui.moveTo(pos_original_x, pos_original_y, duration=0.3)
                aguardar(0.2)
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
            except Exception:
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

    logging.debug("Configurando política de execução do PowerShell...")
    print(f"{Fore.LIGHTBLUE_EX}> Configurando política de execução do PowerShell...{Style.RESET_ALL}")

    try:
        # Verifica a política atual
        with Spinner("Verificando política atual"):
            cmd_verificar = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", "Get-ExecutionPolicy"]
            # Adicionado stdin=subprocess.DEVNULL e timeout para evitar travamentos
            resultado = rodar(cmd_verificar, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)

        politica_atual = resultado.stdout.strip()
        logging.info(f"Política de execução atual: {politica_atual}")

        if politica_atual.lower() in ["restricted", "allsigned"]:
            # Usar método com maior probabilidade de sucesso (sequência de comandos)
            logging.debug("Tentando alterar política de execução do PowerShell...")
            print(f"{Fore.YELLOW}⚠ Política atual ({politica_atual}) é restritiva. Tentando ajustar...{Style.RESET_ALL}")

            with Spinner("Configurando política para processo atual"):
                # Método 1: Configurar via comando PowerShell para processo atual
                cmd_processo = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                               "Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force; Get-ExecutionPolicy -Scope Process"]
                resultado = rodar(cmd_processo, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)

            logging.info(f"Configurando política para processo: {resultado.stdout.strip()}")

            # Método 2: Configurar via registro do Windows (requer admin)
            with Spinner("Configurando via registro do Windows"):
                cmd_registro = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                               "Set-ItemProperty -Path 'HKLM:\\SOFTWARE\\Microsoft\\PowerShell\\1\\ShellIds\\Microsoft.PowerShell' -Name ExecutionPolicy -Value Bypass -Force"]
                rodar(cmd_registro, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)

            # Método 3: Configurar para usuário atual
            with Spinner("Configurando para usuário atual"):
                cmd_usuario = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                              "Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy Bypass -Force"]
                rodar(cmd_usuario, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)

            # Método 4: Adicionalmente, tentar definir para máquina
            with Spinner("Configurando para máquina local"):
                cmd_maquina = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                              "Set-ExecutionPolicy -Scope LocalMachine -ExecutionPolicy Bypass -Force -ErrorAction SilentlyContinue"]
                rodar(cmd_maquina, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)

            # Verificar se a alteração teve efeito
            with Spinner("Verificando política após alterações"):
                resultado = rodar(cmd_verificar, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)

            nova_politica = resultado.stdout.strip()
            logging.debug(f"Política de execução após alterações: {nova_politica}")
            print(f"{Fore.GREEN}✓ Política de execução agora é: {nova_politica}{Style.RESET_ALL}")

            return nova_politica.lower() in ["bypass", "unrestricted"]
        else:
            logging.debug("Política de execução já está configurada adequadamente.")
            print(f"{Fore.GREEN}✓ Política de execução já está configurada adequadamente: {politica_atual}{Style.RESET_ALL}")
            return True
    except subprocess.TimeoutExpired:
        logging.debug("Tempo limite esgotado ao configurar política de execução.")
        print(f"{Fore.RED}✗ Tempo limite esgotado ao verificar/configurar PowerShell.{Style.RESET_ALL}")
        return False
    except Exception as e:
        logging.debug(f"Erro ao configurar política de execução do PowerShell: {e}")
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

# Função para exibir mensagem final
def esperar_usuario():
    """Mostra a mensagem de conclusão (sem travar: o menu volta logo em seguida)."""
    print(f"\n{Fore.LIGHTBLUE_EX}╔══════════════════════════════════════════════════════╗{Style.RESET_ALL}")
    print(f"{Fore.LIGHTBLUE_EX}║{Fore.GREEN}{'PROCESSO CONCLUÍDO!'.center(54)}{Fore.LIGHTBLUE_EX}║{Style.RESET_ALL}")
    print(f"{Fore.LIGHTBLUE_EX}║{Fore.WHITE}{'Verifique se tudo foi realizado corretamente.'.center(54)}{Fore.LIGHTBLUE_EX}║{Style.RESET_ALL}")
    print(f"{Fore.LIGHTBLUE_EX}╚══════════════════════════════════════════════════════╝{Style.RESET_ALL}")


def verificar_licenca_instalada():
    print(f"{Fore.CYAN}Verificando status de ativação do Windows...{Style.RESET_ALL}")
    if AtivadorWindows.verificar_ativacao_do_windows():
        print(f"{Fore.GREEN}✓ Windows já está ativado.{Style.RESET_ALL}")
        return True
    print(f"{Fore.YELLOW}! Windows não está ativado.{Style.RESET_ALL}")
    logging.info('Solicitando ativação oficial da licença instalada no Windows...')
    executar_comando([CAMINHO_CSCRIPT, '//Nologo', CAMINHO_SLMGR, '/ato'],
                     'Não foi possível ativar a licença instalada')
    if AtivadorWindows.verificar_ativacao_do_windows():
        print(f"{Fore.GREEN}✓ Windows ativado com sucesso!{Style.RESET_ALL}")
        return True
    print(f"{Fore.RED}✗ Não foi possível ativar o Windows com a licença instalada.{Style.RESET_ALL}")
    return False


def executar_script_completo():
    """
    Executa todas as etapas em sequência. Cada etapa pode ser pulada ([P] no
    terminal ou "Pular etapa" na interface) sem interromper as próximas.
    """
    mostrar_banner()
    total = 7

    with etapa("Verificação do sistema", 1, total, secao=True):
        ConfiguradorWindows.verificar_versao_do_windows()
        espaco_livre_gb = shutil.disk_usage("C:\\")[2] / (1024**3)
        if espaco_livre_gb < 1.0:
            logging.warning(f"Espaço em disco insuficiente ({espaco_livre_gb:.2f} GB). Iniciando limpeza...")
            ConfiguradorWindows.limpar_espaco_disco()
        else:
            logging.info(f"Espaço em disco suficiente: {espaco_livre_gb:.2f} GB")

    disco_ok = ConfiguradorWindows.verificar_espaco_disco()
    if not disco_ok:
        logging.warning("Espaço insuficiente: operação completa interrompida para proteger o sistema.")
        return False
    # Preparação potencialmente invasiva (reparo de serviços/cache do WUA)
    # deve terminar antes de iniciar Chocolatey, Winget ou MSI.
    configurar_politica_execucao()
    update_pronto = ConfiguradorWindows.ativar_servico_windows_update()
    if not update_pronto:
        logging.warning('Windows Update não pôde ser preparado; não será reparado durante as instalações.')
    resultados = {}
    with etapa("Etapas 2–4 em paralelo", 2, total, secao=True):
        with tempfile.TemporaryDirectory(prefix="autotec_update_") as pasta:
            gate = os.path.join(pasta, "instalacoes_finalizadas")
            def softwares():
                try:
                    return instalar_softwares(SOFTWARES_SCRIPT_COMPLETO)
                finally:
                    # Liberar WUA somente após terminar a fila de instaladores.
                    with open(gate, "w", encoding="utf-8"):
                        pass
            resultados = executar_paralelo({
                "2. Licença do Windows": verificar_licenca_instalada,
                "3. Instalação de softwares": softwares,
                "4. Windows Update (inclui opcionais e drivers)": lambda: ConfiguradorWindows.verificar_e_instalar_atualizacoes(gate, True, True) if update_pronto else False,
            }, 3)

    with etapa("Desativação de serviços", 5, total, secao=True):
        ConfiguradorWindows.desativar_servicos_do_windows()

    with etapa("Aparência e desempenho", 6, total, secao=True):
        ConfiguradorWindows.configurar_aparencia_desempenho()

    with etapa("Organização dos atalhos", 7, total, secao=True):
        InstaladorSoftware.organizar_atalhos()
        print(f"{Fore.GREEN}✓ Atalhos organizados.{Style.RESET_ALL}")

    esperar_usuario()
    return not any(v is False or v == "pulado" or
                   (isinstance(v, dict) and "falhou" in v.values())
                   for v in resultados.values())


def atualizar_sistema():
    """Atualiza o sistema operacional por completo (Windows ou Linux), com a saída ao vivo."""
    if not IS_WINDOWS:
        comandos = []
        if shutil.which("apt-get"):
            comandos.append(("Atualizando lista de pacotes (APT)", ["apt-get", "update"]))
            comandos.append(("Atualizando todos os pacotes (APT full-upgrade)", ["apt-get", "full-upgrade", "-y"]))
            comandos.append(("Removendo pacotes obsoletos (APT autoremove)", ["apt-get", "autoremove", "-y"]))
        elif shutil.which("pacman"):
            comandos.append(("Atualizando sistema completo (Pacman)", ["pacman", "-Syu", "--noconfirm"]))
        elif shutil.which("dnf"):
            comandos.append(("Atualizando sistema completo (DNF)", ["dnf", "upgrade", "--refresh", "-y"]))
        elif shutil.which("zypper"):
            comandos.append(("Atualizando sistema completo (Zypper)", ["zypper", "--non-interactive", "dup"]))
        if shutil.which("flatpak"):
            comandos.append(("Atualizando aplicativos Flatpak", ["flatpak", "update", "-y", "--noninteractive"]))

        if not comandos:
            logging.error("Nenhum gerenciador de pacotes suportado encontrado neste Linux.")
            return False

        env = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
        sucesso_geral = True
        for i, (desc, cmd) in enumerate(comandos, 1):
            with etapa(desc, i, len(comandos), secao=True):
                res = rodar(cmd, mostrar_saida=True, env=env, porcentagem_da_saida=True)
                if res.returncode == 0:
                    print(f"{Fore.GREEN}✓ Concluído: {desc}{Style.RESET_ALL}")
                else:
                    sucesso_geral = False
                    logging.error(f"Erro em '{desc}' (código {res.returncode}).")
        return sucesso_geral

    # Windows: Windows Update (API nativa, com progresso) + aplicativos via Winget
    winget = _localizar_winget()
    total = 2 if winget else 1
    resultado = {"ok": False}

    with etapa("Windows Update", 1, total, secao=True):
        resultado["ok"] = ConfiguradorWindows.verificar_e_instalar_atualizacoes()

    if winget:
        with etapa("Atualização dos aplicativos (Winget)", 2, total, secao=True):
            res = rodar([winget, "upgrade", "--all", "--silent", "--accept-package-agreements",
                         "--accept-source-agreements", "--disable-interactivity"],
                        mostrar_saida=True, porcentagem_da_saida=True)
            if res.returncode == 0:
                print(f"{Fore.GREEN}✓ Aplicativos atualizados pelo Winget.{Style.RESET_ALL}")
            else:
                logging.warning(f"O Winget terminou com código {res.returncode} (alguns aplicativos podem não ter sido atualizados).")
    else:
        logging.warning("Winget não encontrado: atualização de aplicativos ignorada.")
    return resultado["ok"]


def aplicar_desempenho_completo():
    """Desativa serviços e ajusta a aparência para melhor desempenho."""
    with etapa("Desativação de serviços", 1, 2, secao=True):
        ConfiguradorWindows.desativar_servicos_do_windows()
    with etapa("Aparência e desempenho", 2, 2, secao=True):
        ConfiguradorWindows.configurar_aparencia_desempenho()


# Todas as ações do programa, usadas pelo menu do terminal E pela interface
# gráfica (assim os dois modos têm sempre as mesmas funções).
#   chave: (título, função, só_windows)
ACOES = {
    "script_completo": ("Script completo", executar_script_completo, True),
    "ativar_windows": ("Ativação do Windows", lambda: AtivadorWindows.verificar_e_ativar_windows(), True),
    "ativar_office": ("Ativação do Office", lambda: ativar_office(), True),
    "instalar_softwares": ("Instalação de softwares", instalar_softwares, False),
    "atualizar_sistema": ("Atualização do sistema", atualizar_sistema, False),
    "desempenho_completo": ("Configurações de desempenho", aplicar_desempenho_completo, True),
    "desativar_servicos": ("Desativação de serviços", lambda: ConfiguradorWindows.desativar_servicos_do_windows(), True),
    "aparencia": ("Aparência para melhor desempenho", lambda: ConfiguradorWindows.configurar_aparencia_desempenho(), True),
}


def executar_acao_por_id(chave, *args, perfil=None, **kwargs):
    """Roda uma ação do dicionário ACOES (com progresso, pular e cancelar)."""
    titulo, funcao, so_windows = ACOES[chave]
    if so_windows and not IS_WINDOWS:
        print(f"{Fore.YELLOW}⚠ '{titulo}' depende de recursos exclusivos do Windows.{Style.RESET_ALL}")
        return "erro"
    global _perfil_execucao
    if chave in ('script_completo', 'instalar_softwares', 'atualizar_sistema', 'desempenho_completo'):
        if perfil is None:
            perfil = escolher_terminal()
        if perfil is None:
            return 'voltou'  # Voltou da escolha do modo: nada foi executado
        if perfil not in PERFIS:
            raise ValueError('Perfil inválido')
        _perfil_execucao = perfil
        print(f'Modo escolhido: {PERFIS[perfil][0]}')
    estado = executar_acao(titulo, funcao, *args, **kwargs)
    if estado in ("concluido", "aviso"):
        emitir_som_conclusao()
    return estado


def acao_do_menu(chave, *args):
    """
    Roda a ação escolhida no menu do terminal e, se ela chegou a rodar, volta
    ao MENU PRINCIPAL (inclusive quando veio de um submenu).
    """
    if executar_acao_por_id(chave, *args) == 'voltou':
        return False
    descartar_teclas_pendentes()
    print(f"\n{Fore.LIGHTBLACK_EX}↩ Voltando ao menu principal...{Style.RESET_ALL}")
    return True


def menu_interativo():
    """Apresenta um menu inicial para o usuário escolher a funcionalidade desejada."""
    mostrar_banner()

    while True:
        # Menu com cores e formatação
        print(f"\n{Fore.LIGHTBLUE_EX}╔══════════════════════════════════════════════════════╗{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.YELLOW}                 MENU PRINCIPAL                 {Fore.LIGHTBLUE_EX}     ║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}╠══════════════════════════════════════════════════════╣{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.GREEN}1. Executar o script completo{Fore.LIGHTBLUE_EX}                        ║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.WHITE}2. Ativar o Windows{Fore.LIGHTBLUE_EX}                                  ║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.WHITE}3. Ativar o Office{Fore.LIGHTBLUE_EX}                                   ║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.WHITE}4. Instalar softwares (inclui Office){Fore.LIGHTBLUE_EX}                ║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.WHITE}5. Atualizar Sistema{Fore.LIGHTBLUE_EX}                                 ║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.WHITE}6. Configurações de desempenho{Fore.LIGHTBLUE_EX}                       ║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.RED}7. Sair{Fore.LIGHTBLUE_EX}                                              ║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}╚══════════════════════════════════════════════════════╝{Style.RESET_ALL}")

        opcao = input(f"{Fore.LIGHTBLUE_EX}Escolha uma opção (1-7): {Style.RESET_ALL}").strip()

        if opcao == "1":
            acao_do_menu("script_completo")
        elif opcao == "2":
            acao_do_menu("ativar_windows")
        elif opcao == "3":
            acao_do_menu("ativar_office")
        elif opcao == "4":
            menu_softwares()
        elif opcao == "5":
            acao_do_menu("atualizar_sistema")
        elif opcao == "6":
            menu_desempenho()
        elif opcao == "7":
            print(f"{Fore.YELLOW}Encerrando...{Style.RESET_ALL}")
            break
        else:
            print(f"{Fore.RED}✗ Opção inválida. Por favor, escolha novamente.{Style.RESET_ALL}")


# Submenu Softwares
def menu_softwares():
    """Submenu para instalação de softwares (todos, um ou vários)."""
    softwares_disponiveis = list(SOFTWARES_INSTALAVEIS)

    while True:
        print(f"\n{Fore.LIGHTBLUE_EX}╔══════════════════════════════════════════════╗{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║{Fore.YELLOW}{'INSTALAÇÃO DE SOFTWARES'.center(46)}{Fore.LIGHTBLUE_EX}║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}╠══════════════════════════════════════════════╣{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.GREEN}{'1. Instalar todos os softwares'.ljust(45)}{Fore.LIGHTBLUE_EX}║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.WHITE}{'2. Escolher um ou mais softwares'.ljust(45)}{Fore.LIGHTBLUE_EX}║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.RED}{'3. Voltar'.ljust(45)}{Fore.LIGHTBLUE_EX}║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}╚══════════════════════════════════════════════╝{Style.RESET_ALL}")

        sub_opcao = input(f"{Fore.LIGHTBLUE_EX}Escolha uma opção (1-3): {Style.RESET_ALL}").strip()

        if sub_opcao == "1":
            if acao_do_menu("instalar_softwares", softwares_disponiveis):
                return

        elif sub_opcao == "2":
            print(f"\n{Fore.LIGHTBLUE_EX}Softwares disponíveis:{Style.RESET_ALL}")
            for idx, software in enumerate(softwares_disponiveis, start=1):
                situacao = f" {Fore.GREEN}(instalado){Style.RESET_ALL}" if IS_WINDOWS and localizar_executavel(software) else ""
                print(f"{Fore.LIGHTBLUE_EX}{idx}. {Fore.YELLOW}{software}{Style.RESET_ALL}{situacao}")
            print(f"{Fore.LIGHTBLUE_EX}{len(softwares_disponiveis) + 1}. {Fore.RED}Voltar{Style.RESET_ALL}")

            resposta = input(f"{Fore.LIGHTBLUE_EX}Número(s) do(s) software(s), separados por vírgula (ex.: 1,3): {Style.RESET_ALL}").strip()
            escolhidos = []
            try:
                for parte in resposta.replace(";", ",").split(","):
                    if not parte.strip():
                        continue
                    idx = int(parte) - 1
                    if idx == len(softwares_disponiveis):
                        escolhidos = []
                        break
                    if not 0 <= idx < len(softwares_disponiveis):
                        raise ValueError
                    if softwares_disponiveis[idx] not in escolhidos:
                        escolhidos.append(softwares_disponiveis[idx])
            except ValueError:
                print(f"{Fore.RED}✗ Opção inválida. Use números de 1 a {len(softwares_disponiveis) + 1}.{Style.RESET_ALL}")
                continue
            if escolhidos and acao_do_menu("instalar_softwares", escolhidos):
                return

        elif sub_opcao == "3":
            break  # Voltar ao menu principal

        else:
            print(f"{Fore.RED}✗ Opção inválida. Por favor, tente novamente.{Style.RESET_ALL}")

# Submenu desempenho
def menu_desempenho():
    """Submenu para configurações de desempenho."""
    while True:
        print(f"\n{Fore.LIGHTBLUE_EX}╔═══════════════════════════════════════════════╗{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║{Fore.YELLOW}{'CONFIGURAÇÕES DE DESEMPENHO'.center(47)}{Fore.LIGHTBLUE_EX}║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}╠═══════════════════════════════════════════════╣{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.GREEN}{'1. Aplicar todas as configurações'.ljust(46)}{Fore.LIGHTBLUE_EX}║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.WHITE}{'2. Desativar serviços do Windows'.ljust(46)}{Fore.LIGHTBLUE_EX}║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.WHITE}{'3. Configurar aparência para melhor desempenho'.ljust(46)}{Fore.LIGHTBLUE_EX}║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}║ {Fore.RED}{'4. Voltar'.ljust(46)}{Fore.LIGHTBLUE_EX}║{Style.RESET_ALL}")
        print(f"{Fore.LIGHTBLUE_EX}╚═══════════════════════════════════════════════╝{Style.RESET_ALL}")

        desempenho_opcao = input(f"{Fore.LIGHTBLUE_EX}Escolha uma opção (1-4): {Style.RESET_ALL}").strip()

        if desempenho_opcao == "1":
            if acao_do_menu("desempenho_completo"):
                return
        elif desempenho_opcao == "2":
            if acao_do_menu("desativar_servicos"):
                return
        elif desempenho_opcao == "3":
            if acao_do_menu("aparencia"):
                return
        elif desempenho_opcao == "4":
            break  # Voltar ao menu principal
        else:
            print(f"{Fore.RED}✗ Opção inválida. Por favor, tente novamente.{Style.RESET_ALL}")

def main():
    """
    Ponto de entrada principal para o script.
    """
    desativar_edicao_rapida()  # Clique na janela não congela mais o programa

    # Verificar se stdin está disponível (executável vs script)
    if not sys.stdin or not sys.stdin.isatty():
        if hasattr(sys, 'frozen') and IS_WINDOWS:  # Executável PyInstaller no Windows
            os.system(f'title {TITULO_COMPLETO}')

    # Verificar se já é admin (elevação automática apenas no Windows)
    if IS_WINDOWS and not verificar_admin():
        print(f"{Fore.YELLOW}Solicitando privilégios de administrador...{Style.RESET_ALL}")
        try:
            from elevate import elevate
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
        logging.debug(f"Erro inesperado: {erro}")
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
