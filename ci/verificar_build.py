"""
Verificações rápidas rodadas no GitHub Actions antes de gerar o .exe / AppImage.

Testam, no sistema de verdade (Windows ou Linux), o que não dá para testar em
outro lugar: imports, script do Windows Update, saída ao vivo, pular e cancelar.
Uso: python ci/verificar_build.py
"""

import os
import platform
import subprocess
import sys
import tempfile
import threading
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
os.chdir(RAIZ)

IS_WINDOWS = platform.system() == "Windows"
falhas = []


def verificar(nome, condicao, detalhe=""):
    print(f"[{'OK' if condicao else 'FALHOU'}] {nome}{(': ' + detalhe) if detalhe else ''}", flush=True)
    if not condicao:
        falhas.append(nome)


# 1) Imports (no Windows importa pywinauto, winshell, pyautogui...)
import versao  # noqa: E402
import execucao  # noqa: E402
import script  # noqa: E402
import interface  # noqa: E402,F401

verificar("versão definida", bool(versao.VERSAO), versao.VERSAO)
verificar("Office na lista de instalação", "Microsoft Office" in script.SOFTWARES_INSTALAVEIS)
verificar("ações iguais para terminal e interface", {"script_completo", "instalar_softwares", "atualizar_sistema",
                                                      "ativar_windows", "ativar_office", "desempenho_completo",
                                                      "desativar_servicos", "aparencia"} <= set(script.ACOES))

# 2) Saída ao vivo, linha a linha
if IS_WINDOWS:
    cmd_linhas = ["powershell.exe", "-NoProfile", "-Command",
                  "1..3 | ForEach-Object { Write-Output \"linha $_\"; Start-Sleep -Milliseconds 300 }"]
    cmd_longo = ["powershell.exe", "-NoProfile", "-Command", "Start-Sleep -Seconds 120"]
else:
    cmd_linhas = ["bash", "-c", "for i in 1 2 3; do echo linha $i; sleep 0.3; done"]
    cmd_longo = ["sleep", "120"]

recebidas = []
r = execucao.rodar(cmd_linhas, ao_ler_linha=recebidas.append)
verificar("saída ao vivo", recebidas == ["linha 1", "linha 2", "linha 3"] and r.returncode == 0, repr(recebidas))


# 3) Pular etapa e cancelar ação matam o processo na hora
def acao_pular():
    with execucao.etapa("etapa longa", 1, 2):
        threading.Timer(2, execucao.controle.pedir_pular).start()
        execucao.rodar(cmd_longo)
        raise RuntimeError("não deveria chegar aqui (pular)")
    with execucao.etapa("etapa seguinte", 2, 2):
        acao_pular.chegou = True


acao_pular.chegou = False
inicio = time.monotonic()
estado = execucao.executar_acao("teste pular", acao_pular)
verificar("pular etapa", estado == "concluido" and acao_pular.chegou and time.monotonic() - inicio < 30,
          f"{estado}, {time.monotonic() - inicio:.1f}s")


def acao_cancelar():
    threading.Timer(2, execucao.controle.pedir_cancelar).start()
    execucao.rodar(cmd_longo)


inicio = time.monotonic()
estado = execucao.executar_acao("teste cancelar", acao_cancelar)
verificar("cancelar ação", estado == "cancelado" and time.monotonic() - inicio < 30,
          f"{estado}, {time.monotonic() - inicio:.1f}s")

# 4) Script do Windows Update: sintaxe válida no Windows PowerShell
if IS_WINDOWS:
    caminho = os.path.join(tempfile.gettempdir(), "autotec_wu_ci.ps1")
    with open(caminho, "w", encoding="utf-8-sig") as f:
        f.write(script.SCRIPT_WINDOWS_UPDATE)
    analise = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command",
         "$erros = $null; $t = $null; "
         f"[void][System.Management.Automation.Language.Parser]::ParseFile('{caminho}', [ref]$t, [ref]$erros); "
         "if ($erros) { $erros | ForEach-Object { $_.ToString() }; exit 1 } else { 'sem erros' }"],
        capture_output=True, text=True,
    )
    verificar("script do Windows Update (sintaxe)", analise.returncode == 0, (analise.stdout + analise.stderr).strip()[:500])

print()
if falhas:
    print(f"{len(falhas)} verificação(ões) falharam: {', '.join(falhas)}")
    sys.exit(1)
print("Todas as verificações passaram.")
