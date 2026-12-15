import json
import logging
import subprocess
import os
import platform
import re
import sys
import tempfile
import time
import traceback
from datetime import datetime
from typing import Dict, List, Optional, Tuple

IS_WINDOWS = platform.system() == "Windows"
IS_FROZEN = getattr(sys, "frozen", False)

NOME_LOG_ERROS = "autotec_erro.log"


def obter_pasta_logs() -> str:
    """
    Retorna uma pasta onde dá para gravar logs.

    No .exe, a pasta do programa fica dentro de um diretório temporário
    (_MEIxxxx) apagado ao fechar, e a pasta de trabalho pode ser protegida
    (ex.: C:\\Windows\\System32 ao abrir como administrador). Por isso tenta,
    em ordem: a pasta do .exe (ou do script) e uma pasta na área temporária.
    """
    if IS_FROZEN:
        pasta_programa = os.path.dirname(os.path.abspath(sys.executable))
    else:
        pasta_programa = os.path.dirname(os.path.abspath(__file__))

    candidatos = [pasta_programa, os.path.join(tempfile.gettempdir(), "AutoTEC_Plus")]
    for pasta in candidatos:
        try:
            os.makedirs(pasta, exist_ok=True)
            teste = os.path.join(pasta, ".autotec_teste_escrita")
            with open(teste, "w", encoding="utf-8") as f:
                f.write("ok")
            os.remove(teste)
            return pasta
        except OSError:
            continue
    return tempfile.gettempdir()


def registrar_erro_em_arquivo(exc: BaseException, contexto: str = "") -> Optional[str]:
    """
    Grava o traceback completo de um erro em autotec_erro.log.

    Retorna o caminho do arquivo, ou None se não foi possível gravar.
    """
    texto = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    caminho = os.path.join(obter_pasta_logs(), NOME_LOG_ERROS)
    try:
        with open(caminho, "a", encoding="utf-8") as f:
            f.write(f"\n===== {datetime.now():%d/%m/%Y %H:%M:%S} {contexto} =====\n")
            f.write(f"Sistema: {platform.platform()} | Python {platform.python_version()} | exe={IS_FROZEN}\n")
            f.write(texto)
        return caminho
    except OSError:
        return None


def pausar_console(mensagem: str = "\nPressione Enter para fechar...") -> None:
    """
    Segura a janela do console aberta para o usuário conseguir ler a mensagem.

    Sem isso, ao dar duplo clique no .exe, qualquer erro fecha a janela na hora
    e parece que o programa "crashou" sem motivo.
    """
    try:
        if sys.stdin is not None and sys.stdin.isatty():
            mostrar_janela_console()  # A janela pode estar escondida (interface gráfica)
            input(mensagem)
    except Exception:
        pass


def desativar_edicao_rapida() -> None:
    """
    Desliga o "Modo de Edição Rápida" do console do Windows.

    Com ele ligado, um clique (ou seleção sem querer) dentro da janela do CMD
    congela o programa até alguém apertar Enter: parecia que a instalação do
    Office (e de outros programas) tinha travado.
    """
    if not IS_WINDOWS:
        return
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        entrada = kernel32.GetStdHandle(-10)  # STD_INPUT_HANDLE
        modo = ctypes.c_uint32()
        if kernel32.GetConsoleMode(entrada, ctypes.byref(modo)):
            ENABLE_QUICK_EDIT_MODE = 0x0040
            ENABLE_EXTENDED_FLAGS = 0x0080
            kernel32.SetConsoleMode(entrada, (modo.value | ENABLE_EXTENDED_FLAGS) & ~ENABLE_QUICK_EDIT_MODE)
    except Exception:
        pass


def descartar_teclas_pendentes() -> None:
    """
    Descarta teclas digitadas durante a ação (P, ESC, Enter...), para que não
    sejam lidas como resposta do menu.
    """
    try:
        if sys.stdin is None or not sys.stdin.isatty():
            return
        if IS_WINDOWS:
            import msvcrt
            while msvcrt.kbhit():
                msvcrt.getwch()
        else:
            import termios
            termios.tcflush(sys.stdin.fileno(), termios.TCIFLUSH)
    except Exception:
        pass


def _janela_console_propria():
    """
    Janela do console do Windows, só se ela foi aberta para este programa
    (e não um CMD em que o usuário digitou o comando, que não deve sumir).
    """
    if not IS_WINDOWS:
        return None
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        janela = kernel32.GetConsoleWindow()
        if not janela:
            return None
        processos = (ctypes.c_uint32 * 16)()
        total = kernel32.GetConsoleProcessList(processos, 16)
        # .exe de arquivo único: o "lançador" do PyInstaller + este processo
        return janela if 0 < total <= (2 if IS_FROZEN else 1) else None
    except Exception:
        return None


