"""Perfis explícitos de concorrência, sem seleção automática pelo usuário."""
import os

PERFIS = {
    "economico": ("Econômico", 2),
    "equilibrado": ("Equilibrado", 3),
    "turbo": ("Turbo", 6),
    "automatico": ("Automático", None),
}

def recomendado():
    try:
        import psutil
        memoria = psutil.virtual_memory().total / 1024**3
        cpu = os.cpu_count() or 1
        if memoria < 6 or cpu < 4:
            return "economico"
        if memoria >= 16 and cpu >= 8:
            return "turbo"
    except (ImportError, OSError):
        pass
    return "equilibrado"

def limite(perfil):
    if perfil not in PERFIS:
        raise ValueError("Perfil inválido")
    if perfil == "automatico":
        perfil = recomendado()
        try:
            import psutil
            if psutil.virtual_memory().percent >= 85 or psutil.cpu_percent(interval=0.1) >= 85:
                return 2
        except (ImportError, OSError):
            pass
    return PERFIS[perfil][1]

def escolher_terminal():
    rec = recomendado()
    opcoes = list(PERFIS)
    print("\nEscolha o modo de execução (nenhum selecionado automaticamente):")
    for n, chave in enumerate(opcoes, 1):
        nome, maximo = PERFIS[chave]
        print(f"{n}. {nome} ({maximo or 'adaptável'} tarefas de software)" +
              (" — recomendado" if chave == rec else ""))
    print("0. Voltar")
    while True:
        escolha = input("Modo: ").strip()
        if escolha == "0":
            return None
        if escolha in ("1", "2", "3", "4"):
            return opcoes[int(escolha)-1]
        print("Selecione uma opção válida.")
