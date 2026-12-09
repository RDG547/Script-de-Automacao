import json
import logging
import subprocess
import os
import platform
import re
import time
from typing import Dict, List, Tuple

IS_WINDOWS = platform.system() == "Windows"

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