def ocultar_janela_console() -> None:
    """
    Esconde a janela preta do terminal quando a interface gráfica abre (ela já
    tem o console dentro). O console continua existindo: os programas que a
    interface roda (PowerShell, instaladores) não abrem janelas novas.
    """
    janela = _janela_console_propria()
    if janela:
        try:
            import ctypes
            user32 = ctypes.windll.user32
            user32.ShowWindow(janela, 6)  # SW_MINIMIZE (Windows Terminal)
            user32.ShowWindow(janela, 0)  # SW_HIDE (console clássico)
        except Exception:
            pass


def mostrar_janela_console() -> None:
    """Traz a janela do terminal de volta (ex.: para mostrar um erro)."""
    janela = _janela_console_propria()
    if janela:
        try:
            import ctypes
            ctypes.windll.user32.ShowWindow(janela, 9)  # SW_RESTORE
        except Exception:
            pass


def restaurar_bibliotecas_do_sistema() -> None:
    """
    No Linux, o executável empacotado (PyInstaller/AppImage) aponta o
    LD_LIBRARY_PATH para as bibliotecas que vêm dentro dele. Programas externos
    (a janela gráfica do Flet, apt-get, wget...) herdavam essas versões e
    falhavam ao abrir. Volta ao LD_LIBRARY_PATH original do sistema.
    """
    if IS_WINDOWS or not IS_FROZEN:
        return
    original = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
    if original:
        os.environ["LD_LIBRARY_PATH"] = original
    else:
        os.environ.pop("LD_LIBRARY_PATH", None)


def limpar_tela():
    """Limpa a tela do terminal para evitar sobreposição de texto."""
    os.system('cls' if os.name == 'nt' else 'clear')

def parse_windows_service_output(output: str) -> Dict[str, str]:
    """
    Analisa a saída do formato de lista de um serviço do Windows e converte em dicionário.
    """
    result = {}
    pattern = r"(\w+)\s+:\s+(.*?)(?=\n\w+\s+:|$)"
    matches = re.findall(pattern, output, re.DOTALL)
    for key, value in matches:
        result[key.strip()] = value.strip()
    return result

def executar_comando_powershell(comando: List[str], timeout: int = 60, mensagem_erro: str = "Erro ao executar comando PowerShell") -> Tuple[bool, str]:
    """
    Executa um comando PowerShell com timeout e retorna o resultado.
    """
    if not IS_WINDOWS:
        aviso = "PowerShell não está disponível neste sistema operacional (apenas Windows)."
        logging.warning(aviso)
        return False, aviso
    try:
        comando_completo = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command"] + comando
        resultado = subprocess.run(
            comando_completo,
            capture_output=True,
            text=True,
            timeout=timeout
        )
        if resultado.returncode != 0:
            logging.error(f"{mensagem_erro}: {resultado.stderr.strip()}")
            return False, resultado.stderr
        return True, resultado.stdout
    except subprocess.TimeoutExpired:
        logging.error(f"{mensagem_erro}: Timeout após {timeout} segundos")
        return False, f"Timeout após {timeout} segundos"
    except Exception as e:
        logging.error(f"{mensagem_erro}: {str(e)}")
        return False, str(e)

def verificar_e_iniciar_servico(nome_servico: str) -> bool:
    """
    Verifica e inicia um serviço do Windows se ele não estiver em execução.
    """
    if not IS_WINDOWS:
        logging.warning(f"Verificação do serviço '{nome_servico}' ignorada: recurso exclusivo do Windows.")
        return False
    logging.info(f"Verificando status do serviço {nome_servico}...")
    sucesso, saida = executar_comando_powershell([
        f"$service = Get-Service -Name {nome_servico}; " +
        "$service | Select-Object -Property Status, StartType | ConvertTo-Json"
    ])
    if not sucesso:
        return False
    try:
        info_servico = json.loads(saida)
        status = info_servico.get('Status')
        tipo_inicio = info_servico.get('StartType')
        if status == "Running":
            logging.info(f"Serviço {nome_servico} já está em execução.")
            return True
        if tipo_inicio == "Disabled":
            logging.info(f"Serviço {nome_servico} está desabilitado. Alterando para Automático...")
            executar_comando_powershell([f"Set-Service -Name {nome_servico} -StartupType Automatic"])
        logging.info(f"Iniciando serviço {nome_servico}...")
        sucesso, _ = executar_comando_powershell([f"Start-Service -Name {nome_servico} -Force"])
        if not sucesso:
            return False
        time.sleep(2)
        sucesso, saida = executar_comando_powershell([f"(Get-Service -Name {nome_servico}).Status -eq 'Running'"])
        return sucesso and "True" in saida
    except json.JSONDecodeError:
        logging.error(f"Erro ao analisar informações do serviço {nome_servico}.")
        return False
    except Exception as e:
        logging.error(f"Erro ao verificar/iniciar serviço {nome_servico}: {e}")
        return False
