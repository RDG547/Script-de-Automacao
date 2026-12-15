"""
Confere se os executáveis do Windows abrem num PC recém-formatado.

Num Windows "limpo" não existe o Microsoft Visual C++ Redistributable (nem o
Qt, nem o runtime do MinGW). Se um .exe ou .dll depender de alguma dessas DLLs
e ela não estiver junto dele, o programa nem abre ("VCRUNTIME140.dll não foi
encontrado"). Este script falha o build quando isso acontece.

Uso: python ci/verificar_dlls.py <arquivo.exe | pasta> [...]
  - arquivo: a DLL tem que estar embutida (não pode depender do runtime)
  - pasta: vale DLL que esteja na própria pasta (ou subpastas, plugins do Qt)
"""
import os
import re
import sys

import pefile

# DLLs que NÃO vêm com o Windows: precisam ir junto do programa (ou embutidas)
REDISTRIBUIVEIS = re.compile(
    r"^(vcruntime\d+(_\d+)?d?|msvcp\d+(_\d+|_atomic_wait|_codecvt_ids)?d?|concrt\d+d?|vccorlib\d+d?|"
    r"vcomp\d+d?|mfc\d+u?d?|vcamp\d+d?|ucrtbased|libgcc_s\w*|libstdc\+\+\S*|libwinpthread\S*|"
    r"qt\d\w+|icu\w+\d+|python\d+)\.dll$",
    re.IGNORECASE,
)


def importacoes(caminho):
    pe = pefile.PE(caminho, fast_load=True)
    pe.parse_data_directories(directories=[
        pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"],
        pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT"],
    ])
    nomes = []
    for entrada in getattr(pe, "DIRECTORY_ENTRY_IMPORT", []) + getattr(pe, "DIRECTORY_ENTRY_DELAY_IMPORT", []):
        nomes.append(entrada.dll.decode("ascii", "replace"))
    pe.close()
    return nomes


def verificar(alvo):
    if os.path.isdir(alvo):
        binarios = [os.path.join(raiz, a) for raiz, _, arqs in os.walk(alvo)
                    for a in arqs if a.lower().endswith((".exe", ".dll", ".pyd"))]
        presentes = {os.path.basename(b).lower() for b in binarios}
    else:
        binarios, presentes = [alvo], set()
    faltando = []
    for binario in binarios:
        try:
            dlls = importacoes(binario)
        except pefile.PEFormatError:
            continue
        for dll in dlls:
            if REDISTRIBUIVEIS.match(dll) and dll.lower() not in presentes:
                faltando.append(f"{os.path.relpath(binario, alvo) if os.path.isdir(alvo) else binario} -> {dll}")
    return faltando


def main():
    erros = []
    for alvo in sys.argv[1:]:
        if not os.path.exists(alvo):
            erros.append(f"{alvo}: não encontrado")
            continue
        faltando = verificar(alvo)
        if faltando:
            erros.extend(f"{alvo}: {f}" for f in faltando)
        else:
            print(f"[OK] {alvo}: nenhuma DLL de runtime faltando")
    if erros:
        print("\nDLLs que não existem num Windows recém-formatado:")
        for e in erros:
            print("  ✗", e)
        sys.exit(1)


if __name__ == "__main__":
    main()
